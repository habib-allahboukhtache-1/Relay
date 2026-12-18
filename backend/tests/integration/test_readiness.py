import os

import pytest
from httpx import ASGITransport, AsyncClient

from relay.main import app

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        os.environ.get("RELAY_INTEGRATION") != "1",
        reason="requires real PostgreSQL and Redis (set RELAY_INTEGRATION=1)",
    ),
]


async def test_readiness_reports_real_dependencies():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        response = await ac.get("/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["checks"]["postgres"]["status"] == "healthy"
    assert body["checks"]["redis"]["status"] == "healthy"
    assert body["checks"]["postgres"]["latency_ms"] is not None
