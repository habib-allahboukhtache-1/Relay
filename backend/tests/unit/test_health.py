import pytest
from httpx import AsyncClient

from relay.main import app


@pytest.mark.asyncio
async def test_liveness():
    async with AsyncClient(app=app, base_url="http://test") as ac:
        response = await ac.get("/health/live")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "relay-api"
    assert "X-Request-ID" in response.headers
