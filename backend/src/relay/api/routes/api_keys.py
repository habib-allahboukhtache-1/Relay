import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from relay.api.api_auth import ApiGuard
from relay.api.deps import SessionDep
from relay.models.api_key import ApiKey
from relay.schemas.api_keys import (
    ApiKeyCreate,
    ApiKeyCreated,
    ApiKeyPage,
    ApiKeyRead,
    ApiKeyRotate,
)
from relay.services.api_keys import ApiKeyService

router = APIRouter(prefix="/api/v1/api-keys", tags=["api-keys"])

LimitParam = Annotated[int, Query(ge=1, le=100)]
OffsetParam = Annotated[int, Query(ge=0)]


def _created(key: ApiKey, secret: str) -> ApiKeyCreated:
    return ApiKeyCreated(
        **ApiKeyRead.model_validate(key).model_dump(),
        secret=secret,
    )


@router.post("", response_model=ApiKeyCreated, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    body: ApiKeyCreate, session: SessionDep, principal: ApiGuard
) -> ApiKeyCreated:
    key, secret = await ApiKeyService(session).create(body, owner_id=principal.owner_id)
    return _created(key, secret)


@router.get("", response_model=ApiKeyPage)
async def list_api_keys(
    session: SessionDep,
    principal: ApiGuard,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> ApiKeyPage:
    items, total = await ApiKeyService(session).list_keys(
        limit=limit, offset=offset, owner_id=principal.owner_id
    )
    return ApiKeyPage(
        items=[ApiKeyRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{key_id}", response_model=ApiKeyRead)
async def get_api_key(key_id: uuid.UUID, session: SessionDep, principal: ApiGuard) -> ApiKeyRead:
    return ApiKeyRead.model_validate(
        await ApiKeyService(session).get(key_id, owner_id=principal.owner_id)
    )


@router.post("/{key_id}/revoke", response_model=ApiKeyRead)
async def revoke_api_key(key_id: uuid.UUID, session: SessionDep, principal: ApiGuard) -> ApiKeyRead:
    return ApiKeyRead.model_validate(
        await ApiKeyService(session).revoke(key_id, owner_id=principal.owner_id)
    )


@router.post("/{key_id}/rotate", response_model=ApiKeyCreated)
async def rotate_api_key(
    key_id: uuid.UUID, body: ApiKeyRotate, session: SessionDep, principal: ApiGuard
) -> ApiKeyCreated:
    key, secret = await ApiKeyService(session).rotate(key_id, body, owner_id=principal.owner_id)
    return _created(key, secret)
