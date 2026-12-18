import pytest
from httpx import ASGITransport, AsyncClient

from relay.main import app


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_unknown_route_uses_problem_details(client: AsyncClient):
    response = await client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == 404
    assert body["title"] == "Not Found"
    assert body["instance"] == "/api/v1/does-not-exist"
    assert body["code"] == "http_404"
    assert body["request_id"]


@pytest.mark.asyncio
async def test_invalid_request_id_is_replaced(client: AsyncClient):
    response = await client.get(
        "/health/live",
        headers={"X-Request-ID": "x" * 500},
    )

    assert len(response.headers["X-Request-ID"]) < 500
