import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.identity import UserSession
from tests.integration.support import requires_database

pytestmark = requires_database


async def signup(client: AsyncClient, email: str):
    return await client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "password": "correct horse battery staple",
            "display_name": "Relay Operator",
        },
    )


async def test_signup_login_me_and_logout(api_client: AsyncClient) -> None:
    email = f"first-{uuid.uuid4().hex[:8]}@example.com"
    created = await signup(api_client, email)
    assert created.status_code == 201, created.text
    token = created.json()["session_token"]

    me = await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == email

    logged_in = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "correct horse battery staple"},
    )
    assert logged_in.status_code == 200
    assert logged_in.json()["session_token"] != token

    wrong = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "wrong password"},
    )
    assert wrong.status_code == 401
    assert wrong.json()["code"] == "invalid_credentials"

    logout = await api_client.post(
        "/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"}
    )
    assert logout.status_code == 204
    after = await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert after.status_code == 401


async def test_signup_is_open_to_additional_users(api_client: AsyncClient) -> None:
    await signup(api_client, f"owner-{uuid.uuid4().hex[:8]}@example.com")
    second = await signup(api_client, f"second-{uuid.uuid4().hex[:8]}@example.com")
    assert second.status_code == 201, second.text
    assert second.json()["session_token"]


async def test_duplicate_email_and_short_password_are_rejected(api_client: AsyncClient) -> None:
    email = f"duplicate-{uuid.uuid4().hex[:8]}@example.com"
    assert (await signup(api_client, email)).status_code == 201
    duplicate = await signup(api_client, email)
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "email_already_exists"

    short = await api_client.post(
        "/api/v1/auth/signup",
        json={"email": "short@example.com", "password": "short", "display_name": "S"},
    )
    assert short.status_code == 422


async def test_expired_session_is_rejected(api_client: AsyncClient, session: AsyncSession) -> None:
    created = await signup(api_client, f"expire-{uuid.uuid4().hex[:8]}@example.com")
    token = created.json()["session_token"]
    stored = await session.scalar(select(UserSession))
    assert stored is not None
    stored.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await session.commit()

    response = await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


async def test_me_accepts_session_cookie(api_client: AsyncClient) -> None:
    created = await signup(api_client, f"cookie-{uuid.uuid4().hex[:8]}@example.com")
    token = created.json()["session_token"]
    api_client.cookies.set("relay_session", token)

    response = await api_client.get("/api/v1/auth/me")

    assert response.status_code == 200
