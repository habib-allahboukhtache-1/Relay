import http.server
import threading
import uuid
from typing import ClassVar

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from relay.core.config import settings
from relay.models.webhook import WebhookDelivery
from relay.services.webhooks import WebhookDispatcher, sign_webhook
from tests.integration.support import requires_database

pytestmark = requires_database


class RecordingHandler(http.server.BaseHTTPRequestHandler):
    records: ClassVar[list[dict]] = []
    failures_remaining = 0

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        type(self).records.append({"headers": self.headers, "body": body})
        if type(self).failures_remaining > 0:
            type(self).failures_remaining -= 1
            self.send_response(500)
        else:
            self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ack")

    def log_message(self, format: str, *args) -> None:
        pass


@pytest.fixture
def receiver():
    RecordingHandler.records = []
    RecordingHandler.failures_remaining = 0
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), RecordingHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/hook"
    finally:
        server.shutdown()
        server.server_close()


async def create_webhook(client: AsyncClient, url: str, **overrides) -> dict:
    payload = {
        "name": f"hook-{uuid.uuid4().hex[:6]}",
        "url": url,
        "events": ["job.created"],
        "timeout_seconds": 5,
        "max_attempts": 3,
    }
    payload.update(overrides)
    response = await client.post("/api/v1/webhooks", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def test_invalid_destination_is_rejected(api_client: AsyncClient) -> None:
    response = await api_client.post(
        "/api/v1/webhooks",
        json={
            "name": "internal",
            "url": "http://127.0.0.1:1234/hook",
            "events": ["job.created"],
        },
    )

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_webhook_destination"


async def test_signed_delivery_and_secret_rotation(
    api_client: AsyncClient, session: AsyncSession, receiver: str, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "webhook_allow_private_networks", True)
    created = await create_webhook(api_client, receiver)
    secret = created["secret"]
    rotated = await api_client.post(f"/api/v1/webhooks/{created['id']}/rotate-secret")
    new_secret = rotated.json()["secret"]
    assert new_secret != secret

    queue = await api_client.post("/api/v1/queues", json={"name": "email"})
    await api_client.post(
        "/api/v1/jobs",
        json={"name": "event", "task_type": "examples.echo", "queue_id": queue.json()["id"]},
    )
    deliveries = await api_client.get(f"/api/v1/webhooks/{created['id']}/deliveries")
    assert deliveries.json()["total"] == 1
    event = deliveries.json()["items"][0]

    await WebhookDispatcher(session).dispatch_due()

    assert len(RecordingHandler.records) == 1
    record = RecordingHandler.records[0]
    signature_header = record["headers"].get("X-Relay-Signature")
    assert signature_header
    parts = dict(item.split("=", 1) for item in signature_header.split(","))
    timestamp = int(parts["t"])
    assert parts["v1"] == sign_webhook(new_secret, timestamp, record["body"].decode())
    assert parts["v1_old"] == sign_webhook(secret, timestamp, record["body"].decode())
    assert record["headers"].get("X-Relay-Event-Id") == event["event_id"]

    refreshed = await api_client.get(f"/api/v1/webhooks/deliveries/{event['id']}")
    assert refreshed.json()["status"] == "DELIVERED"


async def test_delivery_retries_then_succeeds(
    api_client: AsyncClient, session: AsyncSession, receiver: str, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "webhook_allow_private_networks", True)
    created = await create_webhook(api_client, receiver, max_attempts=2)
    RecordingHandler.failures_remaining = 1
    await api_client.post("/api/v1/queues", json={"name": "email"})

    from relay.services.webhooks import WebhookService

    await WebhookService(session).emit("job.created", {"job_id": str(uuid.uuid4())})
    await session.commit()
    deliveries = await api_client.get(f"/api/v1/webhooks/{created['id']}/deliveries")
    delivery_id = deliveries.json()["items"][0]["id"]

    await WebhookDispatcher(session).dispatch_due()
    after_first = await api_client.get(f"/api/v1/webhooks/deliveries/{delivery_id}")
    assert after_first.json()["status"] == "RETRYING"
    assert after_first.json()["attempt_count"] == 1

    row = await session.get(WebhookDelivery, uuid.UUID(delivery_id))
    assert row is not None
    row.next_attempt_at = row.last_attempt_at
    await session.commit()

    await WebhookDispatcher(session).dispatch_due()
    after_second = await api_client.get(f"/api/v1/webhooks/deliveries/{delivery_id}")
    assert after_second.json()["status"] == "DELIVERED"
    assert after_second.json()["attempt_count"] == 2


async def test_delivery_fails_after_max_attempts(
    api_client: AsyncClient, session: AsyncSession, receiver: str, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "webhook_allow_private_networks", True)
    created = await create_webhook(api_client, receiver, max_attempts=1)
    RecordingHandler.failures_remaining = 1
    await api_client.post("/api/v1/queues", json={"name": "email"})
    from relay.services.webhooks import WebhookService

    await WebhookService(session).emit("job.created", {"job_id": str(uuid.uuid4())})
    await session.commit()
    deliveries = await api_client.get(f"/api/v1/webhooks/{created['id']}/deliveries")
    delivery_id = deliveries.json()["items"][0]["id"]

    await WebhookDispatcher(session).dispatch_due()

    result = await api_client.get(f"/api/v1/webhooks/deliveries/{delivery_id}")
    assert result.json()["status"] == "FAILED"
    assert result.json()["response_status"] == 500
