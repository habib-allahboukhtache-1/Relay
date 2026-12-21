import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.job import Job
from relay.models.observability import JobLogEntry
from relay.observability.tracing import current_trace_id
from relay.schemas.logs import TaskLogEntry


class JobLogService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def record_system(
        self,
        *,
        job_id: uuid.UUID,
        assignment_id: uuid.UUID | None,
        worker_id: uuid.UUID | None,
        level: str,
        message: str,
        context: dict[str, Any] | None = None,
    ) -> None:
        self.session.add(
            JobLogEntry(
                job_id=job_id,
                assignment_id=assignment_id,
                worker_id=worker_id,
                source="SYSTEM",
                level=level.upper(),
                message=message,
                context=context or {},
                trace_id=current_trace_id(),
            )
        )

    async def record_task_logs(
        self,
        *,
        job_id: uuid.UUID,
        assignment_id: uuid.UUID,
        worker_id: uuid.UUID,
        entries: list[TaskLogEntry],
    ) -> int:
        trace_id = current_trace_id()
        for entry in entries:
            self.session.add(
                JobLogEntry(
                    job_id=job_id,
                    assignment_id=assignment_id,
                    worker_id=worker_id,
                    source="TASK",
                    level=entry.level,
                    message=entry.message,
                    context=entry.context,
                    trace_id=trace_id,
                    event_time=entry.event_time,
                )
            )
        await self.session.commit()
        return len(entries)

    async def search(
        self,
        *,
        job_id: uuid.UUID | None = None,
        worker_id: uuid.UUID | None = None,
        workflow_execution_id: uuid.UUID | None = None,
        trace_id: str | None = None,
        level: str | None = None,
        source: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
        owner_id: uuid.UUID | None = None,
    ) -> tuple[list[JobLogEntry], int]:
        conditions: list[ColumnElement[bool]] = []
        if owner_id is not None:
            conditions.append(
                JobLogEntry.job_id.in_(select(Job.id).where(Job.owner_id == owner_id))
            )
        if job_id is not None:
            conditions.append(JobLogEntry.job_id == job_id)
        if worker_id is not None:
            conditions.append(JobLogEntry.worker_id == worker_id)
        if trace_id:
            conditions.append(JobLogEntry.trace_id == trace_id)
        if level:
            conditions.append(JobLogEntry.level == level.upper())
        if source:
            conditions.append(JobLogEntry.source == source.upper())
        if start:
            conditions.append(JobLogEntry.created_at >= start)
        if end:
            conditions.append(JobLogEntry.created_at <= end)
        if workflow_execution_id is not None:
            conditions.append(
                JobLogEntry.context["workflow_execution_id"].astext == str(workflow_execution_id)
            )
        if search:
            escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            conditions.append(JobLogEntry.message.ilike(f"%{escaped}%", escape="\\"))

        total = await self.session.scalar(
            select(func.count()).select_from(JobLogEntry).where(*conditions)
        )
        items = list(
            (
                await self.session.scalars(
                    select(JobLogEntry)
                    .where(*conditions)
                    .order_by(JobLogEntry.created_at.desc(), JobLogEntry.id.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return items, total or 0
