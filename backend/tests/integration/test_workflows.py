import uuid

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.assignment import JobAssignment
from relay.models.job import Job
from relay.models.queue import Queue
from relay.models.worker import Worker
from relay.models.workflow import (
    FailureStrategy,
    StepExecutionStatus,
    Workflow,
    WorkflowExecution,
    WorkflowExecutionStatus,
    WorkflowStepExecution,
)
from relay.schemas.assignments import AssignmentComplete, AssignmentFailure
from relay.schemas.queues import QueueCreate
from relay.schemas.workers import WorkerRegister
from relay.schemas.workflows import (
    WorkflowCreate,
    WorkflowDefinition,
    WorkflowExecutionCreate,
    WorkflowStepDefinition,
)
from relay.services.assignments import AssignmentService
from relay.services.errors import NotFoundError
from relay.services.queues import QueueService
from relay.services.workers import WorkerService
from relay.services.workflows import WorkflowOrchestrator, WorkflowService
from tests.integration.support import queue_payload, requires_database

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


def step(queue: Queue, step_id: str, **overrides) -> dict:
    values = {
        "id": step_id,
        "name": step_id,
        "task_type": "examples.echo",
        "queue_id": queue.id,
        "payload": {},
    }
    values.update(overrides)
    return values


def definition(
    queue: Queue,
    steps: list[dict],
    strategy: FailureStrategy = FailureStrategy.FAIL_FAST,
) -> WorkflowDefinition:
    return WorkflowDefinition(
        name=f"workflow-{uuid.uuid4().hex[:8]}",
        failure_strategy=strategy,
        steps=[WorkflowStepDefinition(**item) for item in steps],
    )


async def start(
    session: AsyncSession,
    queue: Queue,
    steps: list[dict],
    strategy: FailureStrategy = FailureStrategy.FAIL_FAST,
) -> tuple[Workflow, WorkflowExecution]:
    service = WorkflowService(session)
    workflow = await service.create(WorkflowCreate(definition=definition(queue, steps, strategy)))
    await service.activate(workflow.id)
    execution = await service.start_execution(workflow.id, WorkflowExecutionCreate())
    return workflow, execution


async def step_row(
    session: AsyncSession, execution: WorkflowExecution, step_id: str
) -> WorkflowStepExecution:
    row = await session.scalar(
        select(WorkflowStepExecution).where(
            WorkflowStepExecution.workflow_execution_id == execution.id,
            WorkflowStepExecution.step_id == step_id,
        )
    )
    assert row is not None
    return row


async def active_assignment(
    session: AsyncSession, worker: Worker, job_id: uuid.UUID
) -> JobAssignment:
    assignment = await session.scalar(
        select(JobAssignment).where(
            JobAssignment.job_id == job_id,
            JobAssignment.status == "ACTIVE",
        )
    )
    while assignment is None:
        claimed = await AssignmentService(session).claim(worker.id)
        assert claimed is not None
        if claimed.job.id == job_id:
            assignment = claimed.assignment
    return assignment


async def complete_job(session: AsyncSession, worker: Worker, job_id: uuid.UUID, result=None):
    assignment = await active_assignment(session, worker, job_id)
    return await AssignmentService(session).complete(
        worker.id,
        assignment.id,
        AssignmentComplete(
            fencing_token=assignment.fencing_token,
            result=result if result is not None else {"ok": True},
        ),
    )


async def fail_job(session: AsyncSession, worker: Worker, job_id: uuid.UUID):
    assignment = await active_assignment(session, worker, job_id)
    return await AssignmentService(session).fail(
        worker.id,
        assignment.id,
        AssignmentFailure(
            fencing_token=assignment.fencing_token,
            code="step_failed",
            message="step failed",
            retryable=False,
        ),
    )


async def test_sequential_workflow_and_data_passing(session: AsyncSession) -> None:
    queue, worker = await setup(session)
    _, execution = await start(
        session,
        queue,
        [
            step(queue, "a"),
            step(
                queue,
                "b",
                depends_on=["a"],
                input_from={"order_id": {"step": "a", "path": ["order", "id"]}},
            ),
            step(queue, "c", depends_on=["b"]),
        ],
    )

    a = await step_row(session, execution, "a")
    await complete_job(session, worker, a.job_id, {"order": {"id": 42}})
    b = await step_row(session, execution, "b")
    assert b.status is StepExecutionStatus.SCHEDULED
    b_job = await session.get(Job, b.job_id)
    assert b_job is not None
    assert b_job.payload["order_id"] == 42

    await complete_job(session, worker, b.job_id, {"stage": "b"})
    c = await step_row(session, execution, "c")
    await complete_job(session, worker, c.job_id, {"stage": "c"})

    await session.refresh(execution)
    _, steps, _ = await WorkflowService(session).list_steps(execution.id)
    assert execution.status is WorkflowExecutionStatus.COMPLETED
    assert all(row.status is StepExecutionStatus.COMPLETED for row in steps)


