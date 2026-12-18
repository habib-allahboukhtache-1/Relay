import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.dead_letter import DeadLetterEntry
from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.services.clock import database_now
from relay.services.errors import (
    ConflictError,
    DeadLetterNotFoundError,
    DeadLetterStateConflictError,
)


class DeadLetterService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_entries(
        self,
        *,
        reason: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[DeadLetterEntry], int]:
        conditions = []
        if reason:
            conditions.append(DeadLetterEntry.reason == reason)
        total = await self.session.scalar(
            select(func.count()).select_from(DeadLetterEntry).where(*conditions)
        )
        entries = list(
            (
                await self.session.scalars(
                    select(DeadLetterEntry)
                    .where(*conditions)
                    .order_by(DeadLetterEntry.dead_lettered_at.desc(), DeadLetterEntry.id.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return entries, total or 0

    async def get(self, entry_id: uuid.UUID) -> DeadLetterEntry:
        entry = await self.session.get(DeadLetterEntry, entry_id)
        if entry is None:
            raise DeadLetterNotFoundError(f"Dead-letter entry {entry_id} was not found.")
        return entry

    async def requeue(self, entry_id: uuid.UUID) -> tuple[DeadLetterEntry, Job]:
        entry = await self._lock(entry_id)
        if entry.discarded_at is not None:
            raise DeadLetterStateConflictError("A discarded dead-letter entry cannot be requeued.")
        if entry.requeued_job_id is not None:
            existing = await self.session.get(Job, entry.requeued_job_id)
            if existing is None:
                raise ConflictError("The previously requeued job no longer exists.")
            return entry, existing

        original = await self.session.get(Job, entry.job_id)
        if original is None:
            raise ConflictError("The original job no longer exists.")

        now = await database_now(self.session)
        job = Job(
            name=original.name,
            task_type=original.task_type,
            queue_id=original.queue_id,
            external_reference_id=original.external_reference_id,
            payload=original.payload,
            job_metadata=original.job_metadata,
            priority=original.priority,
            status=JobStatus.QUEUED,
            scheduled_at=None,
            timeout_seconds=original.timeout_seconds,
            retry_policy=original.retry_policy,
            attempt_count=0,
            replayed_from_job_id=original.id,
        )
        self.session.add(job)
        await self.session.flush()
        entry.requeued_job_id = job.id
        entry.requeued_at = now
        await self.session.commit()
        await self.session.refresh(entry)
        await self.session.refresh(job)
        return entry, job

    async def discard(
        self, entry_id: uuid.UUID, *, confirm: bool, reason: str | None
    ) -> DeadLetterEntry:
        if not confirm:
            raise ConflictError(
                "Discarding a dead letter is permanent. Send confirm=true to proceed."
            )
        entry = await self._lock(entry_id)
        if entry.requeued_job_id is not None:
            raise DeadLetterStateConflictError("A requeued dead-letter entry cannot be discarded.")
        if entry.discarded_at is not None:
            return entry
        now = await database_now(self.session)
        entry.discarded_at = now
        entry.discard_reason = reason
        await self.session.commit()
        await self.session.refresh(entry)
        return entry

    async def _lock(self, entry_id: uuid.UUID) -> DeadLetterEntry:
        entry = await self.session.scalar(
            select(DeadLetterEntry).where(DeadLetterEntry.id == entry_id).with_for_update()
        )
        if entry is None:
            raise DeadLetterNotFoundError(f"Dead-letter entry {entry_id} was not found.")
        return entry
