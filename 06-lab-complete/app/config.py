"""
Config — 12-Factor: mọi cấu hình đọc từ biến môi trường (tiêu chí 9).

Giá trị mặc định chỉ dùng khi chạy local. Không có secret nào trong code:
AGENT_API_KEY mặc định rỗng → mọi request /ask bị 401 cho tới khi đặt key.
"""
import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

# Chạy local: đọc thêm file .env nếu có. Biến môi trường đã đặt sẵn luôn được ưu tiên.
load_dotenv()


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


@dataclass(frozen=True)
class Settings:
    port: int = field(default_factory=lambda: int(_env("PORT", "8000")))
    environment: str = field(default_factory=lambda: _env("ENVIRONMENT", "development"))
    agent_api_key: str = field(default_factory=lambda: _env("AGENT_API_KEY", ""))
    redis_url: str = field(default_factory=lambda: _env("REDIS_URL", "redis://localhost:6379/0"))
    rate_limit_per_minute: int = field(default_factory=lambda: int(_env("RATE_LIMIT_PER_MINUTE", "10")))
    daily_budget_usd: float = field(default_factory=lambda: float(_env("DAILY_BUDGET_USD", "1.0")))
    log_level: str = field(default_factory=lambda: _env("LOG_LEVEL", "INFO").upper())


settings = Settings()
