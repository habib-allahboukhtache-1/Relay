from datetime import UTC, datetime

from relay.services.failures import FailureCategory, classify_exception, task_failure


def test_task_failure_can_request_retry() -> None:
    failure = task_failure("temporary", "try later", retryable=True)

    assert failure.category is FailureCategory.RETRYABLE
    assert failure.retryable is True


def test_task_failure_defaults_to_permanent() -> None:
    failure = task_failure("bad_input", "cannot process", retryable=False)

    assert failure.category is FailureCategory.PERMANENT
    assert failure.retryable is False


def test_connection_failure_is_retryable() -> None:
    failure = classify_exception(ConnectionResetError("reset"))

    assert failure.category is FailureCategory.RETRYABLE
    assert failure.retryable is True


def test_timeout_is_classified_separately() -> None:
    failure = classify_exception(TimeoutError())

    assert failure.category is FailureCategory.TIMEOUT
    assert failure.retryable is True


def test_unexpected_application_error_is_not_blindly_retried() -> None:
    failure = classify_exception(ValueError("bad value"))

    assert failure.category is FailureCategory.PERMANENT
    assert failure.retryable is False


def test_error_record_is_structured() -> None:
    failure = task_failure("bad_input", "cannot process", retryable=False)

    error = failure.as_error(
        attempt_number=2,
        worker_id="worker-a",
        at=datetime(2026, 1, 1, tzinfo=UTC),
    )

    assert error["category"] == "PERMANENT"
    assert error["attempt_number"] == 2
    assert error["worker_id"] == "worker-a"
    assert error["timestamp"].startswith("2026-01-01")
