import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from relay.db.session import AsyncSessionLocal
from relay.models.job_status import JobStatus
from relay.models.queue import Queue
from relay.models.worker import Worker
from relay.models.worker_status import WorkerStatus
from relay.schemas.assignments import AssignmentComplete, AssignmentFailure
from relay.schemas.jobs import JobCreate
from relay.schemas.queues import QueueCreate
from relay.schemas.workers import WorkerRegister
from relay.services.assignments import AssignmentService
from relay.services.errors import (
    AssignmentNotActiveError,
    AssignmentOwnershipError,
    InvalidFencingTokenError,
    WorkerAtCapacityError,
)
from relay.services.jobs import JobService
from relay.services.queues import QueueService
from relay.services.recovery import RecoveryService
from relay.services.workers import WorkerService
from tests.integration.support import job_payload, queue_payload, requires_database

pytestmark = requires_database


async def make_queue(session: AsyncSession, name: str = "email") -> Queue:
    return await QueueService(session).create(QueueCreate(**queue_payload(name)))


async def make_worker(
    session: AsyncSession, *, name: str = "worker-a", concurrency: int = 2, queues=None
) -> Worker:
    worker, _ = await WorkerService(session).register(
        WorkerRegister(
            name=name,
            hostname="test-host",
            version="0.1.0",
            supported_queues=queues or ["email"],
            max_concurrency=concurrency,
        )
    )
    return worker


async def make_job(session: AsyncSession, queue: Queue, **overrides):
    return await JobService(session).submit(JobCreate(**job_payload(str(queue.id), **overrides)))


async def test_claim_marks_job_running_and_creates_assignment(
    session: AsyncSession,
) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    job = await make_job(session, queue)

    claimed = await AssignmentService(session).claim(worker.id)

    assert claimed is not None
    assert claimed.job.id == job.id
    assert claimed.job.status is JobStatus.RUNNING
    assert claimed.job.started_at is not None
    assert claimed.assignment.worker_id == worker.id
    assert claimed.assignment.attempt_number == 1
    assert worker.active_jobs == 1


async def test_claim_returns_none_without_eligible_jobs(session: AsyncSession) -> None:
    await make_queue(session)
    worker = await make_worker(session)

    assert await AssignmentService(session).claim(worker.id) is None


async def test_claims_follow_priority_then_fifo(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session, concurrency=3)
    service = AssignmentService(session)
    low_first = await make_job(session, queue, name="low-first", priority=5)
    high = await make_job(session, queue, name="high", priority=90)
    low_second = await make_job(session, queue, name="low-second", priority=5)

    claimed = [(await service.claim(worker.id)).job for _ in range(3)]

    assert [job.id for job in claimed] == [high.id, low_first.id, low_second.id]


async def test_claim_respects_queue_subscription(session: AsyncSession) -> None:
    email = await make_queue(session, "email")
    reports = await make_queue(session, "reports")
    worker = await make_worker(session, queues=["email"])
    job = await make_job(session, reports)

    assert await AssignmentService(session).claim(worker.id) is None
    await session.refresh(job)
    assert job.status is JobStatus.QUEUED
    assert email.id != reports.id


async def test_inactive_queue_is_not_claimed(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    await make_job(session, queue)
    await QueueService(session).set_active(queue.id, active=False)

    assert await AssignmentService(session).claim(worker.id) is None


async def test_claim_respects_worker_capacity(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session, concurrency=1)
    await make_job(session, queue)
    await make_job(session, queue)
    service = AssignmentService(session)
    await service.claim(worker.id)

    with pytest.raises(WorkerAtCapacityError):
        await service.claim(worker.id)


async def test_concurrent_workers_never_claim_the_same_job(
    session: AsyncSession,
) -> None:
    queue = await make_queue(session)
    first = await make_worker(session, name="worker-a", concurrency=10)
    second = await make_worker(session, name="worker-b", concurrency=10)
    for index in range(5):
        await make_job(session, queue, name=f"job-{index}")

    async def drain(worker_id: uuid.UUID) -> list[uuid.UUID]:
        claimed_ids: list[uuid.UUID] = []
        async with AsyncSessionLocal() as own_session:
            service = AssignmentService(own_session)
            while True:
                try:
                    result = await service.claim(worker_id)
                except WorkerAtCapacityError:
                    break
                if result is None:
                    break
                claimed_ids.append(result.job.id)
        return claimed_ids

    first_claims, second_claims = await asyncio.gather(drain(first.id), drain(second.id))
    all_claims = first_claims + second_claims

    assert len(all_claims) == 5
    assert len(set(all_claims)) == 5


async def test_successful_report_completes_job_and_releases_capacity(
    session: AsyncSession,
) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session, concurrency=1)
    await make_job(session, queue)
    service = AssignmentService(session)
    claimed = await service.claim(worker.id)
    assert claimed is not None
    assert worker.status is WorkerStatus.BUSY

    assignment, job = await service.complete(
        worker.id,
        claimed.assignment.id,
        AssignmentComplete(
            fencing_token=claimed.assignment.fencing_token,
            result={"delivered": True},
            execution_metadata={"duration_ms": 12},
        ),
    )

    assert assignment.status.value == "COMPLETED"
    assert job.status is JobStatus.COMPLETED
    assert job.result == {"delivered": True}
    assert job.completed_at is not None
    assert worker.active_jobs == 0
    assert worker.status is WorkerStatus.ONLINE


async def test_failed_report_records_error(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    await make_job(session, queue)
    service = AssignmentService(session)
    claimed = await service.claim(worker.id)
    assert claimed is not None

    assignment, job = await service.fail(
        worker.id,
        claimed.assignment.id,
        AssignmentFailure(
            fencing_token=claimed.assignment.fencing_token,
            code="task_failed",
            message="boom",
            retryable=False,
        ),
    )

    assert assignment.status.value == "FAILED"
    assert assignment.failure_reason == "task_failed"
    assert assignment.error_category == "PERMANENT"
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert job.error["code"] == "task_failed"
    assert job.error["category"] == "PERMANENT"
    assert job.failure_reason == "task_failed"


async def test_worker_cannot_report_another_workers_assignment(
    session: AsyncSession,
) -> None:
    queue = await make_queue(session)
    owner = await make_worker(session, name="owner")
    intruder = await make_worker(session, name="intruder")
    await make_job(session, queue)
    claimed = await AssignmentService(session).claim(owner.id)
    assert claimed is not None

    with pytest.raises(AssignmentOwnershipError):
        await AssignmentService(session).complete(
            intruder.id,
            claimed.assignment.id,
            AssignmentComplete(fencing_token=claimed.assignment.fencing_token),
        )


async def test_stale_fencing_token_is_rejected(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    await make_job(session, queue)
    claimed = await AssignmentService(session).claim(worker.id)
    assert claimed is not None

    with pytest.raises(InvalidFencingTokenError):
        await AssignmentService(session).complete(
            worker.id,
            claimed.assignment.id,
            AssignmentComplete(fencing_token=uuid.uuid4()),
        )


async def test_duplicate_report_is_rejected(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    await make_job(session, queue)
    service = AssignmentService(session)
    claimed = await service.claim(worker.id)
    assert claimed is not None
    report = AssignmentComplete(fencing_token=claimed.assignment.fencing_token)
    await service.complete(worker.id, claimed.assignment.id, report)

    with pytest.raises(AssignmentNotActiveError):
        await service.complete(worker.id, claimed.assignment.id, report)


async def test_late_report_after_expiry_is_rejected(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    await make_job(session, queue)
    service = AssignmentService(session)
    claimed = await service.claim(worker.id)
    assert claimed is not None
    claimed.assignment.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()
    await RecoveryService(session).recover()
    await session.refresh(claimed.assignment)
    assert claimed.assignment.status.value == "EXPIRED"

    with pytest.raises(AssignmentNotActiveError):
        await service.complete(
            worker.id,
            claimed.assignment.id,
            AssignmentComplete(fencing_token=claimed.assignment.fencing_token),
        )


async def test_assignment_listing_for_worker(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    await make_job(session, queue)
    await make_job(session, queue)
    service = AssignmentService(session)
    await service.claim(worker.id)
    await service.claim(worker.id)

    assignments, total = await service.list_for_worker(worker.id)

    assert total == 2
    assert len(assignments) == 2


async def test_assignment_listing_filters_multiple_job_ids(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session, concurrency=5)
    jobs = [await make_job(session, queue, name=f"job-{index}") for index in range(3)]
    service = AssignmentService(session)
    for _ in jobs:
        await service.claim(worker.id)

    assignments, total = await service.list_all(job_ids=[jobs[0].id, jobs[1].id])

    assert total == 2
    assert {item.job_id for item in assignments} == {jobs[0].id, jobs[1].id}
