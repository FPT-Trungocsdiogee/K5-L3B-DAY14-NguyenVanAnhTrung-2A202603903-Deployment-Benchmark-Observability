"""
Cost Guard — Bảo Vệ Budget LLM

Mục tiêu: Tránh bill bất ngờ từ LLM API.
- Đếm tokens đã dùng mỗi ngày
- Cảnh báo khi gần hết budget
- Block khi vượt budget

Trong production: lưu trong Redis/DB, không phải in-memory.
"""
import time
import logging
from dataclasses import dataclass, field
from fastapi import HTTPException

logger = logging.getLogger(__name__)


# Giá token (tham khảo, thay đổi theo model)
PRICE_PER_1K_INPUT_TOKENS = 0.00015   # GPT-4o-mini: $0.15/1M input
PRICE_PER_1K_OUTPUT_TOKENS = 0.0006   # GPT-4o-mini: $0.60/1M output


@dataclass
class UsageRecord:
    user_id: str
    input_tokens: int = 0
    output_tokens: int = 0
    request_count: int = 0
    day: str = field(default_factory=lambda: time.strftime("%Y-%m-%d"))

    @property
    def total_cost_usd(self) -> float:
        input_cost = (self.input_tokens / 1000) * PRICE_PER_1K_INPUT_TOKENS
        output_cost = (self.output_tokens / 1000) * PRICE_PER_1K_OUTPUT_TOKENS
        return round(input_cost + output_cost, 6)


class CostGuard:
    def __init__(
        self,
        daily_budget_usd: float = 1.0,       # $1/ngày per user
        global_daily_budget_usd: float = 10.0, # $10/ngày tổng cộng
        warn_at_pct: float = 0.8,              # Cảnh báo khi dùng 80%
    ):
        self.daily_budget_usd = daily_budget_usd
        self.global_daily_budget_usd = global_daily_budget_usd
        self.warn_at_pct = warn_at_pct
        self._records: dict[str, UsageRecord] = {}
        self._global_today = time.strftime("%Y-%m-%d")
        self._global_cost = 0.0

    def _get_record(self, user_id: str) -> UsageRecord:
        today = time.strftime("%Y-%m-%d")
        record = self._records.get(user_id)
        if not record or record.day != today:
            self._records[user_id] = UsageRecord(user_id=user_id, day=today)
        return self._records[user_id]

    def check_budget(self, user_id: str) -> None:
        """
        Kiểm tra budget trước khi gọi LLM.
        Raise 402 nếu vượt budget.
        """
        record = self._get_record(user_id)

        # Global budget check
        if self._global_cost >= self.global_daily_budget_usd:
            logger.critical(f"GLOBAL BUDGET EXCEEDED: ${self._global_cost:.4f}")
            raise HTTPException(
                status_code=503,
                detail="Service temporarily unavailable due to budget limits. Try again tomorrow.",
            )

        # Per-user budget check
        if record.total_cost_usd >= self.daily_budget_usd:
            raise HTTPException(
                status_code=402,  # Payment Required
                detail={
                    "error": "Daily budget exceeded",
                    "used_usd": record.total_cost_usd,
                    "budget_usd": self.daily_budget_usd,
                    "resets_at": "midnight UTC",
                },
            )

        # Warning khi gần hết budget
        if record.total_cost_usd >= self.daily_budget_usd * self.warn_at_pct:
            logger.warning(
                f"User {user_id} at {record.total_cost_usd/self.daily_budget_usd*100:.0f}% budget"
            )

    def record_usage(
        self, user_id: str, input_tokens: int, output_tokens: int
    ) -> UsageRecord:
        """Ghi nhận usage sau khi gọi LLM xong."""
        record = self._get_record(user_id)
        record.input_tokens += input_tokens
        record.output_tokens += output_tokens
        record.request_count += 1

        cost = (input_tokens / 1000 * PRICE_PER_1K_INPUT_TOKENS +
                output_tokens / 1000 * PRICE_PER_1K_OUTPUT_TOKENS)
        self._global_cost += cost

        logger.info(
            f"Usage: user={user_id} req={record.request_count} "
            f"cost=${record.total_cost_usd:.4f}/{self.daily_budget_usd}"
        )
        return record

    def get_usage(self, user_id: str) -> dict:
        record = self._get_record(user_id)
        return {
            "user_id": user_id,
            "date": record.day,
            "requests": record.request_count,
            "input_tokens": record.input_tokens,
            "output_tokens": record.output_tokens,
            "cost_usd": record.total_cost_usd,
            "budget_usd": self.daily_budget_usd,
            "budget_remaining_usd": max(0, self.daily_budget_usd - record.total_cost_usd),
            "budget_used_pct": round(record.total_cost_usd / self.daily_budget_usd * 100, 1),
        }


