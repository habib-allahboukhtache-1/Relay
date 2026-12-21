import uuid

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from relay.domain.retry import DEFAULT_RETRY_POLICY
from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.models.queue import Queue
from relay.schemas.jobs import JobOrder
from relay.schemas.queues import QueueCreate, QueueStats, QueueUpdate
from relay.services.errors import NotFoundError, QueueNameConflictError
from relay.services.jobs import JobService


class QueueService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, data: QueueCreate, *, owner_id: uuid.UUID | None = None) -> Queue:
        queue = Queue(
            owner_id=owner_id,
            name=data.name,
            description=data.description,
            default_priority=data.default_priority,
            default_timeout_seconds=data.default_timeout_seconds,
            default_retry_policy=(data.default_retry_policy or DEFAULT_RETRY_POLICY).model_dump(
                mode="json"
            ),
        )
        self.session.add(queue)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise QueueNameConflictError(f"Queue '{data.name}' already exists.") from exc
        await self.session.refresh(queue)
        return queue

    async def get(self, queue_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> Queue:
        queue = await self.session.get(Queue, queue_id)
        if queue is None or (owner_id is not None and queue.owner_id != owner_id):
            raise NotFoundError(f"Queue {queue_id} was not found.")
        return queue

    async def list_queues(
        self,
        *,
        search: str | None = None,
        is_active: bool | None = None,
        limit: int = 20,
        offset: int = 0,
        owner_id: uuid.UUID | None = None,
    ) -> tuple[list[Queue], int]:
        conditions: list[ColumnElement[bool]] = []
        if owner_id is not None:
            conditions.append(Queue.owner_id == owner_id)
        if search:
            conditions.append(Queue.name.ilike(f"%{search}%"))
        if is_active is not None:
            conditions.append(Queue.is_active == is_active)
        total = await self.session.scalar(
            select(func.count()).select_from(Queue).where(*conditions)
        )
        items = list(
            (
                await self.session.scalars(
                    select(Queue)
                    .where(*conditions)
                    .order_by(Queue.name.asc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return items, total or 0

    async def update(
        self, queue_id: uuid.UUID, data: QueueUpdate, *, owner_id: uuid.UUID | None = None
    ) -> Queue:
        queue = await self.session.get(Queue, queue_id, with_for_update=True)
        if queue is None or (owner_id is not None and queue.owner_id != owner_id):
            raise NotFoundError(f"Queue {queue_id} was not found.")

        changes = data.model_dump(exclude_unset=True, mode="json")
        for field, value in changes.items():
            setattr(queue, field, value)

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise QueueNameConflictError("A queue with that name already exists.") from exc
        if "name" in changes:
            from relay.services.queue_names import invalidate_queue_name

            invalidate_queue_name(queue.id)
        await self.session.refresh(queue)
        return queue

    async def set_active(
        self, queue_id: uuid.UUID, *, active: bool, owner_id: uuid.UUID | None = None
    ) -> Queue:
        queue = await self.session.get(Queue, queue_id, with_for_update=True)
        if queue is None or (owner_id is not None and queue.owner_id != owner_id):
            raise NotFoundError(f"Queue {queue_id} was not found.")
        queue.is_active = active
        await self.session.commit()
        await self.session.refresh(queue)
        return queue

    async def stats(self, queue_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> QueueStats:
        queue = await self.get(queue_id, owner_id=owner_id)
        rows = (
            await self.session.execute(
                select(Job.status, func.count())
                .where(Job.queue_id == queue_id)
                .group_by(Job.status)
            )
        ).all()
        counts = {status: 0 for status in JobStatus}
        for status, count in rows:
            counts[status] = count
        return QueueStats(
            queue_id=queue.id,
            name=queue.name,
            is_active=queue.is_active,
            total_jobs=sum(counts.values()),
            counts=counts,
        )

    async def all_stats(self, *, owner_id: uuid.UUID | None = None) -> list[QueueStats]:
        statement = select(Queue).order_by(Queue.name)
        if owner_id is not None:
            statement = statement.where(Queue.owner_id == owner_id)
        queues = list((await self.session.scalars(statement)).all())
        rows = (
            await self.session.execute(
                select(Job.queue_id, Job.status, func.count()).group_by(Job.queue_id, Job.status)
            )
        ).all()
        counts_by_queue: dict[uuid.UUID, dict[JobStatus, int]] = {}
        for queue_id, status, count in rows:
            counts_by_queue.setdefault(queue_id, {})[status] = count
        results = []
        for queue in queues:
            counts = {status: 0 for status in JobStatus}
            counts.update(counts_by_queue.get(queue.id, {}))
            results.append(
                QueueStats(
                    queue_id=queue.id,
                    name=queue.name,
                    is_active=queue.is_active,
                    total_jobs=sum(counts.values()),
                    counts=counts,
                )
            )
        return results

    async def list_jobs(
        self,
        queue_id: uuid.UUID,
        *,
        status: JobStatus | None = None,
        priority: int | None = None,
        search: str | None = None,
        limit: int = 20,
        offset: int = 0,
        order: JobOrder = JobOrder.PRIORITY,
        owner_id: uuid.UUID | None = None,
    ) -> tuple[list[Job], int]:
        await self.get(queue_id, owner_id=owner_id)
        return await JobService(self.session).list_jobs(
            status=status,
            queue_id=queue_id,
            priority=priority,
            search=search,
            limit=limit,
            offset=offset,
            order=order,
        )
