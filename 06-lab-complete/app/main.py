"""
Production AI Agent — Part 6 Final Project

Chạy local:
    AGENT_API_KEY=dev-key uvicorn app.main:app --reload
Kiểm tra:
    python check_production_ready.py
"""
import json
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import redis
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.auth import verify_api_key
from app.config import settings
from app.cost_guard import check_budget, estimate_tokens, record_cost
from app.rate_limiter import check_rate_limit
from app.redis_client import r, redis_healthy
from utils.mock_llm import ask as llm_ask


# ──────────────────────────────────────────────────────────
# Structured logging (tiêu chí 10): mỗi dòng log là 1 JSON object
# ──────────────────────────────────────────────────────────
class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "lvl": record.levelname,
            "event": record.getMessage(),
        }
        entry.update(getattr(record, "fields", {}))
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


logger = logging.getLogger("agent")
_handler = logging.StreamHandler()
_handler.setFormatter(JsonFormatter())
logger.addHandler(_handler)
logger.setLevel(settings.log_level)
logger.propagate = False  # không để root logger in thêm một dòng dạng text


def log(level: int, event: str, **fields) -> None:
    logger.log(level, event, extra={"fields": fields})


# ──────────────────────────────────────────────────────────
# Lifespan + graceful shutdown (tiêu chí 11)
# Không tự đăng ký handler SIGTERM: uvicorn đã bắt SIGTERM, ngừng nhận kết nối mới,
# chờ request đang chạy xong rồi mới chạy phần sau `yield` bên dưới và thoát với code 0.
# ──────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    log(logging.INFO, "startup", environment=settings.environment,
        redis_ok=redis_healthy(), rate_limit_per_minute=settings.rate_limit_per_minute)
    yield
    log(logging.INFO, "shutdown", detail="in-flight requests finished, closing Redis")
    try:
        r.close()
    except redis.RedisError:
        pass


app = FastAPI(
    title="Production AI Agent",
    lifespan=lifespan,
    # Ẩn /docs khi chạy production
    docs_url=None if settings.environment == "production" else "/docs",
    redoc_url=None,
)


@app.middleware("http")
async def access_log(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    log(logging.INFO, "request", method=request.method, path=request.url.path,
        status=response.status_code, ms=round((time.perf_counter() - start) * 1000, 1))
    return response


# ──────────────────────────────────────────────────────────
# Xử lý lỗi: trả mã lỗi rõ ràng, không lộ stack trace
# ──────────────────────────────────────────────────────────
@app.exception_handler(redis.RedisError)
async def redis_error_handler(request: Request, exc: redis.RedisError):
    log(logging.ERROR, "redis_unavailable", path=request.url.path, error=type(exc).__name__)
    return JSONResponse(status_code=503, content={"detail": "Service temporarily unavailable"})


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    logger.error("unhandled_error", exc_info=exc, extra={"fields": {"path": request.url.path}})
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


# ──────────────────────────────────────────────────────────
# Endpoints
# ──────────────────────────────────────────────────────────
class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    user_id: str | None = Field(default=None, max_length=100)


@app.get("/health")
def health():
    """Liveness (tiêu chí 4): process còn chạy là 200, không phụ thuộc Redis."""
    return {"status": "ok", "environment": settings.environment}


@app.get("/ready")
def ready():
    """Readiness (tiêu chí 5): 503 khi Redis không kết nối được → load balancer ngừng gửi traffic."""
    if not redis_healthy():
        return JSONResponse(status_code=503, content={"ready": False, "redis": "unavailable"})
    return {"ready": True, "redis": "ok"}


@app.post("/ask")
def ask(body: AskRequest, api_key: str = Depends(verify_api_key)):
    check_rate_limit(api_key)          # 429 khi vượt RATE_LIMIT_PER_MINUTE
    check_budget()                      # 402 khi hết DAILY_BUDGET_USD

    answer = llm_ask(body.question)

    cost = record_cost(estimate_tokens(body.question), estimate_tokens(answer))
    return {"question": body.question, "answer": answer, "cost_usd": round(cost, 8)}
