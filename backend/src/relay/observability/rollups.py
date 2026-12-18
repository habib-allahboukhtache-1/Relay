"""Bounded in-process API rollup buffer.

The maintenance loop flushes minute buckets into PostgreSQL. At most the
current minute is lost on an abrupt process exit.
"""

from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.observability import ApiRequestRollup

_BUFFER: dict[tuple[datetime, str, str, str], list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])


def buffer_api_request(
    method: str, path_group: str, status_code: int, duration_seconds: float
) -> None:
    bucket = datetime.now(UTC).replace(second=0, microsecond=0)
    status_class = f"{status_code // 100}xx"
    entry = _BUFFER[(bucket, method, path_group, status_class)]
    entry[0] += 1
    entry[1] += max(0.0, duration_seconds) * 1000
    if status_code >= 400:
        entry[2] += 1


def snapshot_and_clear() -> list[dict[str, object]]:
    records = [
        {
            "bucket_start": bucket,
            "method": method,
            "path_group": path_group,
            "status_class": status_class,
            "request_count": int(values[0]),
            "duration_sum_ms": values[1],
            "error_count": int(values[2]),
        }
        for (bucket, method, path_group, status_class), values in list(_BUFFER.items())
    ]
    _BUFFER.clear()
    return records


async def flush_api_rollups(session: AsyncSession) -> int:
    records = snapshot_and_clear()
    if not records:
        return 0
    statement = insert(ApiRequestRollup).values(records)
    statement = statement.on_conflict_do_update(
        constraint="uq_api_request_rollups_bucket",
        set_={
            "request_count": ApiRequestRollup.request_count + statement.excluded.request_count,
            "duration_sum_ms": ApiRequestRollup.duration_sum_ms
            + statement.excluded.duration_sum_ms,
            "error_count": ApiRequestRollup.error_count + statement.excluded.error_count,
        },
    )
    await session.execute(statement)
    await session.commit()
    return len(records)
