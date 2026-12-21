"""OpenTelemetry tracing with a bounded, non-blocking span queue."""

import time
from collections import deque
from collections.abc import Sequence
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from queue import Full, Queue
from typing import Any

from opentelemetry import propagate, trace
from opentelemetry.context import Context
from opentelemetry.propagate import set_global_textmap
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.trace import Span, SpanKind, Tracer, format_span_id, format_trace_id
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

from relay.core.logging import redact_value

_SPAN_QUEUE: Queue[dict[str, Any]] = Queue(maxsize=10_000)
_RECENT_SPANS: deque[dict[str, Any]] = deque(maxlen=500)
_TRACER_NAME = "relay"
_PROVIDER: TracerProvider | None = None


def _ns_to_datetime(value: int | None) -> datetime:
    if not value:
        return datetime.now(UTC)
    return datetime.fromtimestamp(value / 1_000_000_000, tz=UTC)


class QueuedSpanExporter(SpanExporter):
    """Serializes spans and never raises into application code."""

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        for span in spans:
            try:
                record = {
                    "trace_id": format_trace_id(span.context.trace_id),
                    "span_id": format_span_id(span.context.span_id),
                    "parent_span_id": (
                        format_span_id(span.parent.span_id) if span.parent is not None else None
                    ),
                    "name": span.name,
                    "service": span.resource.attributes.get("service.name", "relay"),
                    "component": (span.attributes or {}).get("relay.component"),
                    "owner_id": (span.attributes or {}).get("relay.owner_id"),
                    "kind": span.kind.name,
                    "status": span.status.status_code.name,
                    "start_time": _ns_to_datetime(span.start_time),
                    "end_time": _ns_to_datetime(span.end_time),
                    "duration_ms": max(
                        0, int(((span.end_time or 0) - (span.start_time or 0)) / 1_000_000)
                    ),
                    "attributes": redact_value(dict(span.attributes or {})),
                }
                _RECENT_SPANS.append(record)
                try:
                    _SPAN_QUEUE.put_nowait(record)
                except Full:
                    # Telemetry must never block or fail the request path.
                    pass
            except Exception:  # noqa: BLE001, S112 - telemetry must never break the request path
                continue
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        pass

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True


def setup_tracing(service_name: str) -> TracerProvider:
    global _PROVIDER
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(SimpleSpanProcessor(QueuedSpanExporter()))
    trace.set_tracer_provider(provider)
    set_global_textmap(TraceContextTextMapPropagator())
    _PROVIDER = provider
    return provider


def get_tracer(name: str = _TRACER_NAME) -> Tracer:
    return trace.get_tracer(name)


def extract_trace_context(carrier: dict[str, str]) -> Context:
    return propagate.extract(carrier)


def inject_trace_context(carrier: dict[str, str]) -> dict[str, str]:
    propagate.inject(carrier)
    return carrier


def current_trace_id() -> str | None:
    span_context = trace.get_current_span().get_span_context()
    if not span_context.is_valid:
        return None
    return format_trace_id(span_context.trace_id)


def recent_spans() -> list[dict[str, Any]]:
    return list(_RECENT_SPANS)


def span_queue() -> Queue[dict[str, Any]]:
    return _SPAN_QUEUE


def start_span(
    name: str,
    *,
    kind: SpanKind = SpanKind.INTERNAL,
    attributes: dict[str, Any] | None = None,
    context: Context | None = None,
) -> AbstractContextManager[Span]:
    return get_tracer().start_as_current_span(
        name,
        context=context,
        kind=kind,
        attributes=attributes or {},
    )


def stamp_span_owner(owner_id: Any) -> None:
    """Tag the active span with its owner so persisted spans stay tenant-scoped."""

    if owner_id is None:
        return
    span = trace.get_current_span()
    if span.is_recording():
        span.set_attribute("relay.owner_id", str(owner_id))


def record_span_exception(error: BaseException) -> None:
    span = trace.get_current_span()
    if span.is_recording():
        span.record_exception(error)
        span.set_status(trace.Status(trace.StatusCode.ERROR, str(error)))


def reset_for_tests() -> None:
    _RECENT_SPANS.clear()
    while not _SPAN_QUEUE.empty():
        _SPAN_QUEUE.get_nowait()


def monotonic_time() -> float:
    return time.monotonic()
