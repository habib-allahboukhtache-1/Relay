import json
import os
import uuid
from datetime import UTC, datetime

import httpx
import pytest

from relay_queue import (
    AsyncRelay,
    Job,
    Relay,
    RelayAuthenticationError,
    RelayConflictError,
    RelayNotFoundError,
    RelayRateLimitError,
    RelayServerError,
    RelayTimeoutError,
    RelayValidationError,
)

NOW = datetime.now(UTC).isoformat()


def job_json(**overrides):
    data = {
        "id": str(uuid.uuid4()),
        "name": "job",
        "task_type": "examples.echo",
        "queue_id": str(uuid.uuid4()),
        "status": "QUEUED",
        "priority": 0,
        "payload": {},
        "metadata": None,
        "attempt_count": 0,
        "retry_policy": {"max_attempts": 3},
        "next_retry_at": None,
        "cancel_requested_at": None,
        "failure_reason": None,
        "result": None,
        "error": None,
        "created_at": NOW,
        "updated_at": NOW,
    }
    data.update(overrides)
    return data


def test_client_sends_auth_and_parses_job() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        return httpx.Response(201, json=job_json())

    relay = Relay(
        api_key="rk_test",
        base_url="http://relay.test",
        transport=httpx.MockTransport(handler),
    )

    job = relay.jobs.create(task_type="examples.echo", queue_id=uuid.uuid4())

    assert isinstance(job, Job)
    request = captured["request"]
    assert request.headers["X-API-Key"] == "rk_test"
    assert request.url.path == "/api/v1/jobs"
    assert json.loads(request.content)["task_type"] == "examples.echo"
    relay.close()


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, RelayAuthenticationError),
        (404, RelayNotFoundError),
        (409, RelayConflictError),
        (422, RelayValidationError),
        (429, RelayRateLimitError),
        (500, RelayServerError),
    ],
)
def test_error_mapping(status: int, expected: type[Exception]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status,
            json={
                "code": "test_error",
                "detail": "something happened",
                "request_id": "req-1",
            },
        )

    relay = Relay(base_url="http://relay.test", transport=httpx.MockTransport(handler))

    with pytest.raises(expected) as caught:
        relay.jobs.get(uuid.uuid4())

    assert caught.value.request_id == "req-1"
    assert caught.value.code == "test_error"
    relay.close()


def test_timeout_is_mapped() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("too slow", request=request)

    relay = Relay(
        base_url="http://relay.test",
        transport=httpx.MockTransport(handler),
        max_retries=0,
    )

    with pytest.raises(RelayTimeoutError):
        relay.jobs.get(uuid.uuid4())
    relay.close()


def test_pagination_iterator_covers_all_pages() -> None:
    pages = {
        0: [job_json(name="a"), job_json(name="b")],
        2: [job_json(name="c")],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        offset = int(request.url.params.get("offset", "0"))
        items = pages.get(offset, [])
        return httpx.Response(
            200,
            json={"items": items, "total": 3, "limit": 2, "offset": offset},
        )

    relay = Relay(base_url="http://relay.test", transport=httpx.MockTransport(handler))

    names = [job.name for job in relay.jobs.list_iter(limit=2)]

    assert names == ["a", "b", "c"]
    relay.close()


@pytest.mark.asyncio
async def test_async_facade_uses_the_same_resources() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"items": [job_json()], "total": 1, "limit": 20, "offset": 0}
        )

    async with AsyncRelay(
        base_url="http://relay.test", transport=httpx.MockTransport(handler)
    ) as relay:
        page = await relay.jobs.list()

    assert page.total == 1
    assert len(page.items) == 1


@pytest.mark.skipif(
    not os.environ.get("RELAY_BASE_URL"), reason="set RELAY_BASE_URL for live integration"
)
def test_live_backend_round_trip() -> None:
    with Relay(base_url=os.environ["RELAY_BASE_URL"], max_retries=0) as relay:
        suffix = uuid.uuid4().hex[:8]
        queue = relay.queues.create(f"sdk-{suffix}")
        job = relay.jobs.create(
            task_type="examples.echo",
            queue_id=queue.id,
            payload={"sdk": True},
            name="sdk integration",
        )
        fetched = relay.jobs.get(job.id)
        listed = relay.jobs.list(queue_id=queue.id, limit=10)
        cancelled = relay.jobs.cancel(job.id)

        assert fetched.id == job.id
        assert listed.total >= 1
        assert cancelled.status == "CANCELLED"
