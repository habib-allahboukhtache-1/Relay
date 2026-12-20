import uuid
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from relay.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from relay.models.job import Job
    from relay.models.queue import Queue


class ScheduleKind(StrEnum):
    INTERVAL = "INTERVAL"
    CRON = "CRON"


class MisfirePolicy(StrEnum):
    SKIP = "SKIP"
    RUN_ONCE = "RUN_ONCE"
    CATCH_UP = "CATCH_UP"


class ScheduleExecutionStatus(StrEnum):
    CREATED = "CREATED"
    SKIPPED = "SKIPPED"


class Schedule(TimestampMixin, Base):
    __tablename__ = "schedules"
    __table_args__ = (
        CheckConstraint(
            "interval_seconds IS NULL OR interval_seconds >= 1", name="interval_positive"
        ),
        CheckConstraint(
            "catch_up_limit >= 1 AND catch_up_limit <= 1000", name="catch_up_limit_range"
        ),
        CheckConstraint(
            "kind != 'INTERVAL' OR interval_seconds IS NOT NULL", name="interval_required"
        ),
        CheckConstraint("kind != 'CRON' OR cron_expression IS NOT NULL", name="cron_required"),
        CheckConstraint(
            "ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at", name="window_order"
        ),
        Index(
            "ix_schedules_due",
            "next_run_at",
            postgresql_where=text("enabled AND archived_at IS NULL"),
        ),
        UniqueConstraint(
            "owner_id", "name", name="uq_schedules_owner_name", postgresql_nulls_not_distinct=True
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
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    queue_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("queues.id", ondelete="RESTRICT"), nullable=False
    )
    task_type: Mapped[str] = mapped_column(String(128), nullable=False)
    payload: Mapped[Any] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    job_metadata: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONB, nullable=True)
    priority: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    timeout_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retry_policy: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    kind: Mapped[ScheduleKind] = mapped_column(
        Enum(
            ScheduleKind,
            name="schedule_kind",
            native_enum=False,
            length=20,
            create_constraint=True,
        ),
        nullable=False,
    )
    interval_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cron_expression: Mapped[str | None] = mapped_column(String(128), nullable=True)
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, default="UTC", server_default=text("'UTC'")
    )

    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    misfire_policy: Mapped[MisfirePolicy] = mapped_column(
        Enum(
            MisfirePolicy,
            name="misfire_policy",
            native_enum=False,
            length=20,
            create_constraint=True,
        ),
        nullable=False,
        default=MisfirePolicy.RUN_ONCE,
        server_default=text("'RUN_ONCE'"),
    )
    catch_up_limit: Mapped[int] = mapped_column(
        Integer, nullable=False, default=100, server_default=text("100")
    )
    execution_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    queue: Mapped["Queue"] = relationship(lazy="raise")
    executions: Mapped[list["ScheduleExecution"]] = relationship(
        back_populates="schedule", lazy="raise"
    )


class ScheduleExecution(Base):
    __tablename__ = "schedule_executions"
    __table_args__ = (
        UniqueConstraint("schedule_id", "occurrence_at", name="uq_schedule_executions_occurrence"),
        CheckConstraint("missed_count >= 0", name="missed_count_non_negative"),
        Index("ix_schedule_executions_schedule_occurrence", "schedule_id", "occurrence_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    schedule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("schedules.id", ondelete="RESTRICT"),
        nullable=False,
    )
    occurrence_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[ScheduleExecutionStatus] = mapped_column(
        Enum(
            ScheduleExecutionStatus,
            name="schedule_execution_status",
            native_enum=False,
            length=20,
            create_constraint=True,
        ),
        nullable=False,
    )
    misfired: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    missed_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    schedule: Mapped["Schedule"] = relationship(back_populates="executions", lazy="raise")
    job: Mapped["Job | None"] = relationship(lazy="raise")
