import uuid
from datetime import UTC, datetime
from typing import Any, cast

import pytest

from relay.models.job_status import JobStatus
from relay.schemas.assignments import AssignmentComplete, AssignmentFailure, ClaimedJob
from relay.schemas.jobs import JobRead
from relay.worker.client import WorkerAPIClient
from relay.worker.runtime import WorkerRuntime, WorkerRuntimeConfig
from relay.worker.tasks import TaskContext, TaskFailed, TaskRegistry


class FakeClient:
    def __init__(self) -> None:
        self.completed: list[tuple[uuid.UUID, AssignmentComplete]] = []
        self.failures: list[tuple[uuid.UUID, AssignmentFailure]] = []

    async def complete(self, assignment_id: uuid.UUID, data: AssignmentComplete) -> None:
        self.completed.append((assignment_id, data))

    async def fail(self, assignment_id: uuid.UUID, data: AssignmentFailure) -> None:
        self.failures.append((assignment_id, data))


def make_claimed_job(*, task_type: str = "test.task", payload: Any = None) -> ClaimedJob:
    now = datetime.now(UTC)
    job = JobRead.model_validate(
        {
            "id": uuid.uuid4(),
            "name": "Test job",
            "task_type": task_type,
            "queue_id": uuid.uuid4(),
            "external_reference_id": None,
            "payload": {} if payload is None else payload,
            "metadata": None,
            "priority": 0,
            "status": JobStatus.RUNNING,
            "scheduled_at": None,
            "timeout_seconds": None,
            "retry_policy": {
                "max_attempts": 3,
                "strategy": "EXPONENTIAL",
                "initial_delay_seconds": 5.0,
                "max_delay_seconds": 300.0,
                "backoff_multiplier": 2.0,
                "jitter": 0.2,
            },
            "attempt_count": 1,
            "next_retry_at": None,
            "cancel_requested_at": None,
            "idempotency_key": None,
            "replayed_from_job_id": None,
            "dependency_condition": "ALL_SUCCESS",
            "dependency_state": "NONE",
            "created_at": now,
            "updated_at": now,
            "started_at": now,
            "completed_at": None,
            "cancelled_at": None,
            "duration_ms": None,
            "result": None,
            "error": None,
            "failure_reason": None,
        }
    )
    return ClaimedJob(
        assignment_id=uuid.uuid4(),
        fencing_token=uuid.uuid4(),
        claimed_at=now,
        lease_expires_at=now,
        job=job,
    )


async def run_job(registry: TaskRegistry, claimed: ClaimedJob) -> tuple[FakeClient, WorkerRuntime]:
    fake = FakeClient()
    runtime = WorkerRuntime(
        WorkerRuntimeConfig(
            name="worker-test",
            base_url="http://relay.invalid",
            queues=("email",),
            concurrency=1,
        ),
        registry,
        client=cast(WorkerAPIClient, fake),
    )
    await runtime._execute(claimed)
    return fake, runtime


@pytest.mark.asyncio
async def test_successful_execution_is_reported() -> None:
    registry = TaskRegistry()

    @registry.register("test.success")
    async def handler(context: TaskContext) -> dict[str, object]:
        return {"received": context.payload}

    fake, _ = await run_job(registry, make_claimed_job(task_type="test.success", payload={"a": 1}))

    assert len(fake.completed) == 1
    _assignment_id, report = fake.completed[0]
    assert report.result == {"received": {"a": 1}}
    assert report.execution_metadata is not None
    assert "duration_ms" in report.execution_metadata
    assert not fake.failures


@pytest.mark.asyncio
async def test_missing_handler_is_reported_as_failure() -> None:
    fake, _ = await run_job(TaskRegistry(), make_claimed_job(task_type="test.missing"))

    assert not fake.completed
    _, failure = fake.failures[0]
    assert failure.code == "handler_not_found"
    assert failure.retryable is False


@pytest.mark.asyncio
async def test_expected_task_failure_is_reported() -> None:
    registry = TaskRegistry()

    @registry.register("test.fails")
    async def handler(context: TaskContext) -> None:
        raise TaskFailed("expected_failure", "the task declined", {"reason": "input"})

    fake, _ = await run_job(registry, make_claimed_job(task_type="test.fails"))

    _, failure = fake.failures[0]
    assert failure.code == "expected_failure"
    assert failure.details == {"reason": "input"}
    assert failure.retryable is False


@pytest.mark.asyncio
async def test_unexpected_exception_is_reported() -> None:
    registry = TaskRegistry()

    @registry.register("test.crashes")
    async def handler(context: TaskContext) -> None:
        raise RuntimeError("boom")

    fake, _ = await run_job(registry, make_claimed_job(task_type="test.crashes"))

    _, failure = fake.failures[0]
    assert failure.code == "handler_exception"
    assert failure.error_type == "RuntimeError"
    assert failure.retryable is False


@pytest.mark.asyncio
async def test_non_json_result_is_reported() -> None:
    registry = TaskRegistry()

    @registry.register("test.invalid_result")
    def handler(context: TaskContext) -> object:
        return object()

    fake, _ = await run_job(registry, make_claimed_job(task_type="test.invalid_result"))

    _, failure = fake.failures[0]
    assert failure.code == "invalid_result"


@pytest.mark.asyncio
async def test_invalid_payload_is_reported() -> None:
    from pydantic import BaseModel

    class Input(BaseModel):
        count: int

    registry = TaskRegistry()

    @registry.register("test.validated")
    async def handler(context: TaskContext) -> dict[str, int]:
        parsed = context.parse(Input)
        return {"count": parsed.count}

    fake, _ = await run_job(
        registry, make_claimed_job(task_type="test.validated", payload={"count": "nope"})
    )

    _, failure = fake.failures[0]
    assert failure.code == "invalid_payload"
