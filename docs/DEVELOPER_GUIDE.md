# Relay developer guide

## 1. Start Relay

```sh
docker compose up -d --build
```

API: http://localhost:8000 · Docs: http://localhost:8000/docs

API authentication is disabled by default in the development Compose environment. Set `RELAY_REQUIRE_API_AUTH=true` to enforce keys.

## 2. Create a queue

```sh
curl -X POST http://localhost:8000/api/v1/queues \
  -H "Content-Type: application/json" \
  -d '{"name":"email","default_priority":10}'
```

## 3. Submit a job

```sh
curl -X POST http://localhost:8000/api/v1/jobs \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: order-123" \
  -d '{"name":"Send receipt","task_type":"examples.echo","queue_id":"<queue-id>","payload":{"to":"person@example.com"}}'
```

## 4. Run a worker

```sh
cd backend
uv run relay-worker --name worker-a --url http://localhost:8000 --queues email --concurrency 2 --examples
```

## 5. Use an SDK

Python:

```sh
pip install relay-queue
```

```python
from relay_queue import Relay
with Relay(api_key="rk_...", base_url="http://localhost:8000") as relay:
    print(relay.jobs.list(limit=5))
```

TypeScript:

```sh
npm install relay-queue
```

```ts
import { Relay } from 'relay-queue'
const relay = new Relay({ apiKey: 'rk_...', baseUrl: 'http://localhost:8000' })
const page = await relay.jobs.list({ limit: 5 })
console.log(page.items)
```

The SDKs are published as `relay-queue` `0.1.0` on PyPI and npm (source in `relay-python/` and `relay-js/`). See `SDK_RELEASES.md` for release status.

## Where to go next

- [PUBLIC_API.md](PUBLIC_API.md)
- [AUTHENTICATION.md](AUTHENTICATION.md)
- [API_PERMISSIONS.md](API_PERMISSIONS.md)
- [WEBHOOKS.md](WEBHOOKS.md)
- [PYTHON_SDK.md](PYTHON_SDK.md)
- [TYPESCRIPT_SDK.md](TYPESCRIPT_SDK.md)
- [ERROR_HANDLING.md](ERROR_HANDLING.md)