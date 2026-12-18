import uuid

from httpx import AsyncClient

from tests.integration.support import requires_database

pytestmark = requires_database


async def create_queue(client: AsyncClient, name: str = "email") -> dict:
    response = await client.post("/api/v1/queues", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


async def register_worker(
    client: AsyncClient,
    *,
    name: str = "worker-a",
    queues: list[str] | None = None,
    concurrency: int = 2,
) -> dict:
    response = await client.post(
        "/internal/v1/workers/register",
        json={
            "name": name,
            "hostname": "test-host",
            "version": "0.1.0",
            "supported_queues": queues or ["email"],
            "max_concurrency": concurrency,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def submit_job(client: AsyncClient, queue_id: str, **overrides) -> dict:
    payload = {"name": "Send receipt", "task_type": "email.send", "queue_id": queue_id}
    payload.update(overrides)
    response = await client.post("/api/v1/jobs", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def test_registration_and_authentication(api_client: AsyncClient) -> None:
    await create_queue(api_client)

    registration = await register_worker(api_client)
    token = registration["token"]

    assert registration["status"] == "ONLINE"
    assert registration["heartbeat_interval_seconds"] > 0
    assert registration["lease_seconds"] > 0

    me = await api_client.get("/internal/v1/workers/me", headers=auth(token))
    assert me.status_code == 200
    assert me.json()["supported_queues"] == ["email"]
    assert "token" not in me.json()
    assert "token_hash" not in me.json()


async def test_duplicate_registration_is_rejected(api_client: AsyncClient) -> None:
    await create_queue(api_client)
    await register_worker(api_client)

    response = await api_client.post(
        "/internal/v1/workers/register",
        json={
            "name": "worker-a",
            "hostname": "other-host",
            "version": "0.1.0",
            "supported_queues": ["email"],
            "max_concurrency": 1,
        },
    )

    assert response.status_code == 409
    assert response.json()["code"] == "worker_name_conflict"


async def test_invalid_or_missing_worker_token(api_client: AsyncClient) -> None:
    await create_queue(api_client)
    await register_worker(api_client)

    missing = await api_client.post("/internal/v1/workers/heartbeat", json={})
    invalid = await api_client.post(
        "/internal/v1/workers/heartbeat",
        json={},
        headers=auth("not-a-real-token"),
    )

    assert missing.status_code == 401
    assert missing.json()["code"] == "invalid_worker_token"
    assert missing.headers["www-authenticate"] == "Bearer"
    assert invalid.status_code == 401


async def test_heartbeat_updates_worker(api_client: AsyncClient) -> None:
    await create_queue(api_client)
    registration = await register_worker(api_client)

    response = await api_client.post(
        "/internal/v1/workers/heartbeat",
        json={},
        headers=auth(registration["token"]),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["worker_id"] == registration["worker_id"]
    assert body["lease_seconds"] > 0
    assert body["drain_requested"] is False
    assert body["server_time"]


async def test_claim_execute_and_complete(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)
    registration = await register_worker(api_client, concurrency=2)
    job = await submit_job(api_client, queue["id"])

    claim = await api_client.post("/internal/v1/jobs/claim", headers=auth(registration["token"]))
    assert claim.status_code == 200
    claimed = claim.json()
    assert claimed["job"]["id"] == job["id"]
    assert claimed["job"]["status"] == "RUNNING"

    empty = await api_client.post("/internal/v1/jobs/claim", headers=auth(registration["token"]))
    assert empty.status_code == 204

    completed = await api_client.post(
        f"/internal/v1/assignments/{claimed['assignment_id']}/complete",
        json={
            "fencing_token": claimed["fencing_token"],
            "result": {"delivered": True},
            "execution_metadata": {"duration_ms": 3},
        },
        headers=auth(registration["token"]),
    )

    assert completed.status_code == 200
    body = completed.json()
    assert body["assignment"]["status"] == "COMPLETED"
    assert body["job"]["status"] == "COMPLETED"
    assert body["job"]["result"] == {"delivered": True}


async def test_claim_respects_capacity(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)
    registration = await register_worker(api_client, concurrency=1)
    await submit_job(api_client, queue["id"])
    await submit_job(api_client, queue["id"])
    await api_client.post("/internal/v1/jobs/claim", headers=auth(registration["token"]))

    response = await api_client.post("/internal/v1/jobs/claim", headers=auth(registration["token"]))

    assert response.status_code == 409
    assert response.json()["code"] == "worker_at_capacity"


async def test_failed_execution_report(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)
    registration = await register_worker(api_client)
    await submit_job(api_client, queue["id"])
    claimed = (
        await api_client.post("/internal/v1/jobs/claim", headers=auth(registration["token"]))
    ).json()

    response = await api_client.post(
        f"/internal/v1/assignments/{claimed['assignment_id']}/fail",
        json={
            "fencing_token": claimed["fencing_token"],
            "code": "handler_exception",
            "message": "handler exploded",
            "error_type": "RuntimeError",
            "retryable": False,
        },
        headers=auth(registration["token"]),
    )

    assert response.status_code == 200
    assert response.json()["job"]["status"] == "FAILED"
    assert response.json()["job"]["failure_reason"] == "handler_exception"


async def test_assignment_ownership_and_fencing_are_enforced(
    api_client: AsyncClient,
) -> None:
    queue = await create_queue(api_client)
    owner = await register_worker(api_client, name="owner")
    intruder = await register_worker(api_client, name="intruder")
    await submit_job(api_client, queue["id"])
    claimed = (
        await api_client.post("/internal/v1/jobs/claim", headers=auth(owner["token"]))
    ).json()

    wrong_worker = await api_client.post(
        f"/internal/v1/assignments/{claimed['assignment_id']}/complete",
        json={"fencing_token": claimed["fencing_token"]},
        headers=auth(intruder["token"]),
    )
    wrong_token = await api_client.post(
        f"/internal/v1/assignments/{claimed['assignment_id']}/complete",
        json={"fencing_token": str(uuid.uuid4())},
        headers=auth(owner["token"]),
    )

    assert wrong_worker.status_code == 403
    assert wrong_worker.json()["code"] == "assignment_owned_by_other_worker"
    assert wrong_token.status_code == 409
    assert wrong_token.json()["code"] == "invalid_fencing_token"


async def test_management_worker_views_and_lifecycle(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)
    registration = await register_worker(api_client, concurrency=1)
    await submit_job(api_client, queue["id"])
    claimed = (
        await api_client.post("/internal/v1/jobs/claim", headers=auth(registration["token"]))
    ).json()

    listed = await api_client.get("/api/v1/workers?status=BUSY")
    detail = await api_client.get(f"/api/v1/workers/{registration['worker_id']}")
    assignments = await api_client.get(f"/api/v1/workers/{registration['worker_id']}/assignments")

    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert detail.json()["active_jobs"] == 1
    assert assignments.json()["total"] == 1
    assert assignments.json()["items"][0]["id"] == claimed["assignment_id"]

    blocked_deregistration = await api_client.post(
        f"/api/v1/workers/{registration['worker_id']}/deregister"
    )
    assert blocked_deregistration.status_code == 409
    assert blocked_deregistration.json()["code"] == "worker_has_active_jobs"

    await api_client.post(
        f"/internal/v1/assignments/{claimed['assignment_id']}/complete",
        json={"fencing_token": claimed["fencing_token"]},
        headers=auth(registration["token"]),
    )
    drained = await api_client.post(f"/api/v1/workers/{registration['worker_id']}/drain")
    assert drained.json()["status"] == "DRAINING"

    removed = await api_client.post(f"/api/v1/workers/{registration['worker_id']}/deregister")
    assert removed.status_code == 200
    assert removed.json()["status"] == "OFFLINE"

    stale_heartbeat = await api_client.post(
        "/internal/v1/workers/heartbeat",
        json={},
        headers=auth(registration["token"]),
    )
    assert stale_heartbeat.status_code == 401
    assert stale_heartbeat.json()["code"] == "worker_offline"


async def test_openapi_documents_worker_protocol(api_client: AsyncClient) -> None:
    response = await api_client.get("/openapi.json")

    paths = response.json()["paths"]
    assert "/internal/v1/workers/register" in paths
    assert "/internal/v1/workers/heartbeat" in paths
    assert "/internal/v1/jobs/claim" in paths
    assert "/internal/v1/assignments/{assignment_id}/complete" in paths
    assert "/api/v1/workers" in paths
