from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="RELAY_",
        env_file=".env",
        extra="ignore",
    )

    env: str = "development"
    port: int = 8000
    database_url: str = "postgresql+asyncpg://relay:relay_secret@localhost:5432/relay"
    redis_url: str = "redis://:relay_redis_secret@localhost:6379/0"
    cors_origins: list[str] = ["http://localhost:3000"]


settings = Settings()
