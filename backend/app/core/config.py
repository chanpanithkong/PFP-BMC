from decimal import Decimal
from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DEMO: bool = False
    DATABASE_URL: str = "postgresql+asyncpg://pfe:pfe@localhost:5432/pfe"
    REDIS_URL: str = "redis://localhost:6379/0"

    JWT_SECRET: str = ""
    ACCESS_MINUTES: int = 15
    REFRESH_DAYS: int = 7
    COOKIE_SECURE: bool = True
    # Comma-separated browser origins allowed to send writes and open the live channel.
    PUBLIC_ORIGINS: str = "http://localhost:8084"
    # Multiplies every per-route limit. Raise it only for an isolated load test.
    RATE_LIMIT_FACTOR: int = 1

    MINIO_ENDPOINT: str = "minio:9000"
    MINIO_ACCESS_KEY: str = ""
    MINIO_SECRET_KEY: str = ""
    MINIO_BUCKET: str = "pfe-private"

    # SRS Appendix M pilot defaults.
    KHR_PER_USD: Decimal = Decimal("4100")
    REVIEW_THRESHOLD_USD: Decimal = Decimal("1000")
    LISTING_DAYS: int = 30

    # Provider adapters. Left blank they are disabled: the SRS lists them as outstanding decisions.
    SMS_WEBHOOK_URL: str = ""
    SMS_WEBHOOK_TOKEN: str = ""
    TELEGRAM_BOT_TOKEN: str = ""
    KHQR_PROVIDER: Literal["manual", "disabled"] = "manual"

    @property
    def origins(self) -> set[str]:
        return {o.strip().rstrip("/") for o in self.PUBLIC_ORIGINS.split(",") if o.strip()}

    @model_validator(mode="after")
    def _safe_to_start(self):
        if len(self.JWT_SECRET) < 32 or self.JWT_SECRET.startswith("replace"):
            raise ValueError("JWT_SECRET must be a random value of at least 32 characters")
        if not self.DEMO and not self.COOKIE_SECURE:
            raise ValueError("COOKIE_SECURE may be false only when DEMO is true")
        if self.KHR_PER_USD <= 0:
            raise ValueError("KHR_PER_USD must be positive")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
