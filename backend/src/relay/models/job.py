import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from relay.db.base import Base, TimestampMixin
from relay.models.job_status import JobStatus

if TYPE_CHECKING:
    from relay.models.assignment import JobAssignment
    from relay.models.queue import Queue


class Job(TimestampMixin, Base):
    """Durable unit of work.

    Columns reserved for later phases:
    - ``scheduled_at``: future delayed activation (Phase 5).
    - ``result`` / ``error`` / ``failure_reason``: worker-reported outcome (Phase 3+).
    - ``duration_ms``: derived execution duration once an attempt completes.
    """

    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint("priority >= 0 AND priority <= 100", name="priority_range"),
        CheckConstraint(
            "timeout_seconds IS NULL OR (timeout_seconds >= 1 AND timeout_seconds <= 86400)",
            name="timeout_seconds_range",
        ),
        CheckConstraint("duration_ms IS NULL OR duration_ms >= 0", name="duration_ms_non_negative"),
        Index(
            "ix_jobs_dispatch_order",
            "queue_id",
            "status",
            text("priority DESC"),
            "created_at",
            "id",
        ),
        Index("ix_jobs_status_created_at", "status", "created_at"),
        Index("ix_jobs_priority_created_at", text("priority DESC"), "created_at", "id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    task_type: Mapped[str] = mapped_column(String(128), nullable=False)
    queue_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("queues.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    external_reference_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    payload: Mapped[Any] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    job_metadata: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONB, nullable=True)

    priority: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    status: Mapped[JobStatus] = mapped_column(
        Enum(
            JobStatus,
            name="job_status",
            native_enum=False,
            length=20,
            create_constraint=True,
            validate_strings=True,
        ),
        nullable=False,
        default=JobStatus.PENDING,
        server_default=text(f"'{JobStatus.PENDING.value}'"),
        index=True,
    )
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    timeout_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    result: Mapped[Any | None] = mapped_column(JSONB, nullable=True)
    error: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)

    queue: Mapped["Queue"] = relationship(back_populates="jobs", lazy="raise")
    assignments: Mapped[list["JobAssignment"]] = relationship(back_populates="job", lazy="raise")
