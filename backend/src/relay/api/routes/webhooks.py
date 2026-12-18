import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from relay.api.deps import SessionDep
from relay.models.webhook import WebhookDeliveryStatus, WebhookEndpoint
from relay.schemas.webhooks import (
    WebhookCreate,
    WebhookCreated,
    WebhookDeliveryPage,
    WebhookDeliveryRead,
    WebhookPage,
    WebhookRead,
    WebhookSecretRotated,
    WebhookUpdate,
)
from relay.services.webhooks import WebhookService

router = APIRouter(prefix="/api/v1/webhooks", tags=["webhooks"])

LimitParam = Annotated[int, Query(ge=1, le=100)]
OffsetParam = Annotated[int, Query(ge=0)]


def _created(endpoint: WebhookEndpoint, secret: str) -> WebhookCreated:
    return WebhookCreated(**WebhookRead.model_validate(endpoint).model_dump(), secret=secret)


@router.post("", response_model=WebhookCreated, status_code=status.HTTP_201_CREATED)
async def create_webhook(body: WebhookCreate, session: SessionDep) -> WebhookCreated:
    endpoint, secret = await WebhookService(session).create(body)
    return _created(endpoint, secret)


@router.get("", response_model=WebhookPage)
async def list_webhooks(
    session: SessionDep,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> WebhookPage:
    items, total = await WebhookService(session).list_endpoints(limit=limit, offset=offset)
    return WebhookPage(
        items=[WebhookRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/deliveries/{delivery_id}", response_model=WebhookDeliveryRead)
async def get_delivery(delivery_id: uuid.UUID, session: SessionDep) -> WebhookDeliveryRead:
    return WebhookDeliveryRead.model_validate(
        await WebhookService(session).get_delivery(delivery_id)
    )


@router.get("/{endpoint_id}", response_model=WebhookRead)
async def get_webhook(endpoint_id: uuid.UUID, session: SessionDep) -> WebhookRead:
    return WebhookRead.model_validate(await WebhookService(session).get(endpoint_id))


@router.patch("/{endpoint_id}", response_model=WebhookRead)
async def update_webhook(
    endpoint_id: uuid.UUID, body: WebhookUpdate, session: SessionDep
) -> WebhookRead:
    return WebhookRead.model_validate(await WebhookService(session).update(endpoint_id, body))


@router.delete("/{endpoint_id}", response_model=WebhookRead)
async def delete_webhook(endpoint_id: uuid.UUID, session: SessionDep) -> WebhookRead:
    return WebhookRead.model_validate(await WebhookService(session).delete(endpoint_id))


@router.post("/{endpoint_id}/rotate-secret", response_model=WebhookSecretRotated)
async def rotate_webhook_secret(
    endpoint_id: uuid.UUID, session: SessionDep
) -> WebhookSecretRotated:
    endpoint, secret = await WebhookService(session).rotate_secret(endpoint_id)
    assert endpoint.previous_secret_expires_at is not None
    return WebhookSecretRotated(
        secret=secret,
        previous_secret_expires_at=endpoint.previous_secret_expires_at,
    )


@router.get("/{endpoint_id}/deliveries", response_model=WebhookDeliveryPage)
async def list_deliveries(
    endpoint_id: uuid.UUID,
    session: SessionDep,
    status_filter: Annotated[WebhookDeliveryStatus | None, Query(alias="status")] = None,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> WebhookDeliveryPage:
    items, total = await WebhookService(session).list_deliveries(
        endpoint_id, status=status_filter, limit=limit, offset=offset
    )
    return WebhookDeliveryPage(
        items=[WebhookDeliveryRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )
