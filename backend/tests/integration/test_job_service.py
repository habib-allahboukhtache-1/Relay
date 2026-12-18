import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from relay.db.session import AsyncSessionLocal
from relay.models.job_status import JobStatus
from relay.models.queue import Queue
from relay.schemas.jobs import JobCreate, JobOrder
from relay.schemas.queues import QueueCreate
from relay.services.errors import (
    ConflictError,
    InvalidJobTransitionError,
    NotFoundError,
    QueueInactiveError,
)
from relay.services.jobs import JobService
from relay.services.queues import QueueService
from tests.integration.support import job_payload, queue_payload, requires_database

pytestmark = requires_database


async def create_queue(session: AsyncSession, name: str = "email") -> Queue:
    return await QueueService(session).create(QueueCreate(**queue_payload(name)))


async def submit(session: AsyncSession, queue: Queue, **overrides: object):
    return await JobService(session).submit(JobCreate(**job_payload(str(queue.id), **overrides)))


async def test_submission_uses_queue_default_priority(session: AsyncSession) -> None:
    queue = await create_queue(session)

    job = await submit(session, queue)

    assert job.priority == 10
    assert job.status is JobStatus.QUEUED
    assert job.started_at is None
    assert job.completed_at is None


async def test_explicit_priority_overrides_queue_default(session: AsyncSession) -> None:
    queue = await create_queue(session)

    job = await submit(session, queue, priority=75)

    assert job.priority == 75


async def test_future_schedule_remains_pending(session: AsyncSession) -> None:
    queue = await create_queue(session)

    job = await submit(
        session, queue, scheduled_at=(datetime.now(UTC) + timedelta(hours=1)).isoformat()
    )

    assert job.status is JobStatus.PENDING
    assert job.scheduled_at is not None


async def test_past_schedule_is_queued_immediately(session: AsyncSession) -> None:
    queue = await create_queue(session)

    job = await submit(
        session, queue, scheduled_at=(datetime.now(UTC) - timedelta(hours=1)).isoformat()
    )

    assert job.status is JobStatus.QUEUED


async def test_submission_to_unknown_queue_fails(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await JobService(session).submit(JobCreate(**job_payload(str(uuid.uuid4()))))


async def test_submission_to_inactive_queue_fails(session: AsyncSession) -> None:
    queue = await create_queue(session)
    await QueueService(session).set_active(queue.id, active=False)

    with pytest.raises(QueueInactiveError):
        await submit(session, queue)


async def test_get_missing_job_fails(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await JobService(session).get(uuid.uuid4())


async def test_listing_filters_and_searches(session: AsyncSession) -> None:
    service = JobService(session)
    email = await create_queue(session, "email")
    reports = await create_queue(session, "reports")
    first = await submit(session, email, name="Send receipt", task_type="email.send", priority=5)
    await submit(session, reports, name="Build report", task_type="report.build", priority=50)
    await service.cancel(first.id)

    by_status, status_total = await service.list_jobs(status=JobStatus.CANCELLED)
    by_queue, queue_total = await service.list_jobs(queue_id=reports.id)
    by_priority, priority_total = await service.list_jobs(priority=5)
    by_search, search_total = await service.list_jobs(search="report")

    assert status_total == 1 and by_status[0].id == first.id
    assert queue_total == 1 and by_queue[0].task_type == "report.build"
    assert priority_total == 1 and by_priority[0].id == first.id
    assert search_total == 1 and by_search[0].name == "Build report"


async def test_listing_pagination(session: AsyncSession) -> None:
    queue = await create_queue(session)
    for index in range(5):
        await submit(session, queue, name=f"job-{index}")

    page, total = await JobService(session).list_jobs(
        limit=2, offset=2, order=JobOrder.CREATED_DESC
    )

    assert total == 5
    assert len(page) == 2


async def test_cancel_pending_or_queued_job(session: AsyncSession) -> None:
    queue = await create_queue(session)
    job = await submit(session, queue)

    cancelled = await JobService(session).cancel(job.id)

    assert cancelled.status is JobStatus.CANCELLED
    assert cancelled.cancelled_at is not None


async def test_cancel_running_job_requests_cooperative_cancellation(
    session: AsyncSession,
) -> None:
    queue = await create_queue(session)
    service = JobService(session)
    job = await submit(session, queue)
    await service.start(job.id)

    requested = await service.cancel(job.id)
    repeated = await service.cancel(job.id)

    assert requested.status is JobStatus.RUNNING
    assert requested.cancel_requested_at is not None
    assert repeated.cancel_requested_at == requested.cancel_requested_at


async def test_cancel_terminal_job_is_invalid(session: AsyncSession) -> None:
    queue = await create_queue(session)
    service = JobService(session)
    job = await submit(session, queue)
    await service.start(job.id)
    await service.complete(job.id, result={"ok": True})

    with pytest.raises(InvalidJobTransitionError):
        await service.cancel(job.id)


async def test_start_then_complete_tracks_timestamps(session: AsyncSession) -> None:
    queue = await create_queue(session)
    service = JobService(session)
    job = await submit(session, queue)

    running = await service.start(job.id)
    completed = await service.complete(job.id, result={"sent": True})

    assert running.started_at is not None
    assert completed.status is JobStatus.COMPLETED
    assert completed.completed_at is not None
    assert completed.duration_ms is not None and completed.duration_ms >= 0
    assert completed.result == {"sent": True}


async def test_fail_records_error_information(session: AsyncSession) -> None:
    queue = await create_queue(session)
    service = JobService(session)
    job = await submit(session, queue)
    await service.start(job.id)

    failed = await service.fail(
        job.id,
        error={"code": "smtp_error", "message": "relay refused"},
        failure_reason="handler_exception",
    )

    assert failed.status is JobStatus.FAILED
    assert failed.failure_reason == "handler_exception"
    assert failed.error == {"code": "smtp_error", "message": "relay refused"}


async def test_pending_job_cannot_start(session: AsyncSession) -> None:
    queue = await create_queue(session)
    job = await submit(
        session,
        queue,
        scheduled_at=(datetime.now(UTC) + timedelta(hours=1)).isoformat(),
    )

    with pytest.raises(InvalidJobTransitionError):
        await JobService(session).start(job.id)


async def test_concurrent_cancellation_has_one_winner(session: AsyncSession) -> None:
    queue = await create_queue(session)
    job = await submit(session, queue)

    async def cancel_once():
        async with AsyncSessionLocal() as own_session:
            try:
                return await JobService(own_session).cancel(job.id)
            except ConflictError as exc:
                return exc

    first, second = await asyncio.gather(cancel_once(), cancel_once())

    outcomes = [first, second]
    assert sum(isinstance(outcome, ConflictError) for outcome in outcomes) == 1
    assert sum(not isinstance(outcome, ConflictError) for outcome in outcomes) == 1


async def test_failed_job_can_be_retried_as_a_linked_job(session: AsyncSession) -> None:
    queue = await create_queue(session)
    service = JobService(session)
    original = await submit(session, queue)
    await service.start(original.id)
    await service.fail(original.id, failure_reason="test_failure")

    retried = await service.retry(original.id)

    assert retried.id != original.id
    assert retried.replayed_from_job_id == original.id
    assert retried.status is JobStatus.QUEUED
    assert retried.attempt_count == 0


async def test_queued_job_cannot_be_retried(session: AsyncSession) -> None:
    queue = await create_queue(session)
    job = await submit(session, queue)

    with pytest.raises(ConflictError):
        await JobService(session).retry(job.id)
