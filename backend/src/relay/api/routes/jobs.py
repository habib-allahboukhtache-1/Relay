import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from relay.api.deps import SessionDep
from relay.models.job_status import JobStatus
from relay.schemas.jobs import JobCreate, JobOrder, JobPage, JobRead
from relay.services.jobs import JobService

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])

LimitParam = Annotated[int, Query(ge=1, le=100)]
OffsetParam = Annotated[int, Query(ge=0)]


@router.post("", response_model=JobRead, status_code=status.HTTP_201_CREATED)
async def submit_job(body: JobCreate, session: SessionDep) -> JobRead:
    job = await JobService(session).submit(body)
    return JobRead.model_validate(job)


@router.get("", response_model=JobPage)
async def list_jobs(
    session: SessionDep,
    status_filter: Annotated[JobStatus | None, Query(alias="status")] = None,
    queue_id: Annotated[uuid.UUID | None, Query()] = None,
    priority: Annotated[int | None, Query(ge=0, le=100)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    order_by: Annotated[JobOrder, Query()] = JobOrder.CREATED_DESC,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> JobPage:
    items, total = await JobService(session).list_jobs(
        status=status_filter,
        queue_id=queue_id,
        priority=priority,
        search=q,
        limit=limit,
        offset=offset,
        order=order_by,
    )
    return JobPage(
        items=[JobRead.model_validate(job) for job in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{job_id}", response_model=JobRead)
async def get_job(job_id: uuid.UUID, session: SessionDep) -> JobRead:
    job = await JobService(session).get(job_id)
    return JobRead.model_validate(job)


@router.post("/{job_id}/cancel", response_model=JobRead)
async def cancel_job(job_id: uuid.UUID, session: SessionDep) -> JobRead:
    job = await JobService(session).cancel(job_id)
    return JobRead.model_validate(job)
