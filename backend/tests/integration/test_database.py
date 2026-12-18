import uuid

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.job import Job
from relay.models.queue import Queue
from tests.integration.support import requires_database

pytestmark = requires_database


async def make_queue(session: AsyncSession) -> Queue:
    queue = Queue(name=f"queue-{uuid.uuid4().hex[:8]}")
    session.add(queue)
    await session.flush()
    return queue


async def test_queue_default_priority_constraint(session: AsyncSession) -> None:
    session.add(Queue(name="invalid-priority", default_priority=101))

    with pytest.raises(IntegrityError):
        await session.flush()
    await session.rollback()


async def test_job_priority_constraint(session: AsyncSession) -> None:
    queue = await make_queue(session)
    session.add(Job(name="bad", task_type="test.task", queue_id=queue.id, priority=101, payload={}))

    with pytest.raises(IntegrityError):
        await session.flush()
    await session.rollback()


async def test_job_requires_existing_queue(session: AsyncSession) -> None:
    session.add(
        Job(
            name="orphan",
            task_type="test.task",
            queue_id=uuid.uuid4(),
            priority=0,
            payload={},
        )
    )

    with pytest.raises(IntegrityError):
        await session.flush()
    await session.rollback()


async def test_job_status_check_constraint(session: AsyncSession) -> None:
    queue = await make_queue(session)
    job = Job(name="valid", task_type="test.task", queue_id=queue.id, priority=0, payload={})
    session.add(job)
    await session.flush()

    with pytest.raises(IntegrityError):
        await session.execute(
            text("UPDATE jobs SET status = 'BROKEN' WHERE id = :job_id"),
            {"job_id": job.id},
        )
    await session.rollback()


async def test_job_persists_with_json_fields(session: AsyncSession) -> None:
    queue = await make_queue(session)
    job = Job(
        name="persisted",
        task_type="test.task",
        queue_id=queue.id,
        priority=3,
        payload={"nested": {"value": [1, True, None]}},
        job_metadata={"origin": "test"},
    )
    session.add(job)
    await session.commit()

    stored = await session.get(Job, job.id)

    assert stored is not None
    assert stored.payload == {"nested": {"value": [1, True, None]}}
    assert stored.job_metadata == {"origin": "test"}
    assert stored.created_at is not None


async def test_database_is_at_migration_head(session: AsyncSession) -> None:
    head = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
    current = await session.scalar(text("SELECT version_num FROM alembic_version"))

    assert current == head
