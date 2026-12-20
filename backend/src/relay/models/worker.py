import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Table,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from relay.db.base import Base, TimestampMixin
from relay.models.worker_status import WorkerStatus

if TYPE_CHECKING:
    from relay.models.assignment import JobAssignment
    from relay.models.queue import Queue


worker_queue_subscriptions = Table(
    "worker_queue_subscriptions",
    Base.metadata,
    Column(
        "worker_id",
        UUID(as_uuid=True),
        ForeignKey("workers.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "queue_id",
        UUID(as_uuid=True),
        ForeignKey("queues.id", ondelete="RESTRICT"),
        primary_key=True,
    ),
)
Index(
    "ix_worker_queue_subscriptions_queue_id",
    worker_queue_subscriptions.c.queue_id,
)


class Worker(TimestampMixin, Base):
    __tablename__ = "workers"
    __table_args__ = (
        CheckConstraint(
            "max_concurrency >= 1 AND max_concurrency <= 64",
            name="max_concurrency_range",
        ),
        CheckConstraint("active_jobs >= 0", name="active_jobs_non_negative"),
        CheckConstraint("active_jobs <= max_concurrency", name="active_jobs_within_capacity"),
        UniqueConstraint(
            "owner_id", "name", name="uq_workers_owner_name", postgresql_nulls_not_distinct=True
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    hostname: Mapped[str] = mapped_column(String(255), nullable=False)
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[WorkerStatus] = mapped_column(
        Enum(
            WorkerStatus,
            name="worker_status",
            native_enum=False,
            length=20,
            create_constraint=True,
            validate_strings=True,
        ),
        nullable=False,
        default=WorkerStatus.STARTING,
        server_default=text(f"'{WorkerStatus.STARTING.value}'"),
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    max_concurrency: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    active_jobs: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default=text("0")
    )
    worker_metadata: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONB, nullable=True)
    draining_requested: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    registered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    last_activity_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deregistered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    subscriptions: Mapped[list["Queue"]] = relationship(
        secondary=worker_queue_subscriptions,
        lazy="raise",
    )
    assignments: Mapped[list["JobAssignment"]] = relationship(
        back_populates="worker",
        lazy="raise",
    )

    @property
    def supported_queue_names(self) -> list[str]:
        return sorted(queue.name for queue in self.subscriptions)

    @property
    def available_capacity(self) -> int:
        return max(0, self.max_concurrency - self.active_jobs)