# Singleton
cost_guard = CostGuard(daily_budget_usd=1.0, global_daily_budget_usd=10.0)


# ──────────────────────────────────────────────────────────
# Exercise 4.4: Monthly budget với Redis (TEMPLATE)
# ──────────────────────────────────────────────────────────
import redis
from datetime import datetime

r = redis.Redis()

def check_budget(user_id: str, estimated_cost: float) -> bool:
    month_key = datetime.now().strftime("%Y-%m")
    key = f"budget:{user_id}:{month_key}"
    
    current = float(r.get(key) or 0)
    if current + estimated_cost > 10:
        return False
    
    r.incrbyfloat(key, estimated_cost)
    r.expire(key, 32 * 24 * 3600)  # 32 days
    return True

if __name__ == "__main__":
    # Chạy: python cost_guard.py
    # Phần 1 không cần Redis. Phần 2 cần Redis (vd: docker run -d -p 6379:6379 redis).
    passed = 0
    failed = 0

    def check(name: str, actual, expected) -> None:
        global passed, failed
        if actual == expected:
            passed += 1
            print(f"  PASS  {name}")
        else:
            failed += 1
            print(f"  FAIL  {name}: mong đợi {expected!r}, nhận {actual!r}")

    def raises_status(fn) -> int | None:
        """Gọi fn, trả về status_code nếu raise HTTPException, None nếu không raise."""
        try:
            fn()
        except HTTPException as e:
            return e.status_code
        return None

    # ── Phần 1: class CostGuard (in-memory, budget theo ngày) ──
    print("Phần 1: CostGuard (in-memory)")

    g = CostGuard(daily_budget_usd=1.0, global_daily_budget_usd=10.0)
    check("user mới: check_budget không raise", raises_status(lambda: g.check_budget("alice")), None)

    # 1000 input + 1000 output tokens = $0.00015 + $0.0006 = $0.00075
    rec = g.record_usage("alice", 1000, 1000)
    check("record_usage tính đúng cost", rec.total_cost_usd, 0.00075)
    check("record_usage đếm request", rec.request_count, 1)

    usage = g.get_usage("alice")
    check("get_usage: requests", usage["requests"], 1)
    check("get_usage: budget_remaining_usd", round(usage["budget_remaining_usd"], 6), 0.99925)

    # Đẩy alice vượt $1/ngày: 2M output tokens = $1.2
    g.record_usage("alice", 0, 2_000_000)
    check("alice vượt budget ngày → 402", raises_status(lambda: g.check_budget("alice")), 402)
    check("bob không bị ảnh hưởng bởi alice", raises_status(lambda: g.check_budget("bob")), None)

    # Vượt budget toàn hệ thống → 503 cho mọi user
    g2 = CostGuard(daily_budget_usd=100.0, global_daily_budget_usd=1.0)
    g2.record_usage("carol", 0, 2_000_000)  # $1.2 > $1 global
    check("vượt budget global → 503", raises_status(lambda: g2.check_budget("dave")), 503)

    # ── Phần 2: check_budget() với Redis (budget $10/tháng) ──
    print("\nPhần 2: check_budget() với Redis")
    try:
        r.ping()
    except Exception as e:
        print(f"  SKIP  không kết nối được Redis ({type(e).__name__}). Bật Redis rồi chạy lại.")
    else:
        month = datetime.now().strftime("%Y-%m")
        users = ["test-user-a", "test-user-b"]
        keys = [f"budget:{u}:{month}" for u in users]
        r.delete(*keys)  # xóa dữ liệu lần chạy trước để test lặp lại được

        try:
            a, b = users
            key_a = keys[0]

            check("$4 khi chưa dùng gì → True", check_budget(a, 4.0), True)
            check("Redis lưu đúng $4", float(r.get(key_a)), 4.0)
            check("thêm $5 (tổng $9) → True", check_budget(a, 5.0), True)
            check("thêm $2 (tổng $11 > $10) → False", check_budget(a, 2.0), False)
            check("request bị từ chối không bị cộng tiền", float(r.get(key_a)), 9.0)
            check("thêm $1 (tổng $10, vừa đủ) → True", check_budget(a, 1.0), True)
            check("đã hết budget: thêm $0.01 → False", check_budget(a, 0.01), False)
            check("user khác có budget riêng → True", check_budget(b, 10.0), True)

            ttl = r.ttl(key_a)
            check("key có TTL (tự xóa sau ~32 ngày)", 0 < ttl <= 32 * 24 * 3600, True)
        finally:
            r.delete(*keys)

    print(f"\nKết quả: {passed} pass, {failed} fail")
    raise SystemExit(1 if failed else 0)