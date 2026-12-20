import json
import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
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
from relay.domain.retry import DEFAULT_RETRY_POLICY

if TYPE_CHECKING:
    from relay.models.job import Job


class Queue(TimestampMixin, Base):
    __tablename__ = "queues"
    __table_args__ = (
        CheckConstraint(
            "default_priority >= 0 AND default_priority <= 100",
            name="default_priority_range",
        ),
        CheckConstraint(
            "default_timeout_seconds IS NULL OR "
            "(default_timeout_seconds >= 1 AND default_timeout_seconds <= 86400)",
            name="default_timeout_seconds_range",
        ),
        CheckConstraint("length(name) > 0", name="name_not_empty"),
        UniqueConstraint(
            "owner_id", "name", name="uq_queues_owner_name", postgresql_nulls_not_distinct=True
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
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    default_priority: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default=text("0")
    )
    default_timeout_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    default_retry_policy: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=lambda: DEFAULT_RETRY_POLICY.model_dump(mode="json"),
        server_default=text(f"'{json.dumps(DEFAULT_RETRY_POLICY.model_dump(mode='json'))}'::jsonb"),
    )

    jobs: Mapped[list["Job"]] = relationship(back_populates="queue", lazy="raise")
