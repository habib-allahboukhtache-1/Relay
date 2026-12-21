# Relay Python SDK

Official Python client for the Relay control plane.

```sh
pip install relay-queue
```

```python
from relay_queue import Relay

with Relay(api_key="rk_...", base_url="http://localhost:8000") as relay:
    queue = relay.queues.create("email")
    job = relay.jobs.create(task_type="examples.echo", queue_id=queue.id, payload={"n": 1})
    print(job.id)
```

Asynchronous facade (network I/O runs in a worker thread):

```python
from relay_queue import AsyncRelay

async with AsyncRelay(api_key="rk_...", base_url="http://localhost:8000") as relay:
    job = await relay.jobs.create(
        task_type="examples.echo", queue_id="<queue-id>", payload={"n": 1}
    )
```

Resources: jobs, queues, workers, schedules, workflows, workflow executions, attempts, dead letters, webhooks, and API keys. Pagination results expose `items`, `total`, `limit`, and `offset`; `jobs.list_iter()` iterates all pages.

Errors derive from `RelayError`: `RelayAPIError` carries `status_code`, `code`, `detail`, `request_id`, and validation errors. Authentication, authorization, validation, not-found, conflict, rate-limit, server, network, and timeout errors have dedicated classes.

The SDK retries only safe reads or writes submitted with an idempotency key. It never claims exactly-once execution.

## Development

```sh
cd relay-python
uv sync --group dev
uv run pytest
```

Set `RELAY_BASE_URL` to run the live integration test against a Relay API.
