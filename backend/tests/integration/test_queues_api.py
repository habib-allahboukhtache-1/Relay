from httpx import AsyncClient

from tests.integration.support import requires_database

pytestmark = requires_database


async def create_queue(client: AsyncClient, name: str = "email"):
    response = await client.post("/api/v1/queues", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


async def test_queue_crud_through_api(api_client: AsyncClient) -> None:
    created = await create_queue(api_client)

    fetched = await api_client.get(f"/api/v1/queues/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "email"

    updated = await api_client.patch(
        f"/api/v1/queues/{created['id']}",
        json={"description": "Critical email", "default_priority": 30},
    )
    assert updated.status_code == 200
    assert updated.json()["default_priority"] == 30

    deactivated = await api_client.post(f"/api/v1/queues/{created['id']}/deactivate")
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False

    activated = await api_client.post(f"/api/v1/queues/{created['id']}/activate")
    assert activated.json()["is_active"] is True

    listed = await api_client.get("/api/v1/queues")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1


async def test_duplicate_queue_returns_problem_details(api_client: AsyncClient) -> None:
    await create_queue(api_client)

    response = await api_client.post("/api/v1/queues", json={"name": "email"})

    assert response.status_code == 409
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["code"] == "queue_name_conflict"
    assert body["request_id"]


async def test_missing_queue_returns_404(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/queues/00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


async def test_queue_pagination_validation(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/queues?limit=0")

    assert response.status_code == 422
    assert response.json()["code"] == "request_validation_failed"


async def test_queue_stats_through_api(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)
    await api_client.post(
        "/api/v1/jobs",
        json={"name": "receipt", "task_type": "email.send", "queue_id": queue["id"]},
    )

    response = await api_client.get(f"/api/v1/queues/{queue['id']}/stats")

    assert response.status_code == 200
    body = response.json()
    assert body["total_jobs"] == 1
    assert body["counts"]["QUEUED"] == 1
    assert body["counts"]["FAILED"] == 0


async def test_queue_scoped_job_listing(api_client: AsyncClient) -> None:
    email = await create_queue(api_client, "email")
    reports = await create_queue(api_client, "reports")
    await api_client.post(
        "/api/v1/jobs",
        json={"name": "email job", "task_type": "email.send", "queue_id": email["id"]},
    )
    await api_client.post(
        "/api/v1/jobs",
        json={"name": "report job", "task_type": "report.build", "queue_id": reports["id"]},
    )

    response = await api_client.get(f"/api/v1/queues/{email['id']}/jobs")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "email job"
