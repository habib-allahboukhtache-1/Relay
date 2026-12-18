import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from relay.services.jobs import JobService
from tests.integration.support import requires_database

pytestmark = requires_database


async def create_queue(client: AsyncClient, name: str = "email") -> dict:
    response = await client.post("/api/v1/queues", json={"name": name, "default_priority": 10})
    assert response.status_code == 201, response.text
    return response.json()


async def submit_job(client: AsyncClient, queue_id: str, **overrides):
    payload = {
        "name": "Send receipt",
        "task_type": "email.send",
        "queue_id": queue_id,
        "payload": {"to": "person@example.com"},
        "metadata": {"source": "checkout"},
    }
    payload.update(overrides)
    return await client.post("/api/v1/jobs", json=payload)


async def test_submit_and_retrieve_job(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)

    created = await submit_job(api_client, queue["id"], priority=40)
    assert created.status_code == 201, created.text
    job = created.json()
    assert job["priority"] == 40
    assert job["status"] == "QUEUED"
    assert job["metadata"] == {"source": "checkout"}

    fetched = await api_client.get(f"/api/v1/jobs/{job['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == job["id"]


async def test_list_filter_and_search_jobs(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)
    first = (await submit_job(api_client, queue["id"], name="Send receipt")).json()
    await submit_job(api_client, queue["id"], name="Build report", task_type="report.build")
    await api_client.post(f"/api/v1/jobs/{first['id']}/cancel")

    by_status = await api_client.get("/api/v1/jobs?status=CANCELLED")
    by_queue = await api_client.get(f"/api/v1/jobs?queue_id={queue['id']}")
    by_priority = await api_client.get("/api/v1/jobs?priority=10")
    by_search = await api_client.get("/api/v1/jobs?q=report")

    assert by_status.json()["total"] == 1
    assert by_queue.json()["total"] == 2
    assert by_priority.json()["total"] == 2
    assert by_search.json()["total"] == 1
    assert by_search.json()["items"][0]["name"] == "Build report"


async def test_jobs_are_paginated(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)
    for index in range(3):
        await submit_job(api_client, queue["id"], name=f"job-{index}")

    response = await api_client.get("/api/v1/jobs?limit=2&offset=0")

    body = response.json()
    assert body["total"] == 3
    assert len(body["items"]) == 2
    assert body["limit"] == 2


async def test_future_scheduled_job_is_pending(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)
    scheduled_at = (datetime.now(UTC) + timedelta(hours=2)).isoformat()

    response = await submit_job(api_client, queue["id"], scheduled_at=scheduled_at)

    assert response.json()["status"] == "PENDING"


async def test_cancel_eligible_job(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)
    job = (await submit_job(api_client, queue["id"])).json()

    response = await api_client.post(f"/api/v1/jobs/{job['id']}/cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"
    assert response.json()["cancelled_at"] is not None


async def test_cancel_running_job_requests_cooperative_cancellation(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    queue = await create_queue(api_client)
    job = (await submit_job(api_client, queue["id"])).json()
    await JobService(session).start(uuid.UUID(job["id"]))

    response = await api_client.post(f"/api/v1/jobs/{job['id']}/cancel")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "RUNNING"
    assert body["cancel_requested_at"] is not None


async def test_cancel_completed_job_is_invalid_transition(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    queue = await create_queue(api_client)
    job = (await submit_job(api_client, queue["id"])).json()
    service = JobService(session)
    job_id = uuid.UUID(job["id"])
    await service.start(job_id)
    await service.complete(job_id, result={"ok": True})

    response = await api_client.post(f"/api/v1/jobs/{job['id']}/cancel")

    assert response.status_code == 409
    assert response.json()["code"] == "invalid_job_transition"


async def test_submit_to_unknown_queue_returns_404(api_client: AsyncClient) -> None:
    response = await submit_job(api_client, str(uuid.uuid4()))

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


async def test_submit_to_inactive_queue_returns_409(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)
    await api_client.post(f"/api/v1/queues/{queue['id']}/deactivate")

    response = await submit_job(api_client, queue["id"])

    assert response.status_code == 409
    assert response.json()["code"] == "queue_inactive"


async def test_invalid_priority_is_rejected(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)

    response = await submit_job(api_client, queue["id"], priority=101)

    assert response.status_code == 422
    assert response.json()["code"] == "request_validation_failed"


async def test_oversized_payload_is_rejected(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)

    response = await submit_job(api_client, queue["id"], payload={"blob": "x" * (256 * 1024)})

    assert response.status_code == 422
    assert response.json()["code"] == "request_validation_failed"


async def test_missing_job_returns_404(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/jobs/00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


async def test_openapi_documents_engine_routes(api_client: AsyncClient) -> None:
    response = await api_client.get("/openapi.json")

    paths = response.json()["paths"]
    assert "/api/v1/jobs" in paths
    assert "/api/v1/jobs/{job_id}/cancel" in paths
    assert "/api/v1/queues/{queue_id}/stats" in paths
