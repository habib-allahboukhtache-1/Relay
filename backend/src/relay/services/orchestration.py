from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.job import Job
from relay.services.dependencies import DependencyService
from relay.services.workflows import WorkflowOrchestrator


async def handle_job_terminal(session: AsyncSession, job: Job, *, now: datetime) -> None:
    """Propagate one terminal job into dependency and workflow state.

    Runs inside the caller's transaction so a retry/DLQ decision and any
    downstream activation commit together.
    """

    if not job.status.is_terminal:
        return
    await DependencyService(session).resolve_dependents(job.id, now=now)
    await WorkflowOrchestrator(session).on_job_terminal(job, now=now)
