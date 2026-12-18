from datetime import datetime
from typing import cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


async def database_now(session: AsyncSession) -> datetime:
    """Return authoritative PostgreSQL time for scheduling and leases."""

    now = await session.scalar(select(func.now()))
    if now is None:
        raise RuntimeError("The database did not return its current time.")
    return cast(datetime, now)
