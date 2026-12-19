import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from relay.core.config import settings
from relay.domain.scopes import Scope
from relay.schemas.api_keys import ApiKeyCreate, ApiKeyRotate
from relay.services.api_keys import ApiKeyService
from relay.services.errors import (
    ApiKeyAuthenticationError,
    ApiKeyExpiredError,
    ApiKeyRevokedError,
)
from tests.integration.support import requires_database

pytestmark = requires_database


async def test_key_lifecycle_and_hashing(session: AsyncSession) -> None:
    service = ApiKeyService(session)
    key, secret = await service.create(
        ApiKeyCreate(name="integration", scopes=[Scope.JOBS_READ, Scope.JOBS_WRITE])
    )

    assert secret.startswith("rk_")
    assert key.key_hash != secret
    assert key.key_prefix in secret
    assert "jobs:read" in key.scopes

    authenticated = await service.authenticate(secret)
    assert authenticated.id == key.id
    assert authenticated.last_used_at is not None

    with pytest.raises(ApiKeyAuthenticationError):
        await service.authenticate("rk_invalid")

    revoked = await service.revoke(key.id)
    assert revoked.revoked_at is not None
    with pytest.raises(ApiKeyRevokedError):
        await service.authenticate(secret)


async def test_expired_key_is_rejected(session: AsyncSession) -> None:
    key, secret = await ApiKeyService(session).create(
        ApiKeyCreate(
            name="expired",
            scopes=[Scope.JOBS_READ],
            expires_at=datetime.now(UTC) - timedelta(minutes=1),
        )
    )

    with pytest.raises(ApiKeyExpiredError):
        await ApiKeyService(session).authenticate(secret)
    assert key.expires_at is not None


async def test_rotation_revokes_old_key(session: AsyncSession) -> None:
    service = ApiKeyService(session)
    old, old_secret = await service.create(ApiKeyCreate(name="rotate-me", scopes=[Scope.JOBS_READ]))
    replacement, new_secret = await service.rotate(old.id, ApiKeyRotate())

    assert replacement.id != old.id
    assert replacement.scopes == old.scopes
    with pytest.raises(ApiKeyRevokedError):
        await service.authenticate(old_secret)
    assert (await service.authenticate(new_secret)).id == replacement.id


async def test_api_key_management_endpoints(api_client: AsyncClient) -> None:
    created = await api_client.post(
        "/api/v1/api-keys",
        json={"name": "external-app", "scopes": ["jobs:read"]},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["secret"].startswith("rk_")
    key_id = body["id"]

    listed = await api_client.get("/api/v1/api-keys")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert "secret" not in listed.json()["items"][0]

    revoked = await api_client.post(f"/api/v1/api-keys/{key_id}/revoke")
    assert revoked.json()["revoked_at"] is not None


async def test_scope_enforcement_on_public_api(
    api_client: AsyncClient, session: AsyncSession, monkeypatch
) -> None:
    queue = await api_client.post("/api/v1/queues", json={"name": "email"})
    assert queue.status_code == 201
    key, secret = await ApiKeyService(session).create(
        ApiKeyCreate(name="reader", scopes=[Scope.JOBS_READ])
    )
    monkeypatch.setattr(settings, "require_api_auth", True)
    headers = {"X-API-Key": secret}

    allowed = await api_client.get("/api/v1/jobs", headers=headers)
    write_denied = await api_client.post(
        "/api/v1/jobs",
        json={"name": "nope", "task_type": "examples.echo", "queue_id": queue.json()["id"]},
        headers=headers,
    )
    queue_denied = await api_client.get("/api/v1/queues", headers=headers)
    missing = await api_client.get("/api/v1/jobs")
    invalid = await api_client.get("/api/v1/jobs", headers={"X-API-Key": "rk_invalid"})
    worker_like = await api_client.get(
        "/api/v1/jobs",
        headers={"Authorization": f"Bearer worker-{uuid.uuid4()}"},
    )

    assert allowed.status_code == 200
    assert write_denied.status_code == 403
    assert write_denied.json()["code"] == "insufficient_scope"
    assert queue_denied.status_code == 403
    assert missing.status_code == 401
    assert invalid.status_code == 401
    assert worker_like.status_code == 401
    assert key.id


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, int] = {}

    async def incr(self, key: str) -> int:
        self.values[key] = self.values.get(key, 0) + 1
        return self.values[key]

    async def expire(self, key: str, seconds: int) -> bool:
        return True

    async def ttl(self, key: str) -> int:
        return 60


async def test_rate_limit_returns_429(api_client: AsyncClient, monkeypatch) -> None:
    from relay.api import api_auth

    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "api_rate_limit_per_minute", 1)
    monkeypatch.setattr(api_auth, "redis_client", FakeRedis())

    first = await api_client.get("/api/v1/jobs")
    second = await api_client.get("/api/v1/jobs")

    assert first.status_code == 200
    assert first.headers["X-RateLimit-Limit"] == "1"
    assert first.headers["X-RateLimit-Remaining"] == "0"
    assert second.status_code == 429
    assert second.json()["code"] == "rate_limited"
    assert second.headers["Retry-After"] == "60"


async def test_bootstrap_key_is_idempotent(session: AsyncSession) -> None:
    import secrets

    service = ApiKeyService(session)
    secret = "rk_" + secrets.token_urlsafe(32)

    first = await service.ensure_bootstrap(secret)
    second = await service.ensure_bootstrap(secret)

    assert first.id == second.id
    assert (await service.authenticate(secret)).id == first.id
