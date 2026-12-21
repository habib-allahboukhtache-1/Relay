import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from relay.api.api_auth import ApiGuard
from relay.api.deps import SessionDep
from relay.models.schedule import Schedule
from relay.schemas.schedules import (
    ScheduleCreate,
    ScheduleExecutionPage,
    ScheduleExecutionRead,
    ScheduleOccurrences,
    SchedulePage,
    ScheduleRead,
    ScheduleUpdate,
)
from relay.services.scheduling import ScheduleService

router = APIRouter(prefix="/api/v1/schedules", tags=["schedules"])

LimitParam = Annotated[int, Query(ge=1, le=100)]
OffsetParam = Annotated[int, Query(ge=0)]


def _read(schedule: Schedule) -> ScheduleRead:
    return ScheduleRead.model_validate(schedule)


@router.post("", response_model=ScheduleRead, status_code=status.HTTP_201_CREATED)
async def create_schedule(
    body: ScheduleCreate, session: SessionDep, principal: ApiGuard
) -> ScheduleRead:
    return _read(await ScheduleService(session).create(body, owner_id=principal.owner_id))


@router.get("", response_model=SchedulePage)
async def list_schedules(
    session: SessionDep,
    principal: ApiGuard,
    enabled: Annotated[bool | None, Query()] = None,
    queue_id: Annotated[uuid.UUID | None, Query()] = None,
    include_archived: Annotated[bool, Query()] = False,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> SchedulePage:
    items, total = await ScheduleService(session).list_schedules(
        enabled=enabled,
        queue_id=queue_id,
        include_archived=include_archived,
        limit=limit,
        offset=offset,
        owner_id=principal.owner_id,
    )
    return SchedulePage(
        items=[_read(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{schedule_id}", response_model=ScheduleRead)
async def get_schedule(schedule_id: uuid.UUID, session: SessionDep, principal: ApiGuard) -> ScheduleRead:
    return _read(await ScheduleService(session).get(schedule_id, owner_id=principal.owner_id))


@router.patch("/{schedule_id}", response_model=ScheduleRead)
async def update_schedule(
    schedule_id: uuid.UUID, body: ScheduleUpdate, session: SessionDep, principal: ApiGuard
) -> ScheduleRead:
    return _read(
        await ScheduleService(session).update(schedule_id, body, owner_id=principal.owner_id)
    )


@router.post("/{schedule_id}/enable", response_model=ScheduleRead)
async def enable_schedule(schedule_id: uuid.UUID, session: SessionDep, principal: ApiGuard) -> ScheduleRead:
    return _read(
        await ScheduleService(session).set_enabled(
            schedule_id, enabled=True, owner_id=principal.owner_id
        )
    )


@router.post("/{schedule_id}/disable", response_model=ScheduleRead)
async def disable_schedule(schedule_id: uuid.UUID, session: SessionDep, principal: ApiGuard) -> ScheduleRead:
    return _read(
        await ScheduleService(session).set_enabled(
            schedule_id, enabled=False, owner_id=principal.owner_id
        )
    )


@router.delete("/{schedule_id}", response_model=ScheduleRead)
async def archive_schedule(schedule_id: uuid.UUID, session: SessionDep, principal: ApiGuard) -> ScheduleRead:
    return _read(await ScheduleService(session).archive(schedule_id, owner_id=principal.owner_id))


@router.get("/{schedule_id}/next-occurrences", response_model=ScheduleOccurrences)
async def next_occurrences(
    schedule_id: uuid.UUID,
    session: SessionDep,
    principal: ApiGuard,
    count: Annotated[int, Query(ge=1, le=20)] = 5,
) -> ScheduleOccurrences:
    return ScheduleOccurrences(
        occurrences=await ScheduleService(session).next_occurrences(
            schedule_id, count=count, owner_id=principal.owner_id
        )
    )


@router.get("/{schedule_id}/executions", response_model=ScheduleExecutionPage)
async def schedule_history(
    schedule_id: uuid.UUID,
    session: SessionDep,
    principal: ApiGuard,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> ScheduleExecutionPage:
    items, total = await ScheduleService(session).history(
        schedule_id, limit=limit, offset=offset, owner_id=principal.owner_id
    )
    return ScheduleExecutionPage(
        items=[ScheduleExecutionRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )