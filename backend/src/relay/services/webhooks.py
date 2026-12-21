import hashlib
import hmac
import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import structlog
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.core.config import settings
from relay.core.security import generate_webhook_secret
from relay.models.webhook import (
    WebhookDelivery,
    WebhookDeliveryStatus,
    WebhookEndpoint,
)
from relay.observability.metrics import record_webhook_delivery
from relay.schemas.webhooks import WebhookCreate, WebhookUpdate
from relay.services.clock import database_now
from relay.services.errors import (
    InvalidWebhookDestinationError,
    WebhookDeliveryNotFoundError,
    WebhookNotFoundError,
)
from relay.services.webhook_security import validate_webhook_url

logger = structlog.get_logger()

SIGNATURE_GRACE = timedelta(hours=24)
MAX_RESPONSE_CHARS = 2000


def sign_webhook(secret: str, timestamp: int, body: str) -> str:
    message = f"{timestamp}.{body}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


class WebhookService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self, data: WebhookCreate, *, owner_id: uuid.UUID | None = None
    ) -> tuple[WebhookEndpoint, str]:
        await validate_webhook_url(data.url, allow_private=settings.webhook_allow_private_networks)
        secret = generate_webhook_secret()
        endpoint = WebhookEndpoint(
            owner_id=owner_id,
            name=data.name,
            description=data.description,
            url=data.url,
            secret=secret,
            events=data.events,
            enabled=data.enabled,
            timeout_seconds=data.timeout_seconds,
            max_attempts=data.max_attempts,
        )
        self.session.add(endpoint)
        await self.session.commit()
        await self.session.refresh(endpoint)
        return endpoint, secret

    async def list_endpoints(
        self, *, limit: int = 20, offset: int = 0, owner_id: uuid.UUID | None = None
    ) -> tuple[list[WebhookEndpoint], int]:
        conditions: list[ColumnElement[bool]] = [WebhookEndpoint.deleted_at.is_(None)]
        if owner_id is not None:
            conditions.append(WebhookEndpoint.owner_id == owner_id)
        total = await self.session.scalar(
            select(func.count()).select_from(WebhookEndpoint).where(*conditions)
        )
        items = list(
            (
                await self.session.scalars(
                    select(WebhookEndpoint)
                    .where(*conditions)
                    .order_by(WebhookEndpoint.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return items, total or 0

    async def get(self, endpoint_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> WebhookEndpoint:
        endpoint = await self.session.get(WebhookEndpoint, endpoint_id)
        if (
            endpoint is None
            or endpoint.deleted_at is not None
            or (owner_id is not None and endpoint.owner_id != owner_id)
        ):
            raise WebhookNotFoundError(f"Webhook {endpoint_id} was not found.")
        return endpoint

    async def update(
        self, endpoint_id: uuid.UUID, data: WebhookUpdate, *, owner_id: uuid.UUID | None = None
    ) -> WebhookEndpoint:
        endpoint = await self.session.get(WebhookEndpoint, endpoint_id, with_for_update=True)
        if (
            endpoint is None
            or endpoint.deleted_at is not None
            or (owner_id is not None and endpoint.owner_id != owner_id)
        ):
            raise WebhookNotFoundError(f"Webhook {endpoint_id} was not found.")
        changes = data.model_dump(exclude_unset=True)
        if changes.get("url") is not None:
            await validate_webhook_url(
                changes["url"], allow_private=settings.webhook_allow_private_networks
            )
        for field, value in changes.items():
            setattr(endpoint, field, value)
        await self.session.commit()
        await self.session.refresh(endpoint)
        return endpoint

    async def delete(
        self, endpoint_id: uuid.UUID, *, owner_id: uuid.UUID | None = None
    ) -> WebhookEndpoint:
        endpoint = await self.session.get(WebhookEndpoint, endpoint_id, with_for_update=True)
        if (
            endpoint is None
            or endpoint.deleted_at is not None
            or (owner_id is not None and endpoint.owner_id != owner_id)
        ):
            raise WebhookNotFoundError(f"Webhook {endpoint_id} was not found.")
        endpoint.deleted_at = await database_now(self.session)
        endpoint.enabled = False
        await self.session.commit()
        await self.session.refresh(endpoint)
        return endpoint

    async def rotate_secret(
        self, endpoint_id: uuid.UUID, *, owner_id: uuid.UUID | None = None
    ) -> tuple[WebhookEndpoint, str]:
        endpoint = await self.session.get(WebhookEndpoint, endpoint_id, with_for_update=True)
        if (
            endpoint is None
            or endpoint.deleted_at is not None
            or (owner_id is not None and endpoint.owner_id != owner_id)
        ):
            raise WebhookNotFoundError(f"Webhook {endpoint_id} was not found.")
        now = await database_now(self.session)
        endpoint.previous_secret = endpoint.secret
        endpoint.previous_secret_expires_at = now + SIGNATURE_GRACE
        endpoint.secret = generate_webhook_secret()
        await self.session.commit()
        await self.session.refresh(endpoint)
        return endpoint, endpoint.secret

    async def list_deliveries(
        self,
        endpoint_id: uuid.UUID,
        *,
        status: WebhookDeliveryStatus | None = None,
        limit: int = 20,
        offset: int = 0,
        owner_id: uuid.UUID | None = None,
    ) -> tuple[list[WebhookDelivery], int]:
        await self.get(endpoint_id, owner_id=owner_id)
        conditions = [WebhookDelivery.endpoint_id == endpoint_id]
        if status is not None:
            conditions.append(WebhookDelivery.status == status)
        total = await self.session.scalar(
            select(func.count()).select_from(WebhookDelivery).where(*conditions)
        )
        items = list(
            (
                await self.session.scalars(
                    select(WebhookDelivery)
                    .where(*conditions)
                    .order_by(WebhookDelivery.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return items, total or 0

    async def get_delivery(
        self, delivery_id: uuid.UUID, *, owner_id: uuid.UUID | None = None
    ) -> WebhookDelivery:
        delivery = await self.session.get(WebhookDelivery, delivery_id)
        if delivery is None:
            raise WebhookDeliveryNotFoundError(f"Webhook delivery {delivery_id} was not found.")
        if owner_id is not None:
            endpoint = await self.session.get(WebhookEndpoint, delivery.endpoint_id)
            if endpoint is None or endpoint.owner_id != owner_id:
                raise WebhookDeliveryNotFoundError(
                    f"Webhook delivery {delivery_id} was not found."
                )
        return delivery

    async def emit(self, event_type: str, data: dict[str, Any], *, owner_id: uuid.UUID | None = None) -> None:
        """Persist webhook deliveries in the caller's transaction.

        Deliveries are owner-scoped: an endpoint only receives events raised
        by resources it owns. Unowned endpoints form the platform namespace
        and receive platform-level events.
        """

        owner_condition = (
            WebhookEndpoint.owner_id.is_(None)
            if owner_id is None
            else WebhookEndpoint.owner_id == owner_id
        )
        endpoints = list(
            (
                await self.session.scalars(
                    select(WebhookEndpoint).where(
                        WebhookEndpoint.enabled.is_(True),
                        WebhookEndpoint.deleted_at.is_(None),
                        WebhookEndpoint.events.contains([event_type]),
                        owner_condition,
                    )
                )
            ).all()
        )
        if not endpoints:
            return
        event_id = uuid.uuid4()
        created_at = datetime.now(UTC)
        payload = {
            "id": str(event_id),
            "type": event_type,
            "created_at": created_at.isoformat(),
            "data": data,
        }
        for endpoint in endpoints:
            self.session.add(
                WebhookDelivery(
                    endpoint_id=endpoint.id,
                    event_id=event_id,
                    event_type=event_type,
                    payload=payload,
                    status=WebhookDeliveryStatus.PENDING,
                    next_attempt_at=created_at,
                )
            )


class WebhookDispatcher:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def dispatch_due(self, *, limit: int = 10) -> int:
        now = await database_now(self.session)
        due_ids = list(
            (
                await self.session.scalars(
                    select(WebhookDelivery.id)
                    .where(
                        WebhookDelivery.status.in_(
                            [
                                WebhookDeliveryStatus.PENDING,
                                WebhookDeliveryStatus.RETRYING,
                            ]
                        ),
                        (WebhookDelivery.next_attempt_at.is_(None))
                        | (WebhookDelivery.next_attempt_at <= now),
                    )
                    .order_by(WebhookDelivery.next_attempt_at.asc().nulls_first())
                    .limit(limit)
                )
            ).all()
        )
        await self.session.commit()
        delivered = 0
        for delivery_id in due_ids:
            if await self._deliver(delivery_id):
                delivered += 1
        return delivered

    async def _deliver(self, delivery_id: uuid.UUID) -> bool:
        now = await database_now(self.session)
        delivery = await self.session.scalar(
            select(WebhookDelivery)
            .where(
                WebhookDelivery.id == delivery_id,
                WebhookDelivery.status.in_(
                    [WebhookDeliveryStatus.PENDING, WebhookDeliveryStatus.RETRYING]
                ),
            )
            .with_for_update(skip_locked=True)
        )
        if delivery is None:
            await self.session.commit()
            return False
        endpoint = await self.session.get(WebhookEndpoint, delivery.endpoint_id)
        delivery.status = WebhookDeliveryStatus.DELIVERING
        delivery.attempt_count += 1
        delivery.last_attempt_at = now
        await self.session.commit()

        if endpoint is None or endpoint.deleted_at is not None or not endpoint.enabled:
            await self._finish(
                delivery_id,
                success=False,
                retryable=False,
                response_status=None,
                response_body=None,
                error="Webhook endpoint is missing or disabled.",
            )
            return False

        body = json.dumps(delivery.payload, sort_keys=True, separators=(",", ":"))
        timestamp = int(time.time())
        signature = sign_webhook(endpoint.secret, timestamp, body)
        signature_header = f"t={timestamp},v1={signature}"
        if (
            endpoint.previous_secret
            and endpoint.previous_secret_expires_at is not None
            and endpoint.previous_secret_expires_at > datetime.now(UTC)
        ):
            old = sign_webhook(endpoint.previous_secret, timestamp, body)
            signature_header += f",v1_old={old}"

        response_status: int | None = None
        response_body: str | None = None
        error: str | None = None
        retryable = False
        success = False
        http_started = time.perf_counter()
        try:
            await validate_webhook_url(
                endpoint.url, allow_private=settings.webhook_allow_private_networks
            )
            async with httpx.AsyncClient(
                timeout=endpoint.timeout_seconds,
                follow_redirects=False,
            ) as client:
                response = await client.post(
                    endpoint.url,
                    content=body,
                    headers={
                        "Content-Type": "application/json",
                        "X-Relay-Event": delivery.event_type,
                        "X-Relay-Event-Id": str(delivery.event_id),
                        "X-Relay-Signature": signature_header,
                        "User-Agent": "Relay-Webhooks/0.1",
                    },
                )
            response_status = response.status_code
            response_body = response.text[:MAX_RESPONSE_CHARS]
            success = 200 <= response.status_code < 300
            retryable = response.status_code in {408, 425, 429} or response.status_code >= 500
            if not success:
                error = f"Receiver returned HTTP {response.status_code}."
        except InvalidWebhookDestinationError as exc:
            error = str(exc)
            retryable = False
        except httpx.TimeoutException as exc:
            error = f"Webhook timed out: {exc}"
            retryable = True
        except httpx.HTTPError as exc:
            error = f"Webhook transport error: {exc}"
            retryable = True
        except Exception as exc:  # noqa: BLE001 - delivery records any failure
            error = f"Webhook delivery error: {exc}"
            retryable = True

        await self._finish(
            delivery_id,
            success=success,
            retryable=retryable,
            response_status=response_status,
            response_body=response_body,
            error=error,
            duration_seconds=time.perf_counter() - http_started,
        )
        return success

    async def _finish(
        self,
        delivery_id: uuid.UUID,
        *,
        success: bool,
        retryable: bool,
        response_status: int | None,
        response_body: str | None,
        error: str | None,
        duration_seconds: float = 0.0,
    ) -> None:
        now = await database_now(self.session)
        delivery = await self.session.get(WebhookDelivery, delivery_id, with_for_update=True)
        if delivery is None:
            await self.session.commit()
            return
        endpoint = await self.session.get(WebhookEndpoint, delivery.endpoint_id)
        delivery.response_status = response_status
        delivery.response_body = response_body
        delivery.error = error

        if success:
            delivery.status = WebhookDeliveryStatus.DELIVERED
            delivery.delivered_at = now
            delivery.next_attempt_at = None
            if endpoint is not None:
                endpoint.last_success_at = now
        elif endpoint is not None and retryable and delivery.attempt_count < endpoint.max_attempts:
            delivery.status = WebhookDeliveryStatus.RETRYING
            delivery.next_attempt_at = now + timedelta(
                seconds=min(300, 5 * 2 ** max(0, delivery.attempt_count - 1))
            )
            if endpoint is not None:
                endpoint.last_failure_at = now
        else:
            delivery.status = WebhookDeliveryStatus.FAILED
            delivery.next_attempt_at = None
            if endpoint is not None:
                endpoint.last_failure_at = now
        record_webhook_delivery(delivery.status.value, duration_seconds)
        await self.session.commit()


async def emit_webhook(
    session: AsyncSession, event_type: str, data: dict[str, Any], *, owner_id: uuid.UUID | None = None
) -> None:
    """Queue webhook deliveries inside the caller's transaction."""

    await WebhookService(session).emit(event_type, data, owner_id=owner_id)
