import uuid

from httpx import AsyncClient

from tests.integration.support import requires_database

pytestmark = requires_database

PASSWORD = "correct horse battery staple"


async def signup(client: AsyncClient, prefix: str) -> str:
    response = await client.post(
        "/api/v1/auth/signup",
        json={
            "email": f"{prefix}-{uuid.uuid4().hex[:8]}@example.com",
            "password": PASSWORD,
            "display_name": "Relay Operator",
        },
    )
    assert response.status_code == 201, response.text
    return str(response.json()["session_token"])


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def create_queue(client: AsyncClient, token: str, name: str) -> str:
    response = await client.post("/api/v1/queues", json={"name": name}, headers=auth(token))
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


async def create_api_key(
    client: AsyncClient, token: str, name: str, scopes: list[str]
) -> tuple[str, str]:
    response = await client.post(
        "/api/v1/api-keys",
        json={"name": name, "scopes": scopes},
        headers=auth(token),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    return str(body["id"]), str(body["secret"])


async def test_session_token_authenticates_and_scopes_management_routes(
    api_client: AsyncClient,
) -> None:
    token = await signup(api_client, "mgmt")
    queue_id = await create_queue(api_client, token, "mgmt-queue")

    listed = await api_client.get("/api/v1/queues", headers=auth(token))
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    fetched = await api_client.get(f"/api/v1/queues/{queue_id}", headers=auth(token))
    assert fetched.status_code == 200


async def test_users_cannot_see_each_others_queues(api_client: AsyncClient) -> None:
    first = await signup(api_client, "first")
    second = await signup(api_client, "second")
    first_queue = await create_queue(api_client, first, "alpha")

    listed = await api_client.get("/api/v1/queues", headers=auth(second))
    assert listed.status_code == 200
    assert listed.json()["total"] == 0

    fetched = await api_client.get(f"/api/v1/queues/{first_queue}", headers=auth(second))
    assert fetched.status_code == 404

    updated = await api_client.patch(
        f"/api/v1/queues/{first_queue}", json={"description": "hijacked"}, headers=auth(second)
    )
    assert updated.status_code == 404

    deactivated = await api_client.post(
        f"/api/v1/queues/{first_queue}/deactivate", headers=auth(second)
    )
    assert deactivated.status_code == 404


async def test_queue_names_are_unique_per_owner(api_client: AsyncClient) -> None:
    first = await signup(api_client, "first")
    second = await signup(api_client, "second")

    await create_queue(api_client, first, "shared-name")
    await create_queue(api_client, second, "shared-name")

    duplicate = await api_client.post(
        "/api/v1/queues", json={"name": "shared-name"}, headers=auth(first)
    )
    assert duplicate.status_code == 409


async def test_jobs_are_isolated_between_users(api_client: AsyncClient) -> None:
    first = await signup(api_client, "first")
    second = await signup(api_client, "second")
    first_queue = await create_queue(api_client, first, "jobs-queue")

    created = await api_client.post(
        "/api/v1/jobs",
        json={"name": "first job", "task_type": "test.task", "queue_id": first_queue},
        headers=auth(first),
    )
    assert created.status_code == 201, created.text
    job_id = created.json()["id"]

    listed = await api_client.get("/api/v1/jobs", headers=auth(second))
    assert listed.status_code == 200
    assert listed.json()["total"] == 0

    fetched = await api_client.get(f"/api/v1/jobs/{job_id}", headers=auth(second))
    assert fetched.status_code == 404

    cross_queue_job = await api_client.post(
        "/api/v1/jobs",
        json={"name": "sneaky job", "task_type": "test.task", "queue_id": first_queue},
        headers=auth(second),
    )
    assert cross_queue_job.status_code == 404

    own_jobs = await api_client.get("/api/v1/jobs", headers=auth(first))
    assert own_jobs.json()["total"] == 1


async def test_api_keys_are_isolated_between_users(api_client: AsyncClient) -> None:
    first = await signup(api_client, "first")
    second = await signup(api_client, "second")
    first_queue = await create_queue(api_client, first, "key-queue")
    key_id, secret = await create_api_key(
        api_client, first, "first-key", ["queues:read", "jobs:read"]
    )

    listed = await api_client.get("/api/v1/api-keys", headers=auth(second))
    assert listed.json()["total"] == 0

    fetched = await api_client.get(f"/api/v1/api-keys/{key_id}", headers=auth(second))
    assert fetched.status_code == 404

    # The owner's key sees only the owner's queues.
    with_key = await api_client.get("/api/v1/queues", headers={"X-API-Key": secret})
    assert with_key.status_code == 200
    assert with_key.json()["total"] == 1

    # Scopes still apply: a read-only key cannot create jobs.
    forbidden = await api_client.post(
        "/api/v1/jobs",
        json={"name": "blocked", "task_type": "test.task", "queue_id": first_queue},
        headers={"X-API-Key": secret},
    )
    assert forbidden.status_code == 403

    # A second user's key cannot reach the first user's data either.
    _, second_secret = await create_api_key(
        api_client, second, "second-key", ["queues:read"]
    )
    other = await api_client.get("/api/v1/queues", headers={"X-API-Key": second_secret})
    assert other.json()["total"] == 0


async def test_workers_are_isolated_between_users(api_client: AsyncClient) -> None:
    first = await signup(api_client, "first")
    second = await signup(api_client, "second")
    await create_queue(api_client, first, "worker-queue")
    _, first_secret = await create_api_key(api_client, first, "first-key", ["workers:read"])

    registered = await api_client.post(
        "/internal/v1/workers/register",
        json={
            "name": "alpha-worker",
            "hostname": "alpha.local",
            "version": "1.0.0",
            "supported_queues": ["worker-queue"],
        },
        headers={"X-API-Key": first_secret},
    )
    assert registered.status_code == 201, registered.text
    worker_id = registered.json()["worker_id"]

    listed = await api_client.get("/api/v1/workers", headers=auth(second))
    assert listed.json()["total"] == 0

    fetched = await api_client.get(f"/api/v1/workers/{worker_id}", headers=auth(second))
    assert fetched.status_code == 404

    own = await api_client.get("/api/v1/workers", headers=auth(first))
    assert own.json()["total"] == 1

    # Queue resolution at registration is per-owner: the second user cannot
    # subscribe a worker to the first user's queue even by name.
    _, second_secret = await create_api_key(api_client, second, "second-key", ["workers:read"])
    cross = await api_client.post(
        "/internal/v1/workers/register",
        json={
            "name": "beta-worker",
            "hostname": "beta.local",
            "version": "1.0.0",
            "supported_queues": ["worker-queue"],
        },
        headers={"X-API-Key": second_secret},
    )
    assert cross.status_code == 404