async def test_parallel_branches_join(session: AsyncSession) -> None:
    queue, worker = await setup(session)
    _, execution = await start(
        session,
        queue,
        [
            step(queue, "a"),
            step(queue, "b"),
            step(queue, "c", depends_on=["a", "b"]),
        ],
    )

    a = await step_row(session, execution, "a")
    b = await step_row(session, execution, "b")
    await complete_job(session, worker, a.job_id)
    c = await step_row(session, execution, "c")
    assert c.status is StepExecutionStatus.PENDING

    await complete_job(session, worker, b.job_id)
    c = await step_row(session, execution, "c")
    assert c.status is StepExecutionStatus.SCHEDULED


async def test_conditional_fallback(session: AsyncSession) -> None:
    queue, worker = await setup(session)
    _, execution = await start(
        session,
        queue,
        [
            step(queue, "a", optional=True),
            step(
                queue,
                "fallback",
                depends_on=["a"],
                condition={
                    "kind": "step_status",
                    "step": "a",
                    "statuses": ["FAILED"],
                },
            ),
            step(queue, "normal", depends_on=["a"]),
        ],
        FailureStrategy.CONTINUE,
    )

    a = await step_row(session, execution, "a")
    await fail_job(session, worker, a.job_id)

    fallback = await step_row(session, execution, "fallback")
    normal = await step_row(session, execution, "normal")
    assert fallback.status is StepExecutionStatus.SCHEDULED
    assert normal.status is StepExecutionStatus.SKIPPED
    assert fallback.condition_result is True


async def test_fail_fast_skips_downstream(session: AsyncSession) -> None:
    queue, worker = await setup(session)
    _, execution = await start(
        session,
        queue,
        [step(queue, "a"), step(queue, "b", depends_on=["a"])],
    )

    a = await step_row(session, execution, "a")
    await fail_job(session, worker, a.job_id)

    b = await step_row(session, execution, "b")
    await session.refresh(execution)
    assert b.status is StepExecutionStatus.SKIPPED
    assert execution.status is WorkflowExecutionStatus.FAILED


async def test_pause_blocks_new_steps_until_resume(session: AsyncSession) -> None:
    queue, worker = await setup(session)
    workflow, execution = await start(
        session,
        queue,
        [step(queue, "a"), step(queue, "b", depends_on=["a"])],
    )
    service = WorkflowService(session)
    await service.pause(workflow.id, execution.id)

    a = await step_row(session, execution, "a")
    await complete_job(session, worker, a.job_id)
    b = await step_row(session, execution, "b")
    assert b.status is StepExecutionStatus.PENDING

    await service.resume(workflow.id, execution.id)
    b = await step_row(session, execution, "b")
    assert b.status is StepExecutionStatus.SCHEDULED


async def test_cancel_stops_orchestration(session: AsyncSession) -> None:
    queue, _ = await setup(session)
    workflow, execution = await start(
        session,
        queue,
        [step(queue, "a"), step(queue, "b", depends_on=["a"])],
    )

    cancelled = await WorkflowService(session).cancel(workflow.id, execution.id)

    b = await step_row(session, execution, "b")
    assert cancelled.status is WorkflowExecutionStatus.CANCELLED
    assert b.status is StepExecutionStatus.CANCELLED


async def test_reconcile_recovers_missed_event(session: AsyncSession) -> None:
    queue, worker = await setup(session)
    workflow, execution = await start(
        session,
        queue,
        [step(queue, "a"), step(queue, "b", depends_on=["a"])],
    )
    service = WorkflowService(session)
    await service.pause(workflow.id, execution.id)
    a = await step_row(session, execution, "a")
    await complete_job(session, worker, a.job_id)

    execution.status = WorkflowExecutionStatus.RUNNING
    await session.commit()
    await WorkflowOrchestrator(session).reconcile()

    b = await step_row(session, execution, "b")
    assert b.status is StepExecutionStatus.SCHEDULED


async def test_definition_validation_rejects_invalid_graphs(session: AsyncSession) -> None:
    queue, _ = await setup(session)
    with pytest.raises(ValidationError, match="unique"):
        definition(queue, [step(queue, "a"), step(queue, "a")])
    with pytest.raises(ValidationError, match="unknown"):
        definition(queue, [step(queue, "a", depends_on=["missing"])])
    with pytest.raises(ValidationError, match="cycle"):
        definition(
            queue,
            [
                step(queue, "a", depends_on=["b"]),
                step(queue, "b", depends_on=["a"]),
            ],
        )
    with pytest.raises(ValidationError, match="does not depend on"):
        definition(
            queue,
            [
                step(queue, "a"),
                step(
                    queue,
                    "b",
                    condition={"kind": "step_status", "step": "a", "statuses": ["COMPLETED"]},
                ),
            ],
        )


async def test_create_workflow_rejects_unknown_queue(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await WorkflowService(session).create(
            WorkflowCreate(
                definition=WorkflowDefinition(
                    name="bad-queue",
                    steps=[
                        WorkflowStepDefinition(
                            id="a",
                            name="a",
                            task_type="examples.echo",
                            queue_id=uuid.uuid4(),
                        )
                    ],
                )
            )
        )
