import asyncio
import uuid
from datetime import datetime
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.db.session import AsyncSessionLocal
from relay.models.observability import TraceSpan
from relay.observability.tracing import span_queue

logger = structlog.get_logger()


async def persist_span_batch(session: AsyncSession, records: list[dict[str, Any]]) -> int:
    for record in records:
        owner = record.get("owner_id")
        session.add(
            TraceSpan(
                trace_id=record["trace_id"],
                span_id=record["span_id"],
                parent_span_id=record["parent_span_id"],
                name=record["name"],
                service=record["service"],
                component=record["component"],
                owner_id=uuid.UUID(str(owner)) if owner else None,
                kind=record["kind"],
                status=record["status"],
                start_time=record["start_time"],
                end_time=record["end_time"],
                duration_ms=record["duration_ms"],
                attributes=record["attributes"],
            )
        )
    await session.commit()
    return len(records)


async def run_span_writer() -> None:
    queue = span_queue()
    while True:
        try:
            records: list[dict[str, Any]] = []
            while len(records) < 200 and not queue.empty():
                records.append(queue.get_nowait())
            if not records:
                await asyncio.sleep(0.5)
                continue
            async with AsyncSessionLocal() as session:
                await persist_span_batch(session, records)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("span_writer_failed")
            await asyncio.sleep(1)


async def flush_spans_for_tests() -> int:
    queue = span_queue()
    records: list[dict[str, Any]] = []
    while not queue.empty():
        records.append(queue.get_nowait())
    if not records:
        return 0
    async with AsyncSessionLocal() as session:
        return await persist_span_batch(session, records)


class TraceService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_traces(
        self,
        *,
        service: str | None = None,
        status: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 20,
        offset: int = 0,
        owner_id: uuid.UUID | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        conditions = []
        if owner_id is not None:
            conditions.append(TraceSpan.owner_id == owner_id)
        if service:
            conditions.append(TraceSpan.service == service)
        if status:
            conditions.append(TraceSpan.status == status)
        if start:
            conditions.append(TraceSpan.start_time >= start)
        if end:
            conditions.append(TraceSpan.start_time <= end)

        base = select(TraceSpan.trace_id).where(*conditions).group_by(TraceSpan.trace_id)
        total = await self.session.scalar(select(func.count()).select_from(base.subquery()))

        statement = (
            select(
                TraceSpan.trace_id,
                func.min(TraceSpan.start_time).label("started_at"),
                func.max(TraceSpan.end_time).label("ended_at"),
                func.count().label("span_count"),
                func.count().filter(TraceSpan.status == "ERROR").label("error_count"),
                func.min(TraceSpan.name).label("root_name"),
                func.min(TraceSpan.service).label("service"),
            )
            .where(*conditions)
            .group_by(TraceSpan.trace_id)
            .order_by(func.min(TraceSpan.start_time).desc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self.session.execute(statement)).all()
        return [
            {
                "trace_id": row.trace_id,
                "started_at": row.started_at,
                "ended_at": row.ended_at,
                "duration_ms": max(0, int((row.ended_at - row.started_at).total_seconds() * 1000)),
                "span_count": row.span_count,
                "error_count": row.error_count,
                "root_name": row.root_name,
                "service": row.service,
            }
            for row in rows
        ], total or 0

    async def get_trace(
        self, trace_id: str, *, owner_id: uuid.UUID | None = None
    ) -> list[TraceSpan]:
        statement = select(TraceSpan).where(TraceSpan.trace_id == trace_id)
        if owner_id is not None:
            statement = statement.where(TraceSpan.owner_id == owner_id)
        spans = list(
            (
                await self.session.scalars(
                    statement.order_by(TraceSpan.start_time.asc(), TraceSpan.span_id.asc())
                )
            ).all()
        )
        return spans
