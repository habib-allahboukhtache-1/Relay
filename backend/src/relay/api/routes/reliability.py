import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from relay.api.api_auth import ApiGuard
from relay.api.deps import SessionDep
from relay.models.assignment_status import AssignmentStatus
from relay.models.job_status import JobStatus
from relay.schemas.assignments import AssignmentPage, AssignmentRead
from relay.schemas.jobs import JobOrder, JobPage, JobRead
from relay.schemas.reliability import RecoveryStatusRead
from relay.services.assignments import AssignmentService
from relay.services.jobs import JobService
from relay.services.recovery import RecoveryService

router = APIRouter(prefix="/api/v1", tags=["reliability"])

LimitParam = Annotated[int, Query(ge=1, le=100)]
OffsetParam = Annotated[int, Query(ge=0)]


@router.get("/recovery/summary", response_model=RecoveryStatusRead)
async def recovery_summary(
    session: SessionDep, principal: ApiGuard
) -> RecoveryStatusRead:
    status = await RecoveryService(session).inspect(owner_id=principal.owner_id)
    return RecoveryStatusRead.model_validate(status)


@router.get("/assignments", response_model=AssignmentPage)
async def list_assignments(
    session: SessionDep,
    principal: ApiGuard,
    status_filter: Annotated[AssignmentStatus | None, Query(alias="status")] = None,
    worker_id: Annotated[uuid.UUID | None, Query()] = None,
    job_id: Annotated[uuid.UUID | None, Query()] = None,
    job_ids: Annotated[list[uuid.UUID] | None, Query()] = None,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> AssignmentPage:
    assignments, total = await AssignmentService(session).list_all(
        status=status_filter,
        worker_id=worker_id,
        job_id=job_id,
        job_ids=job_ids,
        limit=limit,
        offset=offset,
        owner_id=principal.owner_id,
    )
    return AssignmentPage(
        items=[AssignmentRead.model_validate(item) for item in assignments],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/retries", response_model=JobPage)
async def list_scheduled_retries(
    session: SessionDep,
    principal: ApiGuard,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> JobPage:
    items, total = await JobService(session).list_jobs(
        status=JobStatus.RETRY_WAIT,
        order=JobOrder.RETRY_DUE,
        limit=limit,
        offset=offset,
        owner_id=principal.owner_id,
    )
    return JobPage(
        items=[JobRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )