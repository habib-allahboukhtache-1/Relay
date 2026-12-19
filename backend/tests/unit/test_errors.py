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


async def test_security_headers_are_present(client: AsyncClient) -> None:
    response = await client.get("/health/live")

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "permissions-policy" in response.headers


async def test_oversized_request_is_rejected(client: AsyncClient, monkeypatch) -> None:
    from relay.core.config import settings

    monkeypatch.setattr(settings, "max_request_body_bytes", 1024)

    response = await client.post(
        "/api/v1/jobs",
        content=b"x" * 2048,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["code"] == "request_too_large"
