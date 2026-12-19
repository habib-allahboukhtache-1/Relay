"""Example tasks for local development and integration tests.

These handlers are not production engine behavior. The worker CLI loads them
only when ``--examples`` is passed.
"""

import asyncio

from pydantic import BaseModel, Field

from relay.worker.tasks import TaskContext, TaskFailed, TaskRegistry


class StructuredInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    count: int = Field(default=1, ge=1, le=10)


async def echo(context: TaskContext) -> object:
    return {"echo": context.payload}


async def structured(context: TaskContext) -> dict[str, object]:
    data = context.parse(StructuredInput)
    return {
        "greeting": f"Hello, {data.name}",
        "count": data.count,
        "items": [f"{data.name}-{index}" for index in range(data.count)],
    }


async def always_fails(context: TaskContext) -> None:
    raise TaskFailed(
        "example_failure",
        "This example task always fails.",
        {"task_type": context.task_type},
    )


async def flaky_once(context: TaskContext) -> dict[str, object]:
    if context.attempt_number < 2:
        raise TaskFailed(
            "transient_attempt",
            "This example fails on its first attempt and succeeds afterwards.",
            retryable=True,
        )
    return {"attempt": context.attempt_number, "recovered": True}


async def recoverable(context: TaskContext) -> dict[str, object]:
    if context.attempt_number < 2:
        await asyncio.sleep(10)
    return {"attempt": context.attempt_number, "recovered": True}


async def sleepy(context: TaskContext) -> dict[str, float]:
    seconds = 1.0
    if isinstance(context.payload, dict):
        raw = context.payload.get("seconds", 1)
        if isinstance(raw, int | float):
            seconds = float(raw)
    seconds = max(0.0, min(seconds, 30.0))
    await asyncio.sleep(seconds)
    return {"slept_seconds": seconds}


def register_tasks(registry: TaskRegistry) -> None:
    registry.register("examples.echo")(echo)
    registry.register("examples.structured")(structured)
    registry.register("examples.always_fails")(always_fails)
    registry.register("examples.flaky_once")(flaky_once)
    registry.register("examples.recoverable")(recoverable)
    registry.register("examples.sleep")(sleepy)


def build_example_registry() -> TaskRegistry:
    registry = TaskRegistry()
    register_tasks(registry)
    return registry
