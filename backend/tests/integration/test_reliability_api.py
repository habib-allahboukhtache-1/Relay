import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.job import Job
from tests.integration.support import requires_database

pytestmark = requires_database


async def create_queue(client: AsyncClient, name: str = "email", **overrides) -> dict:
    payload = {"name": name, **overrides}
    response = await client.post("/api/v1/queues", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def register_worker(
    client: AsyncClient, name: str = "worker-a", queues: list[str] | None = None
) -> dict:
    response = await client.post(
        "/internal/v1/workers/register",
        json={
            "name": name,
            "hostname": "host",
            "version": "0.1.0",
            "supported_queues": queues or ["email"],
            "max_concurrency": 2,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def submit(client: AsyncClient, queue_id: str, **overrides):
    payload = {"name": "Reliable job", "task_type": "email.send", "queue_id": queue_id}
    payload.update(overrides)
    return await client.post("/api/v1/jobs", json=payload)


async def claim(client: AsyncClient, worker: dict, queue_id: str, **overrides) -> dict:
    await submit(client, queue_id, **overrides)
    response = await client.post("/internal/v1/jobs/claim", headers=auth(worker["token"]))
    assert response.status_code == 200, response.text
    return response.json()


async def fail_claim(client: AsyncClient, worker: dict, claimed: dict, **overrides):
    body = {
        "fencing_token": claimed["fencing_token"],
        "code": "handler_exception",
        "message": "boom",
        "retryable": False,
    }
    body.update(overrides)
    return await client.post(
        f"/internal/v1/assignments/{claimed['assignment_id']}/fail",
        json=body,
        headers=auth(worker["token"]),
    )


async def test_idempotent_submission_header(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)
    headers = {"Idempotency-Key": "order-42"}

    first = await api_client.post(
        "/api/v1/jobs",
        json={"name": "receipt", "task_type": "email.send", "queue_id": queue["id"]},
        headers=headers,
    )
    replay = await api_client.post(
        "/api/v1/jobs",
        json={"name": "receipt", "task_type": "email.send", "queue_id": queue["id"]},
        headers=headers,
    )
    conflict = await api_client.post(
        "/api/v1/jobs",
        json={"name": "different", "task_type": "email.send", "queue_id": queue["id"]},
        headers=headers,
    )

    assert first.status_code == 201
    assert replay.status_code == 200
    assert replay.headers["Idempotent-Replayed"] == "true"
    assert replay.json()["id"] == first.json()["id"]
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "idempotency_key_conflict"


async def test_dead_letter_inspection_requeue_and_discard(
    api_client: AsyncClient,
) -> None:
    queue = await create_queue(api_client)
    worker = await register_worker(api_client)
    claimed = await claim(api_client, worker, queue["id"])
    failed = await fail_claim(api_client, worker, claimed)
    assert failed.status_code == 200, failed.text
    original_job_id = claimed["job"]["id"]

    listed = await api_client.get("/api/v1/dead-letters")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    entry = listed.json()["items"][0]

    detail = await api_client.get(f"/api/v1/dead-letters/{entry['id']}")
    assert detail.status_code == 200
    assert detail.json()["job"]["id"] == original_job_id
    assert len(detail.json()["attempts"]) == 1

    requeued = await api_client.post(f"/api/v1/dead-letters/{entry['id']}/requeue")
    assert requeued.status_code == 200
    new_job = requeued.json()["job"]
    assert new_job["id"] != original_job_id
    assert new_job["replayed_from_job_id"] == original_job_id
    assert new_job["status"] == "QUEUED"

    discard_without_confirm = await api_client.post(
        f"/api/v1/dead-letters/{entry['id']}/discard", json={"confirm": False}
    )
    assert discard_without_confirm.status_code == 409

    second_queue = await create_queue(api_client, "other")
    second_worker = await register_worker(api_client, "worker-b", ["other"])
    second_claim = await claim(api_client, second_worker, second_queue["id"])
    await fail_claim(api_client, second_worker, second_claim)
    entries = (await api_client.get("/api/v1/dead-letters")).json()["items"]
    second_entry = next(item for item in entries if item["job_id"] == second_claim["job"]["id"])

    discarded = await api_client.post(
        f"/api/v1/dead-letters/{second_entry['id']}/discard",
        json={"confirm": True, "reason": "duplicate incident"},
    )
    assert discarded.status_code == 200
    assert discarded.json()["discarded_at"] is not None


async def test_attempt_history_and_recovery_summary(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    queue = await create_queue(api_client)
    worker = await register_worker(api_client)
    claimed = await claim(api_client, worker, queue["id"])
    await fail_claim(api_client, worker, claimed, retryable=True)
    job_id = claimed["job"]["id"]

    attempts = await api_client.get(f"/api/v1/jobs/{job_id}/attempts")
    assert attempts.status_code == 200
    attempt = attempts.json()["items"][0]
    assert attempt["status"] == "FAILED"
    assert attempt["failure_reason"] == "handler_exception"

    single = await api_client.get(f"/api/v1/jobs/{job_id}/attempts/{attempt['id']}")
    assert single.status_code == 200
    assert single.json()["error"]["category"] == "RETRYABLE"

    summary = await api_client.get("/api/v1/recovery/summary")
    assert summary.status_code == 200
    assert summary.json()["retry_wait_jobs"] == 1
    assert summary.json()["active_assignments"] == 0

    job = await session.get(Job, uuid.UUID(job_id))
    assert job is not None
    job.next_retry_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()

    retries = await api_client.get("/api/v1/retries")
    assert retries.status_code == 200
    assert retries.json()["total"] == 1


async def test_retry_policy_update_and_cancel_retry_wait(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    queue = await create_queue(api_client)
    worker = await register_worker(api_client)
    claimed = await claim(api_client, worker, queue["id"])
    await fail_claim(api_client, worker, claimed, retryable=True)
    job_id = claimed["job"]["id"]

    updated = await api_client.patch(
        f"/api/v1/jobs/{job_id}/retry-policy",
        json={
            "retry_policy": {
                "max_attempts": 5,
                "strategy": "FIXED",
                "initial_delay_seconds": 1,
                "max_delay_seconds": 10,
                "backoff_multiplier": 2,
                "jitter": 0,
            }
        },
    )
    assert updated.status_code == 200
    assert updated.json()["retry_policy"]["max_attempts"] == 5

    cancelled = await api_client.post(f"/api/v1/jobs/{job_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"

    rejected = await api_client.patch(
        f"/api/v1/jobs/{job_id}/retry-policy",
        json={"retry_policy": {"max_attempts": 1}},
    )
    assert rejected.status_code == 409
