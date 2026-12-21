import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

import structlog
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from relay.core.config import settings
from relay.domain.retry import RetryPolicy
from relay.domain.scheduling import (
    next_cron_occurrence,
    validate_cron,
    validate_timezone,
)
from relay.models.dependency import DependencyState
from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.models.queue import Queue
from relay.models.schedule import (
    MisfirePolicy,
    Schedule,
    ScheduleExecution,
    ScheduleExecutionStatus,
    ScheduleKind,
)
from relay.observability.metrics import (
    record_schedule_occurrence,
    record_scheduler_duration,
)
from relay.schemas.jobs import JobCreate
from relay.schemas.schedules import ScheduleCreate, ScheduleUpdate
from relay.services.clock import database_now
from relay.services.errors import (
    InvalidScheduleError,
    NotFoundError,
    ScheduleNameConflictError,
)
from relay.services.jobs import build_job
from relay.services.state import apply_transition
from relay.services.webhooks import emit_webhook

logger = structlog.get_logger()


def next_occurrence(schedule: Schedule, after: datetime) -> datetime:
    if schedule.kind is ScheduleKind.INTERVAL:
        assert schedule.interval_seconds is not None
        return after + timedelta(seconds=schedule.interval_seconds)
    assert schedule.cron_expression is not None
    return next_cron_occurrence(schedule.cron_expression, schedule.timezone, after)


