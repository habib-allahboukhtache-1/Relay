import logging
import uuid

import pytest
from pydantic import BaseModel

from relay.worker.tasks import TaskContext, TaskFailed, TaskRegistry


class Input(BaseModel):
    value: int


def make_context(payload: object) -> TaskContext:
    return TaskContext(
        job_id=uuid.uuid4(),
        assignment_id=uuid.uuid4(),
        attempt_number=1,
        task_type="test.task",
        payload=payload,  # type: ignore[arg-type]
        metadata=None,
        worker_name="worker-test",
        logger=logging.getLogger("test"),
    )


def test_register_and_resolve_handler() -> None:
    registry = TaskRegistry()

    @registry.register("test.success")
    async def handler(context: TaskContext) -> dict[str, object]:
        return {"ok": True}

    assert registry.handler_for("test.success") is handler
    assert registry.task_types == ("test.success",)
    assert "test.success" in registry


def test_duplicate_registration_is_rejected() -> None:
    registry = TaskRegistry()
    registry.register("test.duplicate")(lambda context: None)

    with pytest.raises(ValueError, match="already registered"):
        registry.register("test.duplicate")(lambda context: None)


def test_unknown_task_is_not_resolved() -> None:
    registry = TaskRegistry()

    assert registry.handler_for("unregistered.task") is None
    assert "unregistered.task" not in registry


def test_context_parses_payload() -> None:
    context = make_context({"value": 3})

    parsed = context.parse(Input)

    assert parsed.value == 3


def test_context_reports_invalid_payload() -> None:
    context = make_context({"value": "not-an-int"})

    with pytest.raises(TaskFailed) as caught:
        context.parse(Input)

    assert caught.value.code == "invalid_payload"
    assert caught.value.details is not None


def test_example_task_module_registers_handlers() -> None:
    from relay.worker.examples import register_tasks

    registry = TaskRegistry()
    register_tasks(registry)

    assert "examples.echo" in registry
    assert "examples.sleep" in registry
