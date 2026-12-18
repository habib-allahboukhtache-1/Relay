import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.dead_letter import DeadLetterEntry
from relay.models.dependency import DependencyCondition, DependencyState
from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.models.queue import Queue
from relay.models.worker import Worker
from relay.schemas.assignments import AssignmentComplete, AssignmentFailure
from relay.schemas.jobs import JobCreate
from relay.schemas.queues import QueueCreate
from relay.schemas.workers import WorkerRegister
from relay.services.assignments import AssignmentService
from relay.services.dependencies import DependencyService
from relay.services.errors import DependencyCycleError
from relay.services.jobs import JobService
from relay.services.queues import QueueService
from relay.services.scheduling import SchedulerService
from relay.services.workers import WorkerService
from tests.integration.support import job_payload, queue_payload, requires_database

pytestmark = requires_database


async def setup(session: AsyncSession) -> tuple[Queue, Worker]:
    queue = await QueueService(session).create(QueueCreate(**queue_payload()))
    worker, _ = await WorkerService(session).register(
        WorkerRegister(
            name=f"worker-{uuid.uuid4().hex[:8]}",
            hostname="host",
            version="0.1.0",
            supported_queues=["email"],
            max_concurrency=10,
        )
    )
    return queue, worker


async def make_job(session: AsyncSession, queue: Queue, name: str) -> Job:
    return await JobService(session).submit(JobCreate(**job_payload(str(queue.id), name=name)))


async def finish_next(session: AsyncSession, worker: Worker, *, success: bool):
    claimed = await AssignmentService(session).claim(worker.id)
    assert claimed is not None
    if success:
        return await AssignmentService(session).complete(
            worker.id,
            claimed.assignment.id,
            AssignmentComplete(
                fencing_token=claimed.assignment.fencing_token,
                result={"ok": True},
            ),
        )
    return await AssignmentService(session).fail(
        worker.id,
        claimed.assignment.id,
        AssignmentFailure(
            fencing_token=claimed.assignment.fencing_token,
            code="permanent",
            message="failed",
            retryable=False,
        ),
    )


async def test_all_success_activates_dependent(session: AsyncSession) -> None:
    queue, worker = await setup(session)
    first = await make_job(session, queue, "first")
    second = await make_job(session, queue, "second")

    held = await DependencyService(session).add(
        second.id, [first.id], DependencyCondition.ALL_SUCCESS
    )
    assert held.dependency_state is DependencyState.WAITING
    assert held.status is JobStatus.PENDING

    await finish_next(session, worker, success=True)

    await session.refresh(second)
    assert second.dependency_state is DependencyState.SATISFIED
    assert second.status is JobStatus.QUEUED


async def test_failed_dependency_fails_dependent_and_dead_letters(
    session: AsyncSession,
) -> None:
    queue, worker = await setup(session)
    first = await make_job(session, queue, "first")
    second = await make_job(session, queue, "second")
    await DependencyService(session).add(second.id, [first.id], DependencyCondition.ALL_SUCCESS)

    await finish_next(session, worker, success=False)

    await session.refresh(second)
    entry = await session.scalar(select(DeadLetterEntry).where(DeadLetterEntry.job_id == second.id))
    assert second.status is JobStatus.FAILED
    assert second.dependency_state is DependencyState.FAILED
    assert second.failure_reason == "dependency_failed"
    assert entry is not None


async def test_all_completed_activates_after_failure(session: AsyncSession) -> None:
    queue, worker = await setup(session)
    first = await make_job(session, queue, "first")
    second = await make_job(session, queue, "second")
    await DependencyService(session).add(second.id, [first.id], DependencyCondition.ALL_COMPLETED)

    await finish_next(session, worker, success=False)

    await session.refresh(second)
    assert second.status is JobStatus.QUEUED
    assert second.dependency_state is DependencyState.SATISFIED


async def test_any_success_activates_on_first_success(session: AsyncSession) -> None:
    queue, worker = await setup(session)
    first = await make_job(session, queue, "first")
    second = await make_job(session, queue, "second")
    third = await make_job(session, queue, "third")
    await DependencyService(session).add(
        third.id, [first.id, second.id], DependencyCondition.ANY_SUCCESS
    )

    await finish_next(session, worker, success=True)

    await session.refresh(third)
    assert third.status is JobStatus.QUEUED


async def test_any_success_fails_when_all_dependencies_fail(
    session: AsyncSession,
) -> None:
    queue, worker = await setup(session)
    first = await make_job(session, queue, "first")
    second = await make_job(session, queue, "second")
    third = await make_job(session, queue, "third")
    await DependencyService(session).add(
        third.id, [first.id, second.id], DependencyCondition.ANY_SUCCESS
    )

    await finish_next(session, worker, success=False)
    await finish_next(session, worker, success=False)

    await session.refresh(third)
    assert third.status is JobStatus.FAILED


async def test_cycle_is_rejected(session: AsyncSession) -> None:
    queue, _ = await setup(session)
    first = await make_job(session, queue, "first")
    second = await make_job(session, queue, "second")
    service = DependencyService(session)
    await service.add(second.id, [first.id], DependencyCondition.ALL_SUCCESS)

    with pytest.raises(DependencyCycleError):
        await service.add(first.id, [second.id], DependencyCondition.ALL_SUCCESS)


async def test_scheduler_skips_waiting_dependency(session: AsyncSession) -> None:
    queue, _ = await setup(session)
    first = await make_job(session, queue, "first")
    second = await make_job(session, queue, "second")
    await DependencyService(session).add(second.id, [first.id], DependencyCondition.ALL_SUCCESS)
    second.scheduled_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()

    await SchedulerService(session).activate_due_jobs()

    await session.refresh(second)
    assert second.status is JobStatus.PENDING
    assert second.dependency_state is DependencyState.WAITING


async def test_dependency_graph(session: AsyncSession) -> None:
    queue, _ = await setup(session)
    first = await make_job(session, queue, "first")
    second = await make_job(session, queue, "second")
    third = await make_job(session, queue, "third")
    service = DependencyService(session)
    await service.add(second.id, [first.id], DependencyCondition.ALL_SUCCESS)
    await service.add(third.id, [second.id], DependencyCondition.ALL_SUCCESS)

    graph = await service.graph(third.id, depth=3)

    assert len(graph.nodes) == 3
    assert len(graph.edges) == 2
