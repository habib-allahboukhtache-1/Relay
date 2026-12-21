import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from relay.api.api_auth import ApiGuard
from relay.api.deps import SessionDep
from relay.schemas.assignments import AssignmentRead
from relay.schemas.dead_letters import (
    DeadLetterDetail,
    DeadLetterDiscard,
    DeadLetterPage,
    DeadLetterRead,
    DeadLetterRequeueResult,
)
from relay.schemas.jobs import JobRead
from relay.services.assignments import AssignmentService
from relay.services.dead_letters import DeadLetterService
from relay.services.jobs import JobService

router = APIRouter(prefix="/api/v1/dead-letters", tags=["dead-letters"])

LimitParam = Annotated[int, Query(ge=1, le=100)]
OffsetParam = Annotated[int, Query(ge=0)]


@router.get("", response_model=DeadLetterPage)
async def list_dead_letters(
    session: SessionDep,
    principal: ApiGuard,
    reason: Annotated[str | None, Query(max_length=64)] = None,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> DeadLetterPage:
    entries, total = await DeadLetterService(session).list_entries(
        reason=reason, limit=limit, offset=offset, owner_id=principal.owner_id
    )
    return DeadLetterPage(
        items=[DeadLetterRead.model_validate(entry) for entry in entries],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{entry_id}", response_model=DeadLetterDetail)
async def get_dead_letter(
    entry_id: uuid.UUID, session: SessionDep, principal: ApiGuard
) -> DeadLetterDetail:
    entry = await DeadLetterService(session).get(entry_id, owner_id=principal.owner_id)
    job = await JobService(session).get(entry.job_id, owner_id=principal.owner_id)
    attempts, _ = await AssignmentService(session).list_for_job(
        entry.job_id, limit=100, offset=0, owner_id=principal.owner_id
    )
    return DeadLetterDetail(
        entry=DeadLetterRead.model_validate(entry),
        job=JobRead.model_validate(job),
        attempts=[AssignmentRead.model_validate(item) for item in attempts],
    )


@router.post("/{entry_id}/requeue", response_model=DeadLetterRequeueResult)
async def requeue_dead_letter(
    entry_id: uuid.UUID, session: SessionDep, principal: ApiGuard
) -> DeadLetterRequeueResult:
    entry, job = await DeadLetterService(session).requeue(entry_id, owner_id=principal.owner_id)
    return DeadLetterRequeueResult(
        entry=DeadLetterRead.model_validate(entry),
        job=JobRead.model_validate(job),
    )


@router.post("/{entry_id}/discard", response_model=DeadLetterRead)
async def discard_dead_letter(
    entry_id: uuid.UUID, body: DeadLetterDiscard, session: SessionDep, principal: ApiGuard
) -> DeadLetterRead:
    entry = await DeadLetterService(session).discard(
        entry_id, confirm=body.confirm, reason=body.reason, owner_id=principal.owner_id
    )
    return DeadLetterRead.model_validate(entry)