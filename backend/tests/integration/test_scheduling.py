import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.db.session import AsyncSessionLocal
from relay.domain.scheduling import next_cron_occurrence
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
from relay.schemas.jobs import JobCreate
from relay.schemas.queues import QueueCreate
from relay.schemas.schedules import ScheduleCreate
from relay.services.jobs import JobService
from relay.services.queues import QueueService
from relay.services.scheduling import SchedulerService, ScheduleRunner, ScheduleService
from tests.integration.support import queue_payload, requires_database

pytestmark = requires_database


async def make_queue(session: AsyncSession) -> Queue:
    return await QueueService(session).create(QueueCreate(**queue_payload()))


async def make_schedule(session: AsyncSession, **overrides) -> Schedule:
    queue = await make_queue(session)
    values = {
        "name": f"schedule-{uuid.uuid4().hex[:8]}",
        "queue_id": queue.id,
        "task_type": "examples.echo",
        "payload": {"tick": True},
        "kind": ScheduleKind.INTERVAL,
        "interval_seconds": 60,
    }
    values.update(overrides)
    return await ScheduleService(session).create(ScheduleCreate(**values))


def test_cron_handles_spring_forward_gap() -> None:
    occurrence = next_cron_occurrence(
        "30 2 * * *",
        "America/New_York",
        datetime(2026, 3, 8, 6, 0, tzinfo=UTC),
    )

    assert occurrence == datetime(2026, 3, 8, 7, 0, tzinfo=UTC)


def test_cron_does_not_duplicate_ambiguous_fall_back_hour() -> None:
    first = next_cron_occurrence(
        "30 1 * * *",
        "America/New_York",
        datetime(2026, 11, 1, 4, 0, tzinfo=UTC),
    )
    second = next_cron_occurrence("30 1 * * *", "America/New_York", first)

    assert first == datetime(2026, 11, 1, 5, 30, tzinfo=UTC)
    assert second == datetime(2026, 11, 2, 6, 30, tzinfo=UTC)


def test_invalid_cron_and_timezone_are_rejected() -> None:
    base = {
        "name": "bad",
        "queue_id": uuid.uuid4(),
        "task_type": "examples.echo",
        "kind": "CRON",
    }
    with pytest.raises(ValidationError):
        ScheduleCreate(**base, cron_expression="not cron")
    with pytest.raises(ValidationError):
        ScheduleCreate(**base, cron_expression="* * * * *", timezone="Mars/Olympus")


async def test_delayed_job_is_not_claimed_before_due(session: AsyncSession) -> None:
    queue = await make_queue(session)
    job = await JobService(session).submit(
        JobCreate(
            name="delayed",
            task_type="examples.echo",
            queue_id=queue.id,
            scheduled_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )
    assert job.status is JobStatus.PENDING
    assert await SchedulerService(session).activate_due_jobs() == 0

    job.scheduled_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()
    assert await SchedulerService(session).activate_due_jobs() == 1
    await session.refresh(job)
    assert job.status is JobStatus.QUEUED


async def test_interval_schedule_generates_ordinary_job(session: AsyncSession) -> None:
    schedule = await make_schedule(session)
    schedule.next_run_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()

    summary = await ScheduleRunner(session).run_due()

    await session.refresh(schedule)
    jobs = list((await session.scalars(select(Job))).all())
    history = list((await session.scalars(select(ScheduleExecution))).all())
    assert summary.jobs_created == 1
    assert len(jobs) == 1 and jobs[0].status is JobStatus.QUEUED
    assert jobs[0].task_type == "examples.echo"
    assert history[0].status is ScheduleExecutionStatus.CREATED
    assert history[0].job_id == jobs[0].id
    assert schedule.next_run_at > datetime.now(UTC)


@pytest.mark.parametrize(
    ("policy", "expected_jobs", "expected_skips"),
    [
        (MisfirePolicy.SKIP, 0, 1),
        (MisfirePolicy.RUN_ONCE, 1, 0),
        (MisfirePolicy.CATCH_UP, 2, 1),
    ],
)
async def test_misfire_policies(
    session: AsyncSession,
    policy: MisfirePolicy,
    expected_jobs: int,
    expected_skips: int,
) -> None:
    schedule = await make_schedule(session, misfire_policy=policy, catch_up_limit=2)
    schedule.next_run_at = datetime.now(UTC) - timedelta(minutes=5)
    await session.commit()

    await ScheduleRunner(session).run_due()

    jobs = list((await session.scalars(select(Job))).all())
    history = list((await session.scalars(select(ScheduleExecution))).all())
    assert len(jobs) == expected_jobs
    assert sum(item.status is ScheduleExecutionStatus.SKIPPED for item in history) == expected_skips


async def test_long_outage_is_bounded(session: AsyncSession) -> None:
    schedule = await make_schedule(session, misfire_policy=MisfirePolicy.CATCH_UP, catch_up_limit=3)
    schedule.next_run_at = datetime.now(UTC) - timedelta(days=365)
    await session.commit()

    summary = await ScheduleRunner(session).run_due()

    assert summary.jobs_created <= 3


async def test_multiple_runner_sessions_create_one_occurrence(
    session: AsyncSession,
) -> None:
    schedule = await make_schedule(session)
    schedule.next_run_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()
    schedule_id = schedule.id

    async def run_once() -> int:
        async with AsyncSessionLocal() as own:
            summary = await ScheduleRunner(own).run_due()
            return summary.jobs_created

    first, second = await asyncio.gather(run_once(), run_once())

    jobs = list((await session.scalars(select(Job))).all())
    assert first + second == 1
    assert len(jobs) == 1
    schedule = await session.get(Schedule, schedule_id)
    assert schedule is not None


async def test_schedule_update_and_history_survive(session: AsyncSession) -> None:
    schedule = await make_schedule(session)
    schedule.next_run_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()
    await ScheduleRunner(session).run_due()
    await session.refresh(schedule)

    from relay.schemas.schedules import ScheduleUpdate

    updated = await ScheduleService(session).update(
        schedule.id, ScheduleUpdate(name="renamed", interval_seconds=120)
    )
    history, total = await ScheduleService(session).history(schedule.id)

    assert updated.name == "renamed"
    assert updated.interval_seconds == 120
    assert total == 1
    assert history[0].job_id is not None
