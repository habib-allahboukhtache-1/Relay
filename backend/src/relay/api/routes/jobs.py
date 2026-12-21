import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Header, Query, Response, status

from relay.api.api_auth import ApiGuard
from relay.api.deps import SessionDep
from relay.models.job_status import JobStatus
from relay.schemas.assignments import AssignmentPage, AssignmentRead
from relay.schemas.jobs import (
    JobCreate,
    JobOrder,
    JobPage,
    JobRead,
    RetryPolicyUpdate,
)
from relay.services.assignments import AssignmentService
from relay.services.jobs import JobService

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])

LimitParam = Annotated[int, Query(ge=1, le=100)]
OffsetParam = Annotated[int, Query(ge=0)]


@router.post("", response_model=JobRead, status_code=status.HTTP_201_CREATED)
async def submit_job(
    body: JobCreate,
    session: SessionDep,
    response: Response,
    principal: ApiGuard,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=255)] = None,
) -> JobRead:
    outcome = await JobService(session).submit_idempotent(
        body, idempotency_key=idempotency_key, owner_id=principal.owner_id
    )
    if outcome.replayed:
        response.status_code = status.HTTP_200_OK
        response.headers["Idempotent-Replayed"] = "true"
    return JobRead.model_validate(outcome.job)


@router.get("", response_model=JobPage)
async def list_jobs(
    session: SessionDep,
    principal: ApiGuard,
    status_filter: Annotated[JobStatus | None, Query(alias="status")] = None,
    queue_id: Annotated[uuid.UUID | None, Query()] = None,
    priority: Annotated[int | None, Query(ge=0, le=100)] = None,
    worker_id: Annotated[uuid.UUID | None, Query()] = None,
    created_after: Annotated[datetime | None, Query()] = None,
    created_before: Annotated[datetime | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    order_by: Annotated[JobOrder, Query()] = JobOrder.CREATED_DESC,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> JobPage:
    items, total = await JobService(session).list_jobs(
        status=status_filter,
        queue_id=queue_id,
        priority=priority,
        worker_id=worker_id,
        created_after=created_after,
        created_before=created_before,
        search=q,
        limit=limit,
        offset=offset,
        order=order_by,
        owner_id=principal.owner_id,
    )
    return JobPage(
        items=[JobRead.model_validate(job) for job in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{job_id}", response_model=JobRead)
async def get_job(job_id: uuid.UUID, session: SessionDep, principal: ApiGuard) -> JobRead:
    job = await JobService(session).get(job_id, owner_id=principal.owner_id)
    return JobRead.model_validate(job)


@router.post("/{job_id}/cancel", response_model=JobRead)
async def cancel_job(job_id: uuid.UUID, session: SessionDep, principal: ApiGuard) -> JobRead:
    job = await JobService(session).cancel(job_id, owner_id=principal.owner_id)
    return JobRead.model_validate(job)


@router.post("/{job_id}/retry", response_model=JobRead)
async def retry_job(job_id: uuid.UUID, session: SessionDep, principal: ApiGuard) -> JobRead:
    job = await JobService(session).retry(job_id, owner_id=principal.owner_id)
    return JobRead.model_validate(job)


@router.patch("/{job_id}/retry-policy", response_model=JobRead)
async def update_retry_policy(
    job_id: uuid.UUID, body: RetryPolicyUpdate, session: SessionDep, principal: ApiGuard
) -> JobRead:
    job = await JobService(session).update_retry_policy(
        job_id, body.retry_policy, owner_id=principal.owner_id
    )
    return JobRead.model_validate(job)


@router.get("/{job_id}/attempts", response_model=AssignmentPage)
async def list_job_attempts(
    job_id: uuid.UUID,
    session: SessionDep,
    principal: ApiGuard,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> AssignmentPage:
    await JobService(session).get(job_id, owner_id=principal.owner_id)
    attempts, total = await AssignmentService(session).list_for_job(
        job_id, limit=limit, offset=offset
    )
    return AssignmentPage(
        items=[AssignmentRead.model_validate(item) for item in attempts],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{job_id}/attempts/{attempt_id}", response_model=AssignmentRead)
async def get_job_attempt(
    job_id: uuid.UUID, attempt_id: uuid.UUID, session: SessionDep, principal: ApiGuard
) -> AssignmentRead:
    await JobService(session).get(job_id, owner_id=principal.owner_id)
    attempt = await AssignmentService(session).get_attempt(job_id, attempt_id)
    return AssignmentRead.model_validate(attempt)
