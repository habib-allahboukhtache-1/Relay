import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.db.session import AsyncSessionLocal
from relay.domain.retry import RetryPolicy
from relay.models.assignment_status import AssignmentStatus
from relay.models.dead_letter import DeadLetterEntry
from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.models.queue import Queue
from relay.models.worker import Worker
from relay.schemas.assignments import AssignmentCancellation, AssignmentFailure
from relay.schemas.jobs import JobCreate
from relay.schemas.queues import QueueCreate
from relay.schemas.workers import WorkerHeartbeat, WorkerRegister
from relay.services.assignments import AssignmentService
from relay.services.errors import IdempotencyKeyConflictError
from relay.services.jobs import JobService
from relay.services.queues import QueueService
from relay.services.recovery import RecoveryService
from relay.services.retry_scheduler import RetryScheduler
from relay.services.workers import WorkerService
from tests.integration.support import job_payload, queue_payload, requires_database

pytestmark = requires_database


async def make_queue(session: AsyncSession, name: str = "email") -> Queue:
    return await QueueService(session).create(QueueCreate(**queue_payload(name)))


async def make_worker(session: AsyncSession, name: str = "worker-a") -> Worker:
    worker, _ = await WorkerService(session).register(
        WorkerRegister(
            name=name,
            hostname="test-host",
            version="0.1.0",
            supported_queues=["email"],
            max_concurrency=2,
        )
    )
    return worker


async def make_job(session: AsyncSession, queue: Queue, **overrides) -> Job:
    return await JobService(session).submit(JobCreate(**job_payload(str(queue.id), **overrides)))


async def claimed_job(session: AsyncSession, queue: Queue, worker: Worker):
    job = await make_job(session, queue)
    claimed = await AssignmentService(session).claim(worker.id)
    assert claimed is not None
    return job, claimed


async def test_retryable_failure_schedules_retry(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    job, claimed = await claimed_job(session, queue, worker)

    assignment, updated = await AssignmentService(session).fail(
        worker.id,
        claimed.assignment.id,
        AssignmentFailure(
            fencing_token=claimed.assignment.fencing_token,
            code="temporary_network",
            message="try again",
            retryable=True,
        ),
    )

    assert assignment.status is AssignmentStatus.FAILED
    assert updated.status is JobStatus.RETRY_WAIT
    assert updated.attempt_count == 1
    assert updated.next_retry_at is not None
    assert updated.failure_reason == "temporary_network"
    assert (
        await session.scalar(select(DeadLetterEntry.id).where(DeadLetterEntry.job_id == job.id))
        is None
    )


async def test_non_retryable_failure_is_dead_lettered(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    job, claimed = await claimed_job(session, queue, worker)

    _, updated = await AssignmentService(session).fail(
        worker.id,
        claimed.assignment.id,
        AssignmentFailure(
            fencing_token=claimed.assignment.fencing_token,
            code="bad_payload",
            message="permanent",
            retryable=False,
        ),
    )

    entry = await session.scalar(select(DeadLetterEntry).where(DeadLetterEntry.job_id == job.id))
    assert updated.status is JobStatus.FAILED
    assert entry is not None
    assert entry.reason == "non_retryable_failure"


async def test_max_attempts_then_dead_letter(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    job = await make_job(session, queue)
    job.retry_policy = RetryPolicy(max_attempts=2, jitter=0).model_dump(mode="json")
    await session.commit()

    service = AssignmentService(session)
    first = await service.claim(worker.id)
    assert first is not None
    await service.fail(
        worker.id,
        first.assignment.id,
        AssignmentFailure(
            fencing_token=first.assignment.fencing_token,
            code="transient",
            message="again",
            retryable=True,
        ),
    )
    await session.refresh(job)
    assert job.status is JobStatus.RETRY_WAIT

    job.next_retry_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()
    assert await RetryScheduler(session).activate_due() == 1
    await session.refresh(job)
    assert job.status is JobStatus.QUEUED

    second = await service.claim(worker.id)
    assert second is not None
    assert second.assignment.attempt_number == 2
    _, updated = await service.fail(
        worker.id,
        second.assignment.id,
        AssignmentFailure(
            fencing_token=second.assignment.fencing_token,
            code="transient",
            message="again",
            retryable=True,
        ),
    )

    entry = await session.scalar(select(DeadLetterEntry).where(DeadLetterEntry.job_id == job.id))
    assert updated.status is JobStatus.FAILED
    assert entry is not None
    assert entry.reason == "max_attempts_exceeded"


async def test_retry_scheduler_is_concurrent_and_idempotent(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    for _ in range(2):
        job, claimed = await claimed_job(session, queue, worker)
        await AssignmentService(session).fail(
            worker.id,
            claimed.assignment.id,
            AssignmentFailure(
                fencing_token=claimed.assignment.fencing_token,
                code="transient",
                message="again",
                retryable=True,
            ),
        )
        job.next_retry_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()

    async def activate_once() -> int:
        async with AsyncSessionLocal() as own:
            return await RetryScheduler(own).activate_due()

    first, second = await asyncio.gather(activate_once(), activate_once())

    assert first + second == 2
    assert await RetryScheduler(session).activate_due() == 0


async def test_timeout_recovery_is_distinct_from_worker_loss(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    job, claimed = await claimed_job(
        session,
        queue,
        worker,
    )
    claimed.assignment.deadline_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()

    summary = await RecoveryService(session).recover()

    await session.refresh(claimed.assignment)
    await session.refresh(job)
    assert summary.timed_out_assignments == 1
    assert summary.expired_assignments == 0
    assert claimed.assignment.status is AssignmentStatus.TIMED_OUT
    assert job.status is JobStatus.RETRY_WAIT
    assert job.failure_reason == "execution_timeout"


async def test_recovery_is_repeatable(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    _, claimed = await claimed_job(session, queue, worker)
    claimed.assignment.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()

    first = await RecoveryService(session).recover()
    second = await RecoveryService(session).recover()

    assert first.expired_assignments == 1
    assert second.expired_assignments == 0


async def test_cancel_request_prevents_retry(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    job, claimed = await claimed_job(session, queue, worker)
    await JobService(session).cancel(job.id)
    claimed.assignment.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()

    summary = await RecoveryService(session).recover()

    await session.refresh(job)
    await session.refresh(claimed.assignment)
    assert summary.cancelled_assignments == 1
    assert job.status is JobStatus.CANCELLED
    assert claimed.assignment.status is AssignmentStatus.CANCELLED


async def test_heartbeat_reports_cancel_request_and_worker_can_report_it(
    session: AsyncSession,
) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    job, claimed = await claimed_job(session, queue, worker)
    await JobService(session).cancel(job.id)

    _, _, _, cancelled_ids = await WorkerService(session).heartbeat(worker.id, WorkerHeartbeat())
    assert cancelled_ids == [claimed.assignment.id]

    _, updated = await AssignmentService(session).cancel(
        worker.id,
        claimed.assignment.id,
        AssignmentCancellation(fencing_token=claimed.assignment.fencing_token),
    )
    assert updated.status is JobStatus.CANCELLED


async def test_idempotent_submission(session: AsyncSession) -> None:
    queue = await make_queue(session)
    service = JobService(session)
    data = JobCreate(**job_payload(str(queue.id)))

    first = await service.submit_idempotent(data, idempotency_key="order-123")
    replay = await service.submit_idempotent(data, idempotency_key="order-123")

    assert first.replayed is False
    assert replay.replayed is True
    assert replay.job.id == first.job.id

    with pytest.raises(IdempotencyKeyConflictError):
        await service.submit_idempotent(
            JobCreate(**job_payload(str(queue.id), name="different")),
            idempotency_key="order-123",
        )


async def test_concurrent_idempotent_submission_creates_one_job(
    session: AsyncSession,
) -> None:
    queue = await make_queue(session)
    data = JobCreate(**job_payload(str(queue.id)))

    async def submit_once():
        async with AsyncSessionLocal() as own:
            return await JobService(own).submit_idempotent(data, idempotency_key="concurrent-key")

    first, second = await asyncio.gather(submit_once(), submit_once())

    assert first.job.id == second.job.id
    assert {first.replayed, second.replayed} == {False, True}