def initial_next_run(
    *,
    kind: ScheduleKind,
    interval_seconds: int | None,
    cron_expression: str | None,
    timezone: str,
    starts_at: datetime | None,
    after: datetime,
) -> datetime:
    if kind is ScheduleKind.INTERVAL:
        assert interval_seconds is not None
        if starts_at is not None and starts_at > after:
            return starts_at
        if starts_at is not None:
            elapsed = (after - starts_at).total_seconds()
            steps = int(elapsed // interval_seconds) + 1
            return starts_at + timedelta(seconds=steps * interval_seconds)
        return after + timedelta(seconds=interval_seconds)

    assert cron_expression is not None
    reference = (
        starts_at - timedelta(microseconds=1)
        if starts_at is not None and starts_at > after
        else after
    )
    return next_cron_occurrence(cron_expression, timezone, reference)


def next_after_now(schedule: Schedule, now: datetime) -> datetime:
    if schedule.kind is ScheduleKind.INTERVAL:
        assert schedule.interval_seconds is not None
        cursor = schedule.next_run_at
        if cursor > now:
            return cursor
        steps = int((now - cursor).total_seconds() // schedule.interval_seconds) + 1
        return cursor + timedelta(seconds=steps * schedule.interval_seconds)
    assert schedule.cron_expression is not None
    return next_cron_occurrence(schedule.cron_expression, schedule.timezone, now)


@dataclass
class ScheduleRunSummary:
    schedules_processed: int = 0
    jobs_created: int = 0
    occurrences_skipped: int = 0


class ScheduleService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self, data: ScheduleCreate, *, owner_id: uuid.UUID | None = None
    ) -> Schedule:
        queue = await self.session.get(Queue, data.queue_id)
        if queue is None or (owner_id is not None and queue.owner_id != owner_id):
            raise NotFoundError(f"Queue {data.queue_id} was not found.")
        now = await database_now(self.session)
        next_run = initial_next_run(
            kind=data.kind,
            interval_seconds=data.interval_seconds,
            cron_expression=data.cron_expression,
            timezone=data.timezone,
            starts_at=data.starts_at,
            after=now,
        )
        if data.ends_at is not None and next_run > data.ends_at:
            raise InvalidScheduleError("The schedule window contains no future occurrence.")

        schedule = Schedule(
            owner_id=queue.owner_id,
            name=data.name,
            description=data.description,
            queue_id=data.queue_id,
            task_type=data.task_type,
            payload=data.payload,
            job_metadata=data.metadata,
            priority=data.priority,
            timeout_seconds=data.timeout_seconds,
            retry_policy=(
                data.retry_policy.model_dump(mode="json") if data.retry_policy is not None else None
            ),
            kind=data.kind,
            interval_seconds=data.interval_seconds,
            cron_expression=data.cron_expression,
            timezone=data.timezone,
            starts_at=data.starts_at,
            ends_at=data.ends_at,
            next_run_at=next_run,
            enabled=data.enabled,
            misfire_policy=data.misfire_policy,
            catch_up_limit=data.catch_up_limit,
        )
        self.session.add(schedule)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ScheduleNameConflictError(f"Schedule '{data.name}' already exists.") from exc
        await self.session.refresh(schedule)
        return schedule

    async def get(self, schedule_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> Schedule:
        schedule = await self.session.get(Schedule, schedule_id)
        if schedule is None or (owner_id is not None and schedule.owner_id != owner_id):
            raise NotFoundError(f"Schedule {schedule_id} was not found.")
        return schedule

    async def list_schedules(
        self,
        *,
        enabled: bool | None = None,
        kind: ScheduleKind | None = None,
        queue_id: uuid.UUID | None = None,
        include_archived: bool = False,
        limit: int = 20,
        offset: int = 0,
        owner_id: uuid.UUID | None = None,
    ) -> tuple[list[Schedule], int]:
        conditions: list[ColumnElement[bool]] = []
        if owner_id is not None:
            conditions.append(Schedule.owner_id == owner_id)
        if not include_archived:
            conditions.append(Schedule.archived_at.is_(None))
        if enabled is not None:
            conditions.append(Schedule.enabled == enabled)
        if kind is not None:
            conditions.append(Schedule.kind == kind)
        if queue_id is not None:
            conditions.append(Schedule.queue_id == queue_id)
        total = await self.session.scalar(
            select(func.count()).select_from(Schedule).where(*conditions)
        )
        items = list(
            (
                await self.session.scalars(
                    select(Schedule)
                    .where(*conditions)
                    .order_by(Schedule.next_run_at.asc(), Schedule.id.asc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return items, total or 0

    async def update(
        self, schedule_id: uuid.UUID, data: ScheduleUpdate, *, owner_id: uuid.UUID | None = None
    ) -> Schedule:
        schedule = await self.session.get(Schedule, schedule_id, with_for_update=True)
        if schedule is None or (owner_id is not None and schedule.owner_id != owner_id):
            raise NotFoundError(f"Schedule {schedule_id} was not found.")
        if schedule.archived_at is not None:
            raise InvalidScheduleError("Archived schedules cannot be edited.")

        changes = data.model_dump(exclude_unset=True, mode="json")
        recompute = bool(
            {"kind", "interval_seconds", "cron_expression", "timezone", "starts_at", "ends_at"}
            & changes.keys()
        )
        if owner_id is not None and "queue_id" in changes and changes["queue_id"] is not None:
            target = await self.session.get(Queue, changes["queue_id"])
            if target is None or target.owner_id != owner_id:
                raise NotFoundError(f"Queue {changes['queue_id']} was not found.")
        for field, value in changes.items():
            if field == "metadata":
                schedule.job_metadata = value
            else:
                setattr(schedule, field, value)

        if schedule.kind is ScheduleKind.INTERVAL:
            schedule.cron_expression = None
            if schedule.interval_seconds is None:
                raise InvalidScheduleError("interval_seconds is required for INTERVAL schedules.")
        else:
            schedule.interval_seconds = None
            if schedule.cron_expression is None:
                raise InvalidScheduleError("cron_expression is required for CRON schedules.")
            validate_cron(schedule.cron_expression)
        validate_timezone(schedule.timezone)

        if recompute:
            now = await database_now(self.session)
            schedule.next_run_at = initial_next_run(
                kind=schedule.kind,
                interval_seconds=schedule.interval_seconds,
                cron_expression=schedule.cron_expression,
                timezone=schedule.timezone,
                starts_at=schedule.starts_at,
                after=now,
            )
        if schedule.ends_at is not None and schedule.next_run_at > schedule.ends_at:
            raise InvalidScheduleError("The schedule window contains no future occurrence.")

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ScheduleNameConflictError("A schedule with that name already exists.") from exc
        await self.session.refresh(schedule)
        return schedule

    async def set_enabled(
        self, schedule_id: uuid.UUID, *, enabled: bool, owner_id: uuid.UUID | None = None
    ) -> Schedule:
        schedule = await self.session.get(Schedule, schedule_id, with_for_update=True)
        if schedule is None or (owner_id is not None and schedule.owner_id != owner_id):
            raise NotFoundError(f"Schedule {schedule_id} was not found.")
        if schedule.archived_at is not None:
            raise InvalidScheduleError("Archived schedules cannot be enabled.")
        schedule.enabled = enabled
        await self.session.commit()
        await self.session.refresh(schedule)
        return schedule

    async def archive(
        self, schedule_id: uuid.UUID, *, owner_id: uuid.UUID | None = None
    ) -> Schedule:
        schedule = await self.session.get(Schedule, schedule_id, with_for_update=True)
        if schedule is None or (owner_id is not None and schedule.owner_id != owner_id):
            raise NotFoundError(f"Schedule {schedule_id} was not found.")
        if schedule.archived_at is None:
            now = await database_now(self.session)
            schedule.archived_at = now
            schedule.enabled = False
            await self.session.commit()
            await self.session.refresh(schedule)
        return schedule

    async def next_occurrences(
        self, schedule_id: uuid.UUID, *, count: int = 5, owner_id: uuid.UUID | None = None
    ) -> list[datetime]:
        schedule = await self.get(schedule_id, owner_id=owner_id)
        now = await database_now(self.session)
        cursor = (
            schedule.next_run_at if schedule.next_run_at > now else next_after_now(schedule, now)
        )
        occurrences: list[datetime] = []
        while len(occurrences) < count:
            if schedule.ends_at is not None and cursor > schedule.ends_at:
                break
            occurrences.append(cursor)
            cursor = next_occurrence(schedule, cursor)
        return occurrences

    async def history(
        self, schedule_id: uuid.UUID, *, limit: int = 20, offset: int = 0, owner_id: uuid.UUID | None = None
    ) -> tuple[list[ScheduleExecution], int]:
        await self.get(schedule_id, owner_id=owner_id)
        total = await self.session.scalar(
            select(func.count())
            .select_from(ScheduleExecution)
            .where(ScheduleExecution.schedule_id == schedule_id)
        )
        items = list(
            (
                await self.session.scalars(
                    select(ScheduleExecution)
                    .where(ScheduleExecution.schedule_id == schedule_id)
                    .order_by(
                        ScheduleExecution.occurrence_at.desc(),
                        ScheduleExecution.id.desc(),
                    )
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return items, total or 0


class ScheduleRunner:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def run_due(self, *, limit: int = 50) -> ScheduleRunSummary:
        started = time.perf_counter()
        now = await database_now(self.session)
        due_ids = list(
            (
                await self.session.scalars(
                    select(Schedule.id)
                    .where(
                        Schedule.enabled.is_(True),
                        Schedule.archived_at.is_(None),
                        Schedule.next_run_at <= now,
                    )
                    .order_by(Schedule.next_run_at.asc(), Schedule.id.asc())
                    .limit(limit)
                )
            ).all()
        )
        await self.session.commit()

        summary = ScheduleRunSummary()
        for schedule_id in due_ids:
            try:
                created, skipped = await self._process(schedule_id)
            except Exception:
                await self.session.rollback()
                logger.exception("schedule_processing_failed", schedule_id=str(schedule_id))
                continue
            summary.schedules_processed += 1
            summary.jobs_created += created
            summary.occurrences_skipped += skipped
        record_scheduler_duration(time.perf_counter() - started)
        return summary

    async def _process(self, schedule_id: uuid.UUID) -> tuple[int, int]:
        now = await database_now(self.session)
        schedule = await self.session.scalar(
            select(Schedule)
            .where(
                Schedule.id == schedule_id,
                Schedule.enabled.is_(True),
                Schedule.archived_at.is_(None),
                Schedule.next_run_at <= now,
            )
            .with_for_update(skip_locked=True)
        )
        if schedule is None:
            await self.session.commit()
            return 0, 0

        if schedule.ends_at is not None and schedule.next_run_at > schedule.ends_at:
            schedule.enabled = False
            await self.session.commit()
            return 0, 0

        queue = await self.session.scalar(
            select(Queue).where(Queue.id == schedule.queue_id).with_for_update(read=True)
        )
        if queue is None:
            await self.session.rollback()
            raise RuntimeError(f"Schedule {schedule.id} references a missing queue.")

        occurrences: list[datetime] = []
        cursor = schedule.next_run_at
        while len(occurrences) < schedule.catch_up_limit + 1:
            if schedule.ends_at is not None and cursor > schedule.ends_at:
                break
            occurrences.append(cursor)
            cursor = next_occurrence(schedule, cursor)

        due = [occurrence for occurrence in occurrences if occurrence <= now]
        if not due:
            await self.session.commit()
            return 0, 0

        misfired = (now - due[0]).total_seconds() > settings.schedule_misfire_grace_seconds
        created = 0
        skipped = 0
        limit = schedule.catch_up_limit

        if not misfired or schedule.misfire_policy is MisfirePolicy.CATCH_UP:
            for occurrence in due[:limit]:
                await self._create_job(schedule, queue, occurrence, now)
                created += 1
            if len(due) > limit:
                self._record_skipped(
                    schedule,
                    due[limit],
                    missed_count=len(due) - limit,
                    misfired=misfired,
                )
                skipped += len(due) - limit
        elif schedule.misfire_policy is MisfirePolicy.RUN_ONCE:
            await self._create_job(
                schedule,
                queue,
                due[-1],
                now,
                misfired=True,
                missed_count=len(due),
                run_now=True,
            )
            created += 1
        else:  # SKIP
            self._record_skipped(
                schedule,
                due[-1],
                missed_count=len(due),
                misfired=True,
            )
            skipped += len(due)

        schedule.last_run_at = due[-1]
        schedule.next_run_at = next_after_now(schedule, now)
        schedule.execution_count += created
        await self.session.commit()
        return created, skipped

    async def _create_job(
        self,
        schedule: Schedule,
        queue: Queue,
        occurrence: datetime,
        now: datetime,
        *,
        misfired: bool = False,
        missed_count: int = 0,
        run_now: bool = False,
    ) -> Job:
        metadata = dict(schedule.job_metadata or {})
        metadata.update(
            {
                "schedule_id": str(schedule.id),
                "schedule_name": schedule.name,
                "occurrence_at": occurrence.isoformat(),
            }
        )
        data = JobCreate(
            name=f"{schedule.name} [{occurrence.isoformat()}]"[:255],
            task_type=schedule.task_type,
            queue_id=schedule.queue_id,
            payload=schedule.payload,
            metadata=metadata,
            priority=schedule.priority,
            scheduled_at=None if run_now else occurrence,
            timeout_seconds=schedule.timeout_seconds,
            retry_policy=(
                RetryPolicy.model_validate(schedule.retry_policy)
                if schedule.retry_policy is not None
                else None
            ),
        )
        job = build_job(data, queue)
        self.session.add(job)
        await self.session.flush()
        apply_transition(job, JobStatus.QUEUED, at=now)
        self.session.add(
            ScheduleExecution(
                schedule_id=schedule.id,
                occurrence_at=occurrence,
                job_id=job.id,
                status=ScheduleExecutionStatus.CREATED,
                misfired=misfired,
                missed_count=missed_count,
            )
        )
        await emit_webhook(
            self.session,
            "schedule.executed",
            {
                "schedule_id": str(schedule.id),
                "schedule_name": schedule.name,
                "occurrence_at": occurrence.isoformat(),
                "job_id": str(job.id),
                "misfired": misfired,
            },
            owner_id=schedule.owner_id,
        )
        record_schedule_occurrence("CREATED")
        return job

    def _record_skipped(
        self,
        schedule: Schedule,
        occurrence: datetime,
        *,
        missed_count: int,
        misfired: bool,
    ) -> None:
        self.session.add(
            ScheduleExecution(
                schedule_id=schedule.id,
                occurrence_at=occurrence,
                job_id=None,
                status=ScheduleExecutionStatus.SKIPPED,
                misfired=misfired,
                missed_count=missed_count,
            )
        )
        record_schedule_occurrence("SKIPPED")


class SchedulerService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def activate_due_jobs(self, *, limit: int = 200) -> int:
        now = await database_now(self.session)
        jobs = list(
            (
                await self.session.scalars(
                    select(Job)
                    .where(
                        Job.status == JobStatus.PENDING,
                        Job.dependency_state.in_([DependencyState.NONE, DependencyState.SATISFIED]),
                        or_(Job.scheduled_at.is_(None), Job.scheduled_at <= now),
                    )
                    .order_by(
                        Job.priority.desc(),
                        Job.scheduled_at.asc().nulls_first(),
                        Job.created_at.asc(),
                        Job.id.asc(),
                    )
                    .limit(limit)
                    .with_for_update(skip_locked=True)
                )
            ).all()
        )
        for job in jobs:
            apply_transition(job, JobStatus.QUEUED, at=now)
        await self.session.commit()
        return len(jobs)
