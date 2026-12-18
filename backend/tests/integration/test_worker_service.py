import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from relay.db.session import AsyncSessionLocal
from relay.models.assignment_status import AssignmentStatus
from relay.models.job_status import JobStatus
from relay.models.queue import Queue
from relay.models.worker import Worker
from relay.models.worker_status import WorkerStatus
from relay.schemas.jobs import JobCreate
from relay.schemas.queues import QueueCreate
from relay.schemas.workers import WorkerHeartbeat, WorkerRegister
from relay.services.assignments import AssignmentService
from relay.services.errors import (
    AssignmentNotFoundError,
    AssignmentOwnershipError,
    NotFoundError,
    WorkerAuthenticationError,
    WorkerHasActiveJobsError,
    WorkerNameConflictError,
    WorkerNotEligibleError,
    WorkerOfflineError,
)
from relay.services.jobs import JobService
from relay.services.queues import QueueService
from relay.services.recovery import RecoveryService
from relay.services.workers import WorkerService
from tests.integration.support import job_payload, queue_payload, requires_database

pytestmark = requires_database


async def make_queue(session: AsyncSession, name: str = "email") -> Queue:
    return await QueueService(session).create(QueueCreate(**queue_payload(name)))


async def register_worker(
    session: AsyncSession,
    *,
    name: str = "worker-a",
    queues: list[str] | None = None,
    concurrency: int = 2,
) -> tuple[Worker, str]:
    return await WorkerService(session).register(
        WorkerRegister(
            name=name,
            hostname="test-host",
            version="0.1.0",
            supported_queues=queues or ["email"],
            max_concurrency=concurrency,
        )
    )


async def submit_and_claim(session: AsyncSession, queue: Queue, worker: Worker):
    job = await JobService(session).submit(JobCreate(**job_payload(str(queue.id))))
    claimed = await AssignmentService(session).claim(worker.id)
    assert claimed is not None
    return job, claimed


async def test_registration_creates_online_worker_with_hashed_token(
    session: AsyncSession,
) -> None:
    await make_queue(session)

    worker, token = await register_worker(session)
    loaded = await WorkerService(session).get(worker.id)

    assert worker.status is WorkerStatus.ONLINE
    assert token
    assert worker.token_hash != token
    assert len(worker.token_hash) == 64
    assert loaded.supported_queue_names == ["email"]


async def test_duplicate_worker_name_is_rejected(session: AsyncSession) -> None:
    await make_queue(session)
    await register_worker(session)

    with pytest.raises(WorkerNameConflictError):
        await register_worker(session)


async def test_registration_requires_known_queue(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError, match="missing"):
        await register_worker(session, queues=["missing"])


async def test_offline_worker_can_reregister_with_a_new_token(
    session: AsyncSession,
) -> None:
    await make_queue(session)
    worker, first_token = await register_worker(session)
    await WorkerService(session).deregister(worker.id)

    replacement, second_token = await register_worker(session)

    assert replacement.id == worker.id
    assert second_token != first_token
    with pytest.raises(WorkerAuthenticationError):
        await WorkerService(session).authenticate(first_token)


async def test_concurrent_registration_has_one_winner(session: AsyncSession) -> None:
    await make_queue(session)

    async def register_once():
        async with AsyncSessionLocal() as own_session:
            try:
                return await WorkerService(own_session).register(
                    WorkerRegister(
                        name="race-worker",
                        hostname="host",
                        version="0.1.0",
                        supported_queues=["email"],
                        max_concurrency=1,
                    )
                )
            except WorkerNameConflictError as exc:
                return exc

    outcomes = await asyncio.gather(register_once(), register_once())

    assert sum(isinstance(outcome, WorkerNameConflictError) for outcome in outcomes) == 1
    assert sum(not isinstance(outcome, WorkerNameConflictError) for outcome in outcomes) == 1


