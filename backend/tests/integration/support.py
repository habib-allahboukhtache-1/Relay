import os

import pytest

requires_database = pytest.mark.skipif(
    not os.environ.get("RELAY_TEST_DATABASE_URL"),
    reason="set RELAY_TEST_DATABASE_URL to a disposable PostgreSQL database",
)


def queue_payload(name: str = "email", **overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "name": name,
        "description": "Outbound email delivery",
        "default_priority": 10,
    }
    payload.update(overrides)
    return payload


def job_payload(queue_id: str, **overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "name": "Send receipt",
        "task_type": "email.send",
        "queue_id": queue_id,
        "payload": {"to": "person@example.com"},
        "metadata": {"source": "checkout"},
    }
    payload.update(overrides)
    return payload
