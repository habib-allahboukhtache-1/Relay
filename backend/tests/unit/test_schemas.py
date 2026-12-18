import uuid
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from relay.schemas.jobs import MAX_PAYLOAD_BYTES, JobCreate
from relay.schemas.queues import QueueCreate, QueueUpdate


def job_payload(**overrides):
    values = {
        "name": "Send receipt",
        "task_type": "email.send",
        "queue_id": uuid.uuid4(),
        "payload": {"to": "person@example.com", "count": 1},
        "metadata": {"source": "checkout"},
        "priority": 25,
    }
    values.update(overrides)
    return values


def test_valid_job_submission() -> None:
    job = JobCreate(**job_payload())

    assert job.payload == {"to": "person@example.com", "count": 1}
    assert job.metadata == {"source": "checkout"}


def test_payload_over_size_limit_is_rejected() -> None:
    with pytest.raises(ValidationError, match="payload must be at most"):
        JobCreate(**job_payload(payload={"blob": "x" * MAX_PAYLOAD_BYTES}))


def test_naive_schedule_is_rejected() -> None:
    with pytest.raises(ValidationError, match="timezone"):
        JobCreate(**job_payload(scheduled_at=datetime(2026, 1, 1)))


def test_timezone_aware_schedule_is_accepted() -> None:
    job = JobCreate(**job_payload(scheduled_at=datetime(2026, 1, 1, tzinfo=UTC)))

    assert job.scheduled_at is not None


@pytest.mark.parametrize("priority", [-1, 101])
def test_priority_must_be_in_range(priority: int) -> None:
    with pytest.raises(ValidationError):
        JobCreate(**job_payload(priority=priority))


def test_unknown_job_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        JobCreate(**job_payload(handler="arbitrary.code"))


def test_queue_name_follows_slug_convention() -> None:
    with pytest.raises(ValidationError):
        QueueCreate(name="Email Queue")

    assert QueueCreate(name="email-critical").name == "email-critical"


def test_queue_update_rejects_explicit_null_name() -> None:
    with pytest.raises(ValidationError, match="cannot be null"):
        QueueUpdate(name=None)

    assert QueueUpdate(description=None).model_fields_set == {"description"}
