import uuid

from fastapi import APIRouter, Response, status

from relay.api.deps import SessionDep
from relay.api.worker_auth import WorkerDep
from relay.models.assignment import JobAssignment
from relay.schemas.assignments import (
    AssignmentCancellation,
    AssignmentComplete,
    AssignmentFailure,
    AssignmentRead,
    ClaimedJob,
    ReportedExecution,
)
from relay.schemas.jobs import JobRead
from relay.schemas.logs import TaskLogBatch
from relay.services.assignments import AssignmentService
from relay.services.errors import AssignmentNotFoundError, AssignmentOwnershipError
from relay.services.job_logs import JobLogService

router = APIRouter(prefix="/internal/v1", tags=["internal-jobs"])


@router.post(
    "/jobs/claim",
    response_model=ClaimedJob,
    responses={204: {"description": "No eligible job is available"}},
)
async def claim_job(worker: WorkerDep, session: SessionDep) -> ClaimedJob | Response:
    claimed = await AssignmentService(session).claim(worker.id)
    if claimed is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return ClaimedJob(
        assignment_id=claimed.assignment.id,
        fencing_token=claimed.assignment.fencing_token,
        claimed_at=claimed.assignment.claimed_at,
        lease_expires_at=claimed.assignment.lease_expires_at,
        job=JobRead.model_validate(claimed.job),
    )


@router.post(
    "/assignments/{assignment_id}/complete",
    response_model=ReportedExecution,
)
async def complete_assignment(
    assignment_id: uuid.UUID,
    body: AssignmentComplete,
    worker: WorkerDep,
    session: SessionDep,
) -> ReportedExecution:
    assignment, job = await AssignmentService(session).complete(worker.id, assignment_id, body)
    return ReportedExecution(
        assignment=AssignmentRead.model_validate(assignment),
        job=JobRead.model_validate(job),
    )


@router.post(
    "/assignments/{assignment_id}/fail",
    response_model=ReportedExecution,
)
async def fail_assignment(
    assignment_id: uuid.UUID,
    body: AssignmentFailure,
    worker: WorkerDep,
    session: SessionDep,
) -> ReportedExecution:
    assignment, job = await AssignmentService(session).fail(worker.id, assignment_id, body)
    return ReportedExecution(
        assignment=AssignmentRead.model_validate(assignment),
        job=JobRead.model_validate(job),
    )


@router.post(
    "/assignments/{assignment_id}/cancel",
    response_model=ReportedExecution,
)
async def cancel_assignment(
    assignment_id: uuid.UUID,
    body: AssignmentCancellation,
    worker: WorkerDep,
    session: SessionDep,
) -> ReportedExecution:
    assignment, job = await AssignmentService(session).cancel(worker.id, assignment_id, body)
    return ReportedExecution(
        assignment=AssignmentRead.model_validate(assignment),
        job=JobRead.model_validate(job),
    )


@router.post("/assignments/{assignment_id}/logs")
async def report_assignment_logs(
    assignment_id: uuid.UUID,
    body: TaskLogBatch,
    worker: WorkerDep,
    session: SessionDep,
) -> dict[str, int]:
    assignment = await session.get(JobAssignment, assignment_id)
    if assignment is None:
        raise AssignmentNotFoundError(f"Assignment {assignment_id} was not found.")
    if assignment.worker_id != worker.id:
        raise AssignmentOwnershipError(assignment_id)
    recorded = await JobLogService(session).record_task_logs(
        job_id=assignment.job_id,
        assignment_id=assignment.id,
        worker_id=worker.id,
        entries=body.entries,
    )
    return {"recorded": recorded}
