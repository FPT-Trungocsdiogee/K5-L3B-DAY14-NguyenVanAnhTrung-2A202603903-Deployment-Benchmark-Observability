"""
Rate limiting (tiêu chí 7).

  • Mỗi API key tối đa RATE_LIMIT_PER_MINUTE request trong 60 giây (sliding window)
  • Vượt giới hạn → HTTP 429 kèm header Retry-After
  • State lưu trong Redis (sorted set) → mọi worker / instance dùng chung,
    restart agent vẫn còn
"""
import hashlib
import time
import uuid

from fastapi import HTTPException

from app.config import settings
from app.redis_client import r

WINDOW_SECONDS = 60


def check_rate_limit(key: str) -> None:
    # Không lưu API key thật trong Redis, chỉ lưu hash
    bucket = "ratelimit:" + hashlib.sha256(key.encode()).hexdigest()[:16]
    limit = settings.rate_limit_per_minute
    now = time.time()
    member = f"{now}:{uuid.uuid4().hex[:8]}"

    # Ghi request trước rồi mới đếm, trong cùng một transaction (MULTI/EXEC):
    # 2 worker gửi cùng lúc cũng không lọt quá giới hạn.
    pipe = r.pipeline(transaction=True)
    pipe.zremrangebyscore(bucket, 0, now - WINDOW_SECONDS)   # bỏ request ngoài cửa sổ 60s
    pipe.zadd(bucket, {member: now})
    pipe.zcard(bucket)
    pipe.zrange(bucket, 0, 0, withscores=True)                # request cũ nhất trong cửa sổ
    pipe.expire(bucket, WINDOW_SECONDS)
    _, _, count, oldest, _ = pipe.execute()

    if count > limit:
        r.zrem(bucket, member)   # request bị chặn không tính vào giới hạn
        oldest_ts = oldest[0][1] if oldest else now
        retry_after = max(1, int(oldest_ts + WINDOW_SECONDS - now) + 1)
        raise HTTPException(
            status_code=429,
            detail={
                "error": "Rate limit exceeded",
                "limit": limit,
                "window_seconds": WINDOW_SECONDS,
                "retry_after_seconds": retry_after,
            },
            headers={
                "Retry-After": str(retry_after),
                "X-RateLimit-Limit": str(limit),
                "X-RateLimit-Remaining": "0",
            },
        )
