import time
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.core.config import settings
from relay.models.queue import Queue

_TTL_SECONDS = 300
_MAX_ENTRIES = 1000
_CACHE: dict[uuid.UUID, tuple[str, float]] = {}


async def queue_name(session: AsyncSession, queue_id: uuid.UUID) -> str:
    cached = _CACHE.get(queue_id)
    now = time.monotonic()
    if settings.queue_name_cache_seconds > 0 and cached is not None and cached[1] > now:
        return cached[0]
    name = await session.scalar(select(Queue.name).where(Queue.id == queue_id))
    if name is None:
        return "unknown"
    if settings.queue_name_cache_seconds > 0:
        if len(_CACHE) >= _MAX_ENTRIES:
            _CACHE.clear()
        _CACHE[queue_id] = (
            name,
            now + min(_TTL_SECONDS, settings.queue_name_cache_seconds),
        )
    return name


def invalidate_queue_name(queue_id: uuid.UUID | None = None) -> None:
    if queue_id is None:
        _CACHE.clear()
    else:
        _CACHE.pop(queue_id, None)
