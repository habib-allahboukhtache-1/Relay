from sqlalchemy.ext.asyncio import AsyncSession

from relay.schemas.jobs import JobCreate, JobOrder
from relay.schemas.queues import QueueCreate
from relay.services.jobs import JobService
from relay.services.queues import QueueService
from tests.integration.support import job_payload, queue_payload, requires_database

pytestmark = requires_database


async def test_priority_descending_then_fifo(session: AsyncSession) -> None:
    queue_service = QueueService(session)
    job_service = JobService(session)
    queue = await queue_service.create(QueueCreate(**queue_payload()))

    low_first = await job_service.submit(
        JobCreate(**job_payload(str(queue.id), name="low-first", priority=5))
    )
    high = await job_service.submit(
        JobCreate(**job_payload(str(queue.id), name="high", priority=90))
    )
    low_second = await job_service.submit(
        JobCreate(**job_payload(str(queue.id), name="low-second", priority=5))
    )
    medium = await job_service.submit(
        JobCreate(**job_payload(str(queue.id), name="medium", priority=50))
    )

    jobs, total = await job_service.list_jobs(order=JobOrder.PRIORITY)

    assert total == 4
    assert [job.id for job in jobs] == [high.id, medium.id, low_first.id, low_second.id]


async def test_priority_ordering_is_deterministic_across_calls(session: AsyncSession) -> None:
    queue = await QueueService(session).create(QueueCreate(**queue_payload()))
    service = JobService(session)
    for index, priority in enumerate([3, 1, 3, 2]):
        await service.submit(
            JobCreate(**job_payload(str(queue.id), name=f"job-{index}", priority=priority))
        )

    first, _ = await service.list_jobs(order=JobOrder.PRIORITY)
    second, _ = await service.list_jobs(order=JobOrder.PRIORITY)

    assert [job.id for job in first] == [job.id for job in second]
