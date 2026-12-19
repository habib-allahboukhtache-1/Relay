from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="RELAY_",
        env_file=".env",
        extra="ignore",
    )

    env: str = "development"
    port: int = 8000
    log_level: str = "INFO"
    log_format: str = "json"
    metrics_token: str | None = None
    dependency_timeout_seconds: float = Field(default=2.0, ge=0.1, le=30)
    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_timeout_seconds: float = Field(default=30.0, ge=0.1, le=300)
    db_pool_recycle_seconds: int = Field(default=1800, ge=60, le=86_400)
    queue_name_cache_seconds: int = Field(default=300, ge=0, le=3600)
    database_url: str = "postgresql+asyncpg://relay:relay_secret@localhost:5432/relay"
    redis_url: str = "redis://:relay_redis_secret@localhost:6379/0"
    cors_origins: list[str] = ["http://localhost:3000"]

    worker_heartbeat_interval_seconds: int = Field(default=10, ge=1, le=300)
    worker_unhealthy_after_seconds: int = Field(default=30, ge=2, le=3600)
    worker_offline_after_seconds: int = Field(default=90, ge=3, le=7200)
    assignment_lease_seconds: int = Field(default=60, ge=2, le=3600)
    worker_reaper_interval_seconds: int = Field(default=15, ge=1, le=300)
    schedule_misfire_grace_seconds: int = Field(default=60, ge=0, le=3600)
    require_api_auth: bool = True
    rate_limit_enabled: bool = True
    api_rate_limit_per_minute: int = Field(default=600, ge=1, le=100_000)
    webhook_allow_private_networks: bool = False
    webhook_dispatch_interval_seconds: int = Field(default=5, ge=1, le=300)
    job_log_retention_days: int = Field(default=30, ge=1, le=3650)
    trace_retention_days: int = Field(default=7, ge=1, le=365)
    api_rollup_retention_days: int = Field(default=90, ge=1, le=3650)
    webhook_delivery_retention_days: int = Field(default=30, ge=1, le=3650)
    alert_history_retention_days: int = Field(default=180, ge=1, le=3650)

    @model_validator(mode="after")
    def worker_timings_are_ordered(self) -> "Settings":
        if not (
            self.worker_heartbeat_interval_seconds
            < self.worker_unhealthy_after_seconds
            < self.worker_offline_after_seconds
        ):
            raise ValueError(
                "RELAY_WORKER_HEARTBEAT_INTERVAL_SECONDS must be less than "
                "RELAY_WORKER_UNHEALTHY_AFTER_SECONDS, which must be less than "
                "RELAY_WORKER_OFFLINE_AFTER_SECONDS."
            )
        if self.assignment_lease_seconds < self.worker_heartbeat_interval_seconds * 2:
            raise ValueError(
                "RELAY_ASSIGNMENT_LEASE_SECONDS must be at least twice the heartbeat interval."
            )
        return self


settings = Settings()
