import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from relay.api.api_auth import ApiGuard
from relay.api.deps import SessionDep
from relay.models.observability import AlertState
from relay.schemas.alerts import (
    AlertInstancePage,
    AlertInstanceRead,
    AlertNotificationRead,
    AlertRuleCreate,
    AlertRulePage,
    AlertRuleRead,
    AlertRuleUpdate,
)
from relay.services.alerts import AlertService

router = APIRouter(prefix="/api/v1", tags=["observability"])

LimitParam = Annotated[int, Query(ge=1, le=100)]
OffsetParam = Annotated[int, Query(ge=0)]


@router.post("/alert-rules", response_model=AlertRuleRead, status_code=status.HTTP_201_CREATED)
async def create_alert_rule(
    body: AlertRuleCreate, session: SessionDep, principal: ApiGuard
) -> AlertRuleRead:
    return AlertRuleRead.model_validate(
        await AlertService(session).create_rule(body, owner_id=principal.owner_id)
    )


@router.get("/alert-rules", response_model=AlertRulePage)
async def list_alert_rules(
    session: SessionDep,
    principal: ApiGuard,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> AlertRulePage:
    items, total = await AlertService(session).list_rules(
        limit=limit, offset=offset, owner_id=principal.owner_id
    )
    return AlertRulePage(
        items=[AlertRuleRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/alert-rules/{rule_id}", response_model=AlertRuleRead)
async def get_alert_rule(
    rule_id: uuid.UUID, session: SessionDep, principal: ApiGuard
) -> AlertRuleRead:
    return AlertRuleRead.model_validate(
        await AlertService(session).get_rule(rule_id, owner_id=principal.owner_id)
    )


@router.patch("/alert-rules/{rule_id}", response_model=AlertRuleRead)
async def update_alert_rule(
    rule_id: uuid.UUID, body: AlertRuleUpdate, session: SessionDep, principal: ApiGuard
) -> AlertRuleRead:
    return AlertRuleRead.model_validate(
        await AlertService(session).update_rule(rule_id, body, owner_id=principal.owner_id)
    )


@router.post("/alert-rules/{rule_id}/enable", response_model=AlertRuleRead)
async def enable_alert_rule(
    rule_id: uuid.UUID, session: SessionDep, principal: ApiGuard
) -> AlertRuleRead:
    return AlertRuleRead.model_validate(
        await AlertService(session).set_enabled(rule_id, enabled=True, owner_id=principal.owner_id)
    )


@router.post("/alert-rules/{rule_id}/disable", response_model=AlertRuleRead)
async def disable_alert_rule(
    rule_id: uuid.UUID, session: SessionDep, principal: ApiGuard
) -> AlertRuleRead:
    return AlertRuleRead.model_validate(
        await AlertService(session).set_enabled(
            rule_id, enabled=False, owner_id=principal.owner_id
        )
    )


@router.get("/alerts", response_model=AlertInstancePage)
async def list_alerts(
    session: SessionDep,
    principal: ApiGuard,
    state: Annotated[AlertState | None, Query()] = None,
    rule_id: Annotated[uuid.UUID | None, Query()] = None,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> AlertInstancePage:
    items, total = await AlertService(session).list_instances(
        state=state, rule_id=rule_id, limit=limit, offset=offset, owner_id=principal.owner_id
    )
    return AlertInstancePage(
        items=[AlertInstanceRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/alerts/{instance_id}/acknowledge", response_model=AlertInstanceRead)
async def acknowledge_alert(
    instance_id: uuid.UUID, session: SessionDep, principal: ApiGuard
) -> AlertInstanceRead:
    return AlertInstanceRead.model_validate(
        await AlertService(session).acknowledge(instance_id, owner_id=principal.owner_id)
    )


@router.post("/alerts/{instance_id}/resolve", response_model=AlertInstanceRead)
async def resolve_alert(
    instance_id: uuid.UUID, session: SessionDep, principal: ApiGuard
) -> AlertInstanceRead:
    return AlertInstanceRead.model_validate(
        await AlertService(session).resolve(instance_id, owner_id=principal.owner_id)
    )


@router.get("/alert-notifications", response_model=list[AlertNotificationRead])
async def list_alert_notifications(
    session: SessionDep,
    principal: ApiGuard,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> list[AlertNotificationRead]:
    items, _ = await AlertService(session).list_notifications(
        limit=limit, offset=offset, owner_id=principal.owner_id
    )
    return [AlertNotificationRead.model_validate(item) for item in items]