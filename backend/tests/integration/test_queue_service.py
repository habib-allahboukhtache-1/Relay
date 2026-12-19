import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from relay.schemas.jobs import JobCreate
from relay.schemas.queues import QueueCreate, QueueUpdate
from relay.services.errors import NotFoundError, QueueNameConflictError
from relay.services.jobs import JobService
from relay.services.queues import QueueService
from tests.integration.support import job_payload, queue_payload, requires_database

pytestmark = requires_database


async def test_create_and_get_queue(session: AsyncSession) -> None:
    service = QueueService(session)

    created = await service.create(QueueCreate(**queue_payload()))
    fetched = await service.get(created.id)

    assert fetched.id == created.id
    assert fetched.name == "email"
    assert fetched.is_active is True
    assert fetched.default_priority == 10


async def test_duplicate_queue_name_is_a_conflict(session: AsyncSession) -> None:
    service = QueueService(session)
    await service.create(QueueCreate(**queue_payload()))

    with pytest.raises(QueueNameConflictError):
        await service.create(QueueCreate(**queue_payload()))


async def test_missing_queue_is_not_found(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await QueueService(session).get(uuid.uuid4())


async def test_list_queues_is_paginated_and_ordered(session: AsyncSession) -> None:
    service = QueueService(session)
    for name in ("beta", "alpha", "gamma"):
        await service.create(QueueCreate(**queue_payload(name)))

    page, total = await service.list_queues(limit=2, offset=0)

    assert total == 3
    assert [queue.name for queue in page] == ["alpha", "beta"]


async def test_update_queue_configuration(session: AsyncSession) -> None:
    service = QueueService(session)
    queue = await service.create(QueueCreate(**queue_payload()))

    updated = await service.update(
        queue.id,
        QueueUpdate(name="email-transactional", description=None, default_priority=42),
    )

    assert updated.name == "email-transactional"
    assert updated.description is None
    assert updated.default_priority == 42


async def test_update_to_existing_name_is_a_conflict(session: AsyncSession) -> None:
    service = QueueService(session)
    await service.create(QueueCreate(**queue_payload("first")))
    second = await service.create(QueueCreate(**queue_payload("second")))

    with pytest.raises(QueueNameConflictError):
        await service.update(second.id, QueueUpdate(name="first"))


async def test_queue_can_be_deactivated_and_reactivated(session: AsyncSession) -> None:
    service = QueueService(session)
    queue = await service.create(QueueCreate(**queue_payload()))

    inactive = await service.set_active(queue.id, active=False)
    assert inactive.is_active is False

    active = await service.set_active(queue.id, active=True)
    assert active.is_active is True


async def test_queue_stats_count_every_status(session: AsyncSession) -> None:
    queue_service = QueueService(session)
    job_service = JobService(session)
    queue = await queue_service.create(QueueCreate(**queue_payload()))
    first = await job_service.submit(JobCreate(**job_payload(str(queue.id))))
    await job_service.submit(JobCreate(**job_payload(str(queue.id))))
    await job_service.cancel(first.id)

    stats = await queue_service.stats(queue.id)

    assert stats.total_jobs == 2
    assert stats.counts["QUEUED"] == 1
    assert stats.counts["CANCELLED"] == 1
    assert stats.counts["FAILED"] == 0


async def test_queue_job_listing_is_scoped(session: AsyncSession) -> None:
    queue_service = QueueService(session)
    job_service = JobService(session)
    email = await queue_service.create(QueueCreate(**queue_payload("email")))
    reports = await queue_service.create(QueueCreate(**queue_payload("reports")))
    await job_service.submit(JobCreate(**job_payload(str(email.id))))
    await job_service.submit(JobCreate(**job_payload(str(reports.id))))

    jobs, total = await queue_service.list_jobs(email.id)

    assert total == 1
    assert jobs[0].queue_id == email.id


async def test_all_queue_stats_in_one_query(session: AsyncSession) -> None:
    service = QueueService(session)
    first = await service.create(QueueCreate(**queue_payload("first")))
    await service.create(QueueCreate(**queue_payload("second")))
    await JobService(session).submit(JobCreate(**job_payload(str(first.id))))

    stats = await service.all_stats()

    by_name = {item.name: item for item in stats}
    assert len(stats) == 2
    assert by_name["first"].counts["QUEUED"] == 1
    assert by_name["second"].total_jobs == 0


async def test_queue_name_cache_is_invalidated_on_rename(session: AsyncSession) -> None:
    from relay.services.queue_names import queue_name

    queue = await QueueService(session).create(QueueCreate(**queue_payload()))
    assert await queue_name(session, queue.id) == "email"

    await QueueService(session).update(queue.id, QueueUpdate(name="renamed"))

    assert await queue_name(session, queue.id) == "renamed"
