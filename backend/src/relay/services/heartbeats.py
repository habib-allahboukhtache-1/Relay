from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.observability import ServiceHeartbeat
from relay.services.clock import database_now


async def heartbeat_service(
    session: AsyncSession, service: str, details: dict[str, Any] | None = None
) -> datetime:
    now = await database_now(session)
    statement = insert(ServiceHeartbeat).values(
        service=service, last_seen_at=now, details=details or {}
    )
    statement = statement.on_conflict_do_update(
        index_elements=[ServiceHeartbeat.service],
        set_={"last_seen_at": now, "details": statement.excluded.details},
    )
    await session.execute(statement)
    await session.commit()
    return now


async def get_heartbeat(session: AsyncSession, service: str) -> ServiceHeartbeat | None:
    return await session.scalar(select(ServiceHeartbeat).where(ServiceHeartbeat.service == service))
