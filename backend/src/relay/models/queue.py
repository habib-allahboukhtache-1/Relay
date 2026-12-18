import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, SmallInteger, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from relay.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from relay.models.job import Job


class Queue(TimestampMixin, Base):
    __tablename__ = "queues"
    __table_args__ = (
        CheckConstraint(
            "default_priority >= 0 AND default_priority <= 100",
            name="default_priority_range",
        ),
        CheckConstraint("length(name) > 0", name="name_not_empty"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    default_priority: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default=text("0")
    )

    jobs: Mapped[list["Job"]] = relationship(back_populates="queue", lazy="raise")
