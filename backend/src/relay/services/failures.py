import asyncio
import errno
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any


class FailureCategory(StrEnum):
    RETRYABLE = "RETRYABLE"
    PERMANENT = "PERMANENT"
    TIMEOUT = "TIMEOUT"
    WORKER_LOST = "WORKER_LOST"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class FailureRecord:
    category: FailureCategory
    code: str
    message: str
    error_type: str | None = None
    retryable: bool = False
    details: dict[str, Any] | None = None

    def as_error(self, *, attempt_number: int, worker_id: str, at: datetime) -> dict[str, Any]:
        error: dict[str, Any] = {
            "category": self.category.value,
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
            "attempt_number": attempt_number,
            "worker_id": worker_id,
            "timestamp": at.isoformat(),
        }
        if self.error_type is not None:
            error["type"] = self.error_type
        if self.details is not None:
            error["details"] = self.details
        return error


_RETRYABLE_ERRNOS = {
    errno.ECONNABORTED,
    errno.ECONNREFUSED,
    errno.ECONNRESET,
    errno.EHOSTUNREACH,
    errno.ENETUNREACH,
    errno.ETIMEDOUT,
}


def classify_exception(exc: BaseException) -> FailureRecord:
    if isinstance(exc, asyncio.TimeoutError | TimeoutError):
        return FailureRecord(
            category=FailureCategory.TIMEOUT,
            code="execution_timeout",
            message="The task exceeded its execution timeout.",
            error_type=type(exc).__name__,
            retryable=True,
        )
    if isinstance(exc, ConnectionError):
        return FailureRecord(
            category=FailureCategory.RETRYABLE,
            code="connection_error",
            message=str(exc) or "A network connection failed.",
            error_type=type(exc).__name__,
            retryable=True,
        )
    if isinstance(exc, OSError) and exc.errno in _RETRYABLE_ERRNOS:
        return FailureRecord(
            category=FailureCategory.RETRYABLE,
            code="transient_os_error",
            message=str(exc),
            error_type=type(exc).__name__,
            retryable=True,
        )
    return FailureRecord(
        category=FailureCategory.PERMANENT,
        code="handler_exception",
        message=str(exc) or type(exc).__name__,
        error_type=type(exc).__name__,
        retryable=False,
    )


def task_failure(
    code: str,
    message: str,
    *,
    retryable: bool,
    details: dict[str, Any] | None = None,
) -> FailureRecord:
    return FailureRecord(
        category=FailureCategory.RETRYABLE if retryable else FailureCategory.PERMANENT,
        code=code,
        message=message,
        error_type="TaskFailed",
        retryable=retryable,
        details=details,
    )


def worker_lost_failure(message: str = "The worker's assignment lease expired.") -> FailureRecord:
    return FailureRecord(
        category=FailureCategory.WORKER_LOST,
        code="assignment_expired",
        message=message,
        retryable=True,
    )


def execution_timeout_failure(
    message: str = "The assignment exceeded its execution deadline.",
) -> FailureRecord:
    return FailureRecord(
        category=FailureCategory.TIMEOUT,
        code="execution_timeout",
        message=message,
        retryable=True,
    )


def cancelled_failure(message: str = "Cancellation was requested.") -> FailureRecord:
    return FailureRecord(
        category=FailureCategory.CANCELLED,
        code="cancelled",
        message=message,
        retryable=False,
    )
