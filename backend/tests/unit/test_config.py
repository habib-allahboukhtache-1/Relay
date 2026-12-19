import pytest
from pydantic import ValidationError

from relay.core.config import Settings


def production_settings(**overrides):
    values = {
        "env": "production",
        "database_url": "postgresql+asyncpg://relay:strong-password@db.internal:5432/relay",
        "redis_url": "redis://:strong-password@redis.internal:6379/0",
        "require_api_auth": True,
        "metrics_token": "metrics-secret",
        "allowed_hosts": ["relay.example.com"],
        "cors_origins": ["https://relay.example.com"],
        "webhook_allow_private_networks": False,
        "log_format": "json",
    }
    values.update(overrides)
    return Settings(**values)


def test_valid_production_configuration_is_accepted() -> None:
    settings = production_settings()

    assert settings.env == "production"
    assert settings.require_api_auth is True


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"require_api_auth": False}, "REQUIRE_API_AUTH"),
        ({"metrics_token": None}, "METRICS_TOKEN"),
        ({"allowed_hosts": ["*"]}, "ALLOWED_HOSTS"),
        ({"cors_origins": ["*"]}, "CORS_ORIGINS"),
        ({"webhook_allow_private_networks": True}, "WEBHOOK_ALLOW_PRIVATE"),
        (
            {"database_url": "postgresql+asyncpg://relay:relay_secret@localhost:5432/relay"},
            "DATABASE_URL",
        ),
    ],
)
def test_unsafe_production_configuration_is_rejected(overrides, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        production_settings(**overrides)


def test_database_url_is_normalized_for_asyncpg() -> None:
    settings = Settings(
        database_url=(
            "postgresql+asyncpg://user:pass@host/db"
            "?sslmode=require&channel_binding=require"
        )
    )

    assert settings.database_url == "postgresql+asyncpg://user:pass@host/db?ssl=require"
