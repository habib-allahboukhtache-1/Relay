import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, func, insert, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from relay.core.config import settings
from relay.core.security import generate_worker_token, hash_worker_token
from relay.models.assignment import JobAssignment
from relay.models.assignment_status import AssignmentStatus
from relay.models.job import Job
from relay.models.queue import Queue
from relay.models.worker import Worker, worker_queue_subscriptions
from relay.models.worker_status import WorkerStatus
from relay.observability.metrics import record_worker_registration
from relay.schemas.workers import WorkerHeartbeat, WorkerRegister
from relay.services.clock import database_now
from relay.services.errors import (
    AssignmentNotActiveError,
    AssignmentNotFoundError,
    AssignmentOwnershipError,
    InvalidWorkerTransitionError,
    NotFoundError,
    WorkerAuthenticationError,
    WorkerHasActiveJobsError,
    WorkerNameConflictError,
    WorkerOfflineError,
)
from relay.services.webhooks import emit_webhook
from relay.services.worker_state import apply_worker_status


@dataclass(frozen=True)
class WorkerReapSummary:
    workers_marked_unhealthy: int = 0
    workers_marked_offline: int = 0


class WorkerService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def register(
        self, data: WorkerRegister, *, owner_id: uuid.UUID | None = None
    ) -> tuple[Worker, str]:
        queue_statement = select(Queue).where(Queue.name.in_(data.supported_queues))
        if owner_id is not None:
            queue_statement = queue_statement.where(Queue.owner_id == owner_id)
        queues = list(
            (await self.session.scalars(queue_statement.order_by(Queue.name))).all()
        )
        missing = sorted(set(data.supported_queues) - {queue.name for queue in queues})
        if missing:
            raise NotFoundError(f"Queues not found: {', '.join(missing)}.")

        now = await database_now(self.session)
        token = generate_worker_token()
        existing_statement = select(Worker).where(Worker.name == data.name)
        if owner_id is not None:
            existing_statement = existing_statement.where(Worker.owner_id == owner_id)
        existing = await self.session.scalar(existing_statement.with_for_update())

        if existing is not None:
            if existing.status is not WorkerStatus.OFFLINE:
                raise WorkerNameConflictError(
                    f"Worker '{data.name}' is already registered as {existing.status.value}."
                )
            active_assignments = await self.session.scalar(
                select(func.count())
                .select_from(JobAssignment)
                .where(
                    JobAssignment.worker_id == existing.id,
                    JobAssignment.status == AssignmentStatus.ACTIVE,
                )
            )
            if existing.active_jobs > 0 or active_assignments:
                raise WorkerNameConflictError(
                    f"Worker '{data.name}' still owns active assignments."
                )
            apply_worker_status(existing, WorkerStatus.ONLINE, at=now)
            existing.hostname = data.hostname
            existing.version = data.version
            existing.max_concurrency = data.max_concurrency
            existing.worker_metadata = data.metadata
            existing.token_hash = hash_worker_token(token)
            existing.draining_requested = False
            existing.registered_at = now
            existing.last_heartbeat_at = now
            existing.last_activity_at = now
            existing.deregistered_at = None
            worker = existing
        else:
            worker = Worker(
                owner_id=owner_id,
                name=data.name,
                hostname=data.hostname,
                version=data.version,
                status=WorkerStatus.STARTING,
                token_hash=hash_worker_token(token),
                max_concurrency=data.max_concurrency,
                active_jobs=0,
                worker_metadata=data.metadata,
                draining_requested=False,
                registered_at=now,
                last_heartbeat_at=now,
                last_activity_at=now,
            )
            self.session.add(worker)
            try:
                await self.session.flush()
            except IntegrityError as exc:
                await self.session.rollback()
                raise WorkerNameConflictError(
                    f"Worker '{data.name}' could not be registered because its identity is in use."
                ) from exc
            apply_worker_status(worker, WorkerStatus.ONLINE, at=now)

        await self.session.execute(
            delete(worker_queue_subscriptions).where(
                worker_queue_subscriptions.c.worker_id == worker.id
            )
        )
        await self.session.execute(
            insert(worker_queue_subscriptions),
            [{"worker_id": worker.id, "queue_id": queue.id} for queue in queues],
        )

        try:
            await emit_webhook(
                self.session,
                "worker.online",
                {
                    "worker_id": str(worker.id),
                    "worker_name": worker.name,
                    "max_concurrency": worker.max_concurrency,
                    "supported_queues": data.supported_queues,
                },
                owner_id=worker.owner_id,
            )
            record_worker_registration()
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise WorkerNameConflictError(
                f"Worker '{data.name}' could not be registered because its identity is in use."
            ) from exc
        await self.session.refresh(worker)
        return worker, token

    async def authenticate(self, token: str) -> Worker:
        worker = await self.session.scalar(
            select(Worker).where(Worker.token_hash == hash_worker_token(token))
        )
        if worker is None:
            raise WorkerAuthenticationError("The worker token is invalid.")
        if worker.status is WorkerStatus.OFFLINE:
            raise WorkerOfflineError()
        return worker

    async def heartbeat(
        self, worker_id: uuid.UUID, data: WorkerHeartbeat
    ) -> tuple[Worker, datetime, datetime, list[uuid.UUID]]:
        worker = await self._lock(worker_id)
        if worker.status is WorkerStatus.OFFLINE:
            raise WorkerOfflineError()

        now = await database_now(self.session)
        lease_expires_at = now + timedelta(seconds=settings.assignment_lease_seconds)

        if data.active_assignment_ids is None:
            assignment_ids = set(
                (
                    await self.session.scalars(
                        select(JobAssignment.id)
                        .where(
                            JobAssignment.worker_id == worker.id,
                            JobAssignment.status == AssignmentStatus.ACTIVE,
                        )
                        .with_for_update()
                    )
                ).all()
            )
        else:
            requested = set(data.active_assignment_ids)
            assignments = (
                list(
                    (
                        await self.session.scalars(
                            select(JobAssignment)
                            .where(JobAssignment.id.in_(requested))
                            .with_for_update()
                        )
                    ).all()
                )
                if requested
                else []
            )
            if len(assignments) != len(requested):
                raise AssignmentNotFoundError("One or more assignments were not found.")
            for assignment in assignments:
                if assignment.worker_id != worker.id:
                    raise AssignmentOwnershipError(assignment.id)
                if assignment.status is not AssignmentStatus.ACTIVE:
                    raise AssignmentNotActiveError(assignment.id, assignment.status.value)
            assignment_ids = requested

        if assignment_ids:
            await self.session.execute(
                update(JobAssignment)
                .where(JobAssignment.id.in_(assignment_ids))
                .values(lease_expires_at=lease_expires_at, updated_at=now)
            )

        worker.last_heartbeat_at = now
        worker.last_activity_at = now
        self._refresh_worker_status(worker, at=now, allow_revive=True)

        cancelled_assignment_ids = list(
            (
                await self.session.scalars(
                    select(JobAssignment.id)
                    .join(Job, Job.id == JobAssignment.job_id)
                    .where(
                        JobAssignment.worker_id == worker.id,
                        JobAssignment.status == AssignmentStatus.ACTIVE,
                        Job.cancel_requested_at.is_not(None),
                    )
                )
            ).all()
        )

        await self.session.commit()
        await self.session.refresh(worker)
        return worker, now, lease_expires_at, cancelled_assignment_ids

    async def request_drain(self, worker_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> Worker:
        worker = await self._lock(worker_id, with_queues=True, owner_id=owner_id)
        now = await database_now(self.session)
        if worker.status is WorkerStatus.OFFLINE:
            raise InvalidWorkerTransitionError(
                worker.id, worker.status.value, WorkerStatus.DRAINING.value
            )
        if worker.status is not WorkerStatus.DRAINING:
            apply_worker_status(worker, WorkerStatus.DRAINING, at=now)
        worker.draining_requested = True
        await self.session.commit()
        await self.session.refresh(worker)
        return worker

    async def resume(self, worker_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> Worker:
        worker = await self._lock(worker_id, with_queues=True, owner_id=owner_id)
        now = await database_now(self.session)
        if worker.status is not WorkerStatus.DRAINING:
            raise InvalidWorkerTransitionError(
                worker.id, worker.status.value, WorkerStatus.ONLINE.value
            )
        target = (
            WorkerStatus.BUSY
            if worker.active_jobs >= worker.max_concurrency
            else WorkerStatus.ONLINE
        )
        apply_worker_status(worker, target, at=now)
        worker.draining_requested = False
        await self.session.commit()
        await self.session.refresh(worker)
        return worker

    async def deregister(self, worker_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> Worker:
        worker = await self._lock(worker_id, with_queues=True, owner_id=owner_id)
        now = await database_now(self.session)

        if worker.active_jobs > 0:
            if worker.status is not WorkerStatus.DRAINING:
                apply_worker_status(worker, WorkerStatus.DRAINING, at=now)
            worker.draining_requested = True
            await self.session.commit()
            raise WorkerHasActiveJobsError(
                "The worker still has active assignments. Drain them before deregistering."
            )

        if worker.status is not WorkerStatus.OFFLINE:
            apply_worker_status(worker, WorkerStatus.OFFLINE, at=now)
        worker.draining_requested = False
        worker.deregistered_at = now
        await emit_webhook(
            self.session,
            "worker.offline",
            {"worker_id": str(worker.id), "worker_name": worker.name},
            owner_id=worker.owner_id,
        )
        await self.session.commit()
        await self.session.refresh(worker)
        return worker

    async def get(self, worker_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> Worker:
        worker = await self.session.scalar(
            select(Worker).options(selectinload(Worker.subscriptions)).where(Worker.id == worker_id)
        )
        if worker is None or (owner_id is not None and worker.owner_id != owner_id):
            raise NotFoundError(f"Worker {worker_id} was not found.")
        return worker

    async def list_workers(
        self,
        *,
        status: WorkerStatus | None = None,
        search: str | None = None,
        limit: int = 20,
        offset: int = 0,
        owner_id: uuid.UUID | None = None,
    ) -> tuple[list[Worker], int]:
        conditions = []
        if owner_id is not None:
            conditions.append(Worker.owner_id == owner_id)
        if status is not None:
            conditions.append(Worker.status == status)
        if search:
            conditions.append(
                or_(
                    Worker.name.ilike(f"%{search}%"),
                    Worker.hostname.ilike(f"%{search}%"),
                )
            )
        total = await self.session.scalar(
            select(func.count()).select_from(Worker).where(*conditions)
        )
        workers = list(
            (
                await self.session.scalars(
                    select(Worker)
                    .options(selectinload(Worker.subscriptions))
                    .where(*conditions)
                    .order_by(Worker.name.asc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return workers, total or 0

    async def reap_workers(self) -> WorkerReapSummary:
        now = await database_now(self.session)
        unhealthy_cutoff = now - timedelta(seconds=settings.worker_unhealthy_after_seconds)
        offline_cutoff = now - timedelta(seconds=settings.worker_offline_after_seconds)

        workers = list(
            (
                await self.session.scalars(
                    select(Worker)
                    .where(
                        Worker.status.in_(
                            [
                                WorkerStatus.ONLINE,
                                WorkerStatus.BUSY,
                                WorkerStatus.DRAINING,
                                WorkerStatus.UNHEALTHY,
                            ]
                        ),
                        Worker.last_heartbeat_at.is_not(None),
                        Worker.last_heartbeat_at < unhealthy_cutoff,
                    )
                    .order_by(Worker.last_heartbeat_at.asc())
                    .limit(100)
                    .with_for_update(skip_locked=True)
                )
            ).all()
        )

        unhealthy = 0
        offline = 0
        for worker in workers:
            if worker.status is not WorkerStatus.UNHEALTHY:
                apply_worker_status(worker, WorkerStatus.UNHEALTHY, at=now)
                unhealthy += 1
            assert worker.last_heartbeat_at is not None
            if worker.last_heartbeat_at < offline_cutoff:
                apply_worker_status(worker, WorkerStatus.OFFLINE, at=now)
                worker.deregistered_at = now
                await emit_webhook(
                    self.session,
                    "worker.offline",
                    {"worker_id": str(worker.id), "worker_name": worker.name},
                    owner_id=worker.owner_id,
                )
                offline += 1
        await self.session.commit()

        return WorkerReapSummary(
            workers_marked_unhealthy=unhealthy,
            workers_marked_offline=offline,
        )

    async def _lock(
        self, worker_id: uuid.UUID, *, with_queues: bool = False, owner_id: uuid.UUID | None = None
    ) -> Worker:
        statement = select(Worker).where(Worker.id == worker_id)
        if with_queues:
            statement = statement.options(selectinload(Worker.subscriptions))
        worker = await self.session.scalar(statement.with_for_update())
        if worker is None or (owner_id is not None and worker.owner_id != owner_id):
            raise NotFoundError(f"Worker {worker_id} was not found.")
        return worker

    def _refresh_worker_status(self, worker: Worker, *, at: datetime, allow_revive: bool) -> None:
        if worker.status in {
            WorkerStatus.OFFLINE,
            WorkerStatus.DRAINING,
            WorkerStatus.STARTING,
        }:
            return

        desired = (
            WorkerStatus.BUSY
            if worker.active_jobs >= worker.max_concurrency
            else WorkerStatus.ONLINE
        )
        if worker.status is WorkerStatus.UNHEALTHY:
            if allow_revive:
                apply_worker_status(worker, desired, at=at)
            return
        if worker.status is not desired:
            apply_worker_status(worker, desired, at=at)
