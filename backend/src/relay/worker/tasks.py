import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, overload

from pydantic import BaseModel, JsonValue, ValidationError

TaskHandler = Callable[["TaskContext"], Awaitable[Any] | Any]


class TaskFailed(Exception):
    """An expected application-level task failure with structured context."""

    def __init__(
        self,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
        *,
        retryable: bool | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details
        self.retryable = retryable


@dataclass(frozen=True)
class TaskContext:
    job_id: uuid.UUID
    assignment_id: uuid.UUID
    attempt_number: int
    task_type: str
    payload: JsonValue
    metadata: dict[str, JsonValue] | None
    worker_name: str
    logger: Any
    logs: list[dict[str, Any]] = field(default_factory=list)

    def log(self, message: str, *, level: str = "INFO", **fields: Any) -> None:
        normalized = level.upper()
        self.logs.append(
            {
                "level": normalized,
                "message": message,
                "context": fields,
                "event_time": datetime.now(UTC).isoformat(),
            }
        )
        self.logger.log(normalized, message, **fields)

    def parse[T: BaseModel](self, model: type[T]) -> T:
        try:
            return model.model_validate(self.payload)
        except ValidationError as exc:
            raise TaskFailed(
                "invalid_payload",
                "The job payload does not match the task's expected input.",
                {
                    "errors": [
                        {
                            "location": list(error.get("loc", ())),
                            "message": error.get("msg", "Invalid value"),
                            "type": error.get("type", "value_error"),
                        }
                        for error in exc.errors(include_url=False)
                    ]
                },
            ) from exc


class TaskRegistry:
    """Explicit allow-list of executable task types.

    Handlers are only reachable through registration in this process. Job
    payloads can never select or import arbitrary Python code.
    """

    def __init__(self) -> None:
        self._handlers: dict[str, TaskHandler] = {}

    @overload
    def register(
        self, task_type: str, handler: None = None
    ) -> Callable[[TaskHandler], TaskHandler]: ...

    @overload
    def register(self, task_type: str, handler: TaskHandler) -> TaskHandler: ...

    def register(
        self, task_type: str, handler: TaskHandler | None = None
    ) -> Callable[[TaskHandler], TaskHandler] | TaskHandler:
        if not task_type or task_type.strip() != task_type:
            raise ValueError("Task type must be a non-empty value without outer whitespace.")

        def decorator(function: TaskHandler) -> TaskHandler:
            if task_type in self._handlers:
                raise ValueError(f"Task type '{task_type}' is already registered.")
            self._handlers[task_type] = function
            return function

        if handler is not None:
            return decorator(handler)
        return decorator

    def handler_for(self, task_type: str) -> TaskHandler | None:
        return self._handlers.get(task_type)

    @property
    def task_types(self) -> tuple[str, ...]:
        return tuple(sorted(self._handlers))

    def __contains__(self, task_type: object) -> bool:
        return isinstance(task_type, str) and task_type in self._handlers
