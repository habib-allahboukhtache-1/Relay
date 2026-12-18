import uuid
from enum import StrEnum

from sqlalchemy import ForeignKey, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from relay.db.base import Base, TimestampMixin


class DependencyCondition(StrEnum):
    ALL_SUCCESS = "ALL_SUCCESS"
    ALL_COMPLETED = "ALL_COMPLETED"
    ANY_SUCCESS = "ANY_SUCCESS"


class DependencyState(StrEnum):
    NONE = "NONE"
    WAITING = "WAITING"
    SATISFIED = "SATISFIED"
    FAILED = "FAILED"


class JobDependency(TimestampMixin, Base):
    __tablename__ = "job_dependencies"
    __table_args__ = (
        UniqueConstraint("job_id", "depends_on_job_id", name="uq_job_dependencies_edge"),
        Index("ix_job_dependencies_depends_on", "depends_on_job_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False
    )
    depends_on_job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False
    )
