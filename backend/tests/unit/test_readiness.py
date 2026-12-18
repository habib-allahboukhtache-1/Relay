import pytest
from httpx import ASGITransport, AsyncClient

from relay.api.routes import health
from relay.main import app
from relay.schemas.health import ReadinessDetail


@pytest.mark.asyncio
async def test_readiness_returns_503_when_a_dependency_fails(monkeypatch):
    async def healthy() -> ReadinessDetail:
        return ReadinessDetail(status="healthy", latency_ms=1.0)

    async def failing() -> ReadinessDetail:
        return ReadinessDetail(status="unhealthy", error="connection refused")

    monkeypatch.setattr(health, "_check_postgres", healthy)
    monkeypatch.setattr(health, "_check_redis", failing)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        response = await ac.get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unhealthy"
    assert body["checks"]["redis"]["error"] == "connection refused"
