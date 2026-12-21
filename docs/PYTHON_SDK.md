# Python SDK

Package: `relay-python/` · import name: `relay_queue` · distribution: `relay-queue`.

## Install locally

```sh
cd relay-python
uv sync --group dev
# or build/install the package
uv build
pip install dist/relay_queue-0.1.0-py3-none-any.whl
```

## Client

```python
from relay_queue import Relay

with Relay(api_key="rk_...", base_url="http://localhost:8000", timeout=10, max_retries=2) as relay:
    queue = relay.queues.create("email")
    job = relay.jobs.create(
        task_type="examples.echo",
        queue_id=queue.id,
        payload={"recipient": "user@example.com"},
        idempotency_key="order-123",
    )
    print(job.id, job.status)
```

## Async facade

```python
from relay_queue import AsyncRelay

async with AsyncRelay(api_key="rk_...", base_url="http://localhost:8000") as relay:
    job = await relay.jobs.create(task_type="examples.echo", queue_id=queue_id)
```

`AsyncRelay` exposes the same resource API. In this version network I/O is executed in a worker thread through `asyncio.to_thread`; it does not block the event loop but is not yet a native async transport.

## Resources

`jobs`, `queues`, `workers`, `schedules`, `workflows`, `workflow_executions`, `attempts`, `dead_letters`, `webhooks`, `api_keys`.

Pagination:

```python
for job in relay.jobs.list_iter(status="QUEUED", limit=100):
    print(job.id)
```

## Errors

```python
from relay_queue import RelayConflictError, RelayError, RelayTimeoutError

try:
    relay.jobs.cancel(job_id)
except RelayConflictError as exc:
    print(exc.code, exc.detail, exc.request_id)
except RelayTimeoutError:
    ...
except RelayError:
    ...
```

Retries are limited to GET/HEAD requests and POSTs carrying an idempotency key. Unsafe writes are never silently retried.

## Tests

```sh
cd backend
$env:PYTHONPATH='../relay-python/src'
uv run pytest ../relay-python/tests
```

Set `RELAY_BASE_URL` for the live integration test.