async def test_heartbeat_updates_worker_and_extends_lease(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker, _ = await register_worker(session)
    _, claimed = await submit_and_claim(session, queue, worker)
    before = claimed.assignment.lease_expires_at

    updated, server_time, lease_expires_at, cancelled_ids = await WorkerService(session).heartbeat(
        worker.id,
        WorkerHeartbeat(active_assignment_ids=[claimed.assignment.id]),
    )

    await session.refresh(claimed.assignment)
    assert updated.last_heartbeat_at is not None
    assert server_time.tzinfo is not None
    assert cancelled_ids == []
    assert lease_expires_at > before
    assert claimed.assignment.lease_expires_at > before


async def test_heartbeat_rejects_another_workers_assignment(
    session: AsyncSession,
) -> None:
    queue = await make_queue(session)
    worker_a, _ = await register_worker(session, name="worker-a")
    worker_b, _ = await register_worker(session, name="worker-b")
    _, claimed = await submit_and_claim(session, queue, worker_a)

    with pytest.raises(AssignmentOwnershipError):
        await WorkerService(session).heartbeat(
            worker_b.id,
            WorkerHeartbeat(active_assignment_ids=[claimed.assignment.id]),
        )


async def test_heartbeat_rejects_unknown_assignment(session: AsyncSession) -> None:
    await make_queue(session)
    worker, _ = await register_worker(session)

    with pytest.raises(AssignmentNotFoundError):
        await WorkerService(session).heartbeat(
            worker.id,
            WorkerHeartbeat(active_assignment_ids=[uuid.uuid4()]),
        )


async def test_draining_worker_cannot_claim(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker, _ = await register_worker(session)
    await JobService(session).submit(JobCreate(**job_payload(str(queue.id))))
    await WorkerService(session).request_drain(worker.id)

    with pytest.raises(WorkerNotEligibleError):
        await AssignmentService(session).claim(worker.id)


async def test_deregistration_with_active_job_requests_drain(
    session: AsyncSession,
) -> None:
    queue = await make_queue(session)
    worker, _ = await register_worker(session)
    await submit_and_claim(session, queue, worker)

    with pytest.raises(WorkerHasActiveJobsError):
        await WorkerService(session).deregister(worker.id)

    await session.refresh(worker)
    assert worker.status is WorkerStatus.DRAINING


async def test_deregistration_revokes_worker_availability(
    session: AsyncSession,
) -> None:
    await make_queue(session)
    worker, token = await register_worker(session)
    removed = await WorkerService(session).deregister(worker.id)

    assert removed.status is WorkerStatus.OFFLINE
    assert removed.deregistered_at is not None
    with pytest.raises(WorkerOfflineError):
        await WorkerService(session).authenticate(token)


async def test_reaper_marks_workers_unhealthy_then_offline(
    session: AsyncSession,
) -> None:
    await make_queue(session)
    worker, _ = await register_worker(session)
    service = WorkerService(session)

    worker.last_heartbeat_at = datetime.now(UTC) - timedelta(seconds=40)
    await session.commit()
    first = await service.reap_workers()
    await session.refresh(worker)
    assert first.workers_marked_unhealthy == 1
    assert worker.status is WorkerStatus.UNHEALTHY

    worker.last_heartbeat_at = datetime.now(UTC) - timedelta(seconds=100)
    await session.commit()
    second = await service.reap_workers()
    await session.refresh(worker)
    assert second.workers_marked_offline == 1
    assert worker.status is WorkerStatus.OFFLINE


async def test_reaper_expires_stale_assignment_and_fails_job(
    session: AsyncSession,
) -> None:
    queue = await make_queue(session)
    worker, _ = await register_worker(session)
    job, claimed = await submit_and_claim(session, queue, worker)
    claimed.assignment.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()

    summary = await RecoveryService(session).recover()

    await session.refresh(claimed.assignment)
    await session.refresh(job)
    await session.refresh(worker)
    assert summary.expired_assignments == 1
    assert summary.retried_jobs == 1
    assert claimed.assignment.status is AssignmentStatus.EXPIRED
    assert job.status is JobStatus.RETRY_WAIT
    assert job.failure_reason == "assignment_expired"
    assert job.next_retry_at is not None
    assert worker.active_jobs == 0


async def test_worker_listing_filters_status(session: AsyncSession) -> None:
    await make_queue(session)
    first, _ = await register_worker(session, name="worker-a")
    await register_worker(session, name="worker-b")
    await WorkerService(session).request_drain(first.id)

    workers, total = await WorkerService(session).list_workers(status=WorkerStatus.DRAINING)

    assert total == 1
    assert workers[0].name == "worker-a"


async def test_drained_worker_can_resume(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker, _ = await register_worker(session)
    await WorkerService(session).request_drain(worker.id)

    resumed = await WorkerService(session).resume(worker.id)

    assert resumed.status is WorkerStatus.ONLINE
    assert resumed.draining_requested is False
    await JobService(session).submit(JobCreate(**job_payload(str(queue.id))))
    assert await AssignmentService(session).claim(worker.id) is not None
