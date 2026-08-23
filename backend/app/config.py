"""Application configuration.

All runtime configuration is driven by environment variables (optionally from a
``.env`` file located in the working directory).  Secrets must be provided via
the environment; the application refuses to start with the default secret key
when ``ENVIRONMENT=production``.
"""

from __future__ import annotations

import logging
import secrets
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("app.config")

# Placeholder value used to detect "secret not configured".
INSECURE_DEFAULT_SECRET = "insecure-development-secret-change-me"

# Time ranges accepted by dashboard/chart endpoints: label -> seconds.
TIME_RANGES: dict[str, int] = {
    "15m": 15 * 60,
    "1h": 60 * 60,
    "6h": 6 * 60 * 60,
    "24h": 24 * 60 * 60,
    "7d": 7 * 24 * 60 * 60,
}


class Settings(BaseSettings):
    """Strongly typed application settings loaded from the environment."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ------------------------------------------------------------------ app
    APP_NAME: str = "NetMonitor"
    ENVIRONMENT: str = "development"  # development | production
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    # Optional: serve the frontend directory from this same server (dev
    # convenience - production serves it via nginx instead).
    FRONTEND_DIR: str = ""

    # ------------------------------------------------------------- database
    # Local zero-config fallback is SQLite; production/Docker uses PostgreSQL.
    DATABASE_URL: str = "sqlite:///./netmonitor_dev.db"

    # -------------------------------------------------------------- security
    SECRET_KEY: str = INSECURE_DEFAULT_SECRET
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_ALGORITHM: str = "HS256"
    BCRYPT_ROUNDS: int = 12

    # Comma separated list of allowed browser origins (never "*").
    CORS_ORIGINS: str = "http://localhost:8080,http://127.0.0.1:8080,http://localhost:3000"

    # ---------------------------------------------------------- rate limiting
    RATE_LIMIT_ENABLED: bool = True
    LOGIN_RATE_LIMIT: str = "5/minute"

    # ------------------------------------------------------------- monitoring
    METRIC_INTERVAL: int = 10  # agent reporting interval (informational here)
    OFFLINE_THRESHOLD_SECONDS: int = 30
    OFFLINE_CHECK_INTERVAL_SECONDS: int = 15
    BACKGROUND_TASKS_ENABLED: bool = True

    ALERT_CPU_THRESHOLD: float = 90.0
    ALERT_MEMORY_THRESHOLD: float = 90.0
    ALERT_DISK_THRESHOLD: float = 90.0
    ALERT_CRITICAL_SEVERITY_AT: float = 95.0

    MAX_METRICS_PER_REQUEST: int = Field(default=500, ge=1)

    @field_validator("CORS_ORIGINS")
    @classmethod
    def _strip_origins(cls, value: str) -> str:
        return ",".join(origin.strip() for origin in value.split(",") if origin.strip())

    @field_validator("ENVIRONMENT")
    @classmethod
    def _validate_environment(cls, value: str) -> str:
        value = value.lower().strip()
        if value not in {"development", "production"}:
            raise ValueError("ENVIRONMENT must be 'development' or 'production'")
        return value

    def model_post_init(self, __context: object) -> None:
        if self.SECRET_KEY == INSECURE_DEFAULT_SECRET:
            if self.ENVIRONMENT == "production":
                raise RuntimeError(
                    "SECRET_KEY must be set to a strong random value when "
                    "ENVIRONMENT=production. Generate one with: "
                    "python -c \"import secrets; print(secrets.token_hex(32))\""
                )
            logger.warning(
                "SECRET_KEY is not configured - using an ephemeral development "
                "key. Tokens will be invalidated on restart."
            )
            object.__setattr__(self, "SECRET_KEY", secrets.token_hex(32))

    # ------------------------------------------------------------- properties
    @property
    def cors_origin_list(self) -> list[str]:
        """Parsed CORS origins (never includes '*')."""
        origins = [o for o in self.CORS_ORIGINS.split(",") if o]
        if "*" in origins:
            logger.warning('Wildcard CORS origin "*" rejected; ignoring it.')
            return [o for o in origins if o != "*"]
        return origins

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()


settings = get_settings()
