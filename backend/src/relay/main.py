import asyncio
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress

import structlog
from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from opentelemetry.trace import SpanKind, Status, StatusCode
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from relay import __version__
from relay.api.api_auth import api_guard
from relay.api.errors import (
    domain_exception_handler,
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from relay.api.routes import (
    alerts,
    api_keys,
    auth,
    dead_letters,
    dependencies,
    health,
    internal_jobs,
    internal_workers,
    jobs,
    logs,
    observability,
    queues,
    reliability,
    schedules,
    webhooks,
    workers,
    workflows,
)
from relay.core.config import settings
from relay.core.logging import configure_logging
from relay.db.session import AsyncSessionLocal, engine
from relay.infrastructure.redis import redis_client
from relay.observability.metrics import (
    event_loop_lag_loop,
    record_api_request,
    render_metrics,
)
from relay.observability.rollups import buffer_api_request
from relay.observability.tracing import (
    current_trace_id,
    extract_trace_context,
    get_tracer,
    record_span_exception,
    setup_tracing,
)
from relay.reaper import worker_reaper_loop
from relay.services.api_keys import ApiKeyService
from relay.services.errors import DomainError
from relay.services.traces import run_span_writer

configure_logging(
    settings.log_level,
    service_name="relay-api",
    json_output=settings.log_format != "console",
)
setup_tracing("relay-api")
logger = structlog.get_logger()
tracer = get_tracer("relay-api")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger.info("relay_api_starting", env=settings.env)
    if settings.bootstrap_api_key:
        async with AsyncSessionLocal() as session:
            bootstrap = await ApiKeyService(session).ensure_bootstrap(settings.bootstrap_api_key)
        logger.info("bootstrap_api_key_ready", key_prefix=bootstrap.key_prefix)
    tasks = [
        asyncio.create_task(worker_reaper_loop(), name="maintenance"),
        asyncio.create_task(run_span_writer(), name="span-writer"),
        asyncio.create_task(event_loop_lag_loop(), name="event-loop-lag"),
    ]
    yield
    logger.info("relay_api_shutting_down")
    for task in tasks:
        task.cancel()
    for task in tasks:
        with suppress(asyncio.CancelledError):
            await task
    await engine.dispose()
    await redis_client.close()


app = FastAPI(
    title="Relay Control Plane API",
    version=__version__,
    description=(
        "Distributed task processing control plane. Public resources use "
        "`/api/v1`; the worker protocol uses `/internal/v1` with worker bearer "
        "credentials. Provide an API key through `X-API-Key` or "
        "`Authorization: Bearer rk_...` when API authentication is enabled."
    ),
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_tags=[
        {"name": "jobs", "description": "Submission, listing, cancellation, attempts."},
        {"name": "queues", "description": "Queue configuration and statistics."},
        {"name": "workers", "description": "Worker management and assignment inspection."},
        {"name": "schedules", "description": "Recurring interval and cron schedules."},
        {"name": "dependencies", "description": "Job dependency edges and graphs."},
        {"name": "workflows", "description": "Versioned workflow definitions and executions."},
        {"name": "dead-letters", "description": "Permanent failure inspection and replay."},
        {"name": "reliability", "description": "Recovery inspection and retry listings."},
        {"name": "api-keys", "description": "Developer API key lifecycle."},
        {"name": "webhooks", "description": "Event subscription and delivery history."},
        {"name": "observability", "description": "Metrics, logs, traces, alerts, and health."},
        {
            "name": "internal-workers",
            "description": "Worker registration, heartbeat, drain, and shutdown.",
        },
        {
            "name": "internal-jobs",
            "description": "Worker claiming and fenced execution reports.",
        },
    ],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
)

if settings.allowed_hosts and settings.allowed_hosts != ["*"]:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)


MAX_REQUEST_ID_LENGTH = 128


def _request_id(request: Request) -> str:
    candidate = request.headers.get("X-Request-ID", "")
    if (
        candidate
        and len(candidate) <= MAX_REQUEST_ID_LENGTH
        and all(char.isalnum() or char in "-_." for char in candidate)
    ):
        return candidate
    return str(uuid.uuid4())


@app.middleware("http")
async def request_telemetry_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    if request.url.path == "/metrics":
        return await call_next(request)

    request_id = _request_id(request)
    request.state.request_id = request_id
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            too_large = int(content_length) > settings.max_request_body_bytes
        except ValueError:
            return JSONResponse(
                status_code=400,
                media_type="application/problem+json",
                headers={"X-Request-ID": request_id},
                content={
                    "type": "about:blank",
                    "title": "Bad Request",
                    "status": 400,
                    "detail": "Content-Length is not a valid integer.",
                    "instance": request.url.path,
                    "code": "invalid_content_length",
                    "request_id": request_id,
                },
            )
        if too_large:
            return JSONResponse(
                status_code=413,
                media_type="application/problem+json",
                headers={"X-Request-ID": request_id},
                content={
                    "type": "about:blank",
                    "title": "Content Too Large",
                    "status": 413,
                    "detail": (
                        f"Request bodies are limited to {settings.max_request_body_bytes} bytes."
                    ),
                    "instance": request.url.path,
                    "code": "request_too_large",
                    "request_id": request_id,
                },
            )
    started = time.perf_counter()
    carrier = {key.lower(): value for key, value in request.headers.items()}
    parent_context = extract_trace_context(carrier)

    with tracer.start_as_current_span(
        f"{request.method} {request.url.path}",
        context=parent_context,
        kind=SpanKind.SERVER,
        attributes={
            "http.request.method": request.method,
            "url.path": request.url.path,
            "relay.request_id": request_id,
        },
    ) as span:
        trace_id = current_trace_id()
        request.state.trace_id = trace_id
        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            trace_id=trace_id,
            component="api",
        )
        try:
            response = await call_next(request)
        except Exception as exc:
            record_span_exception(exc)
            logger.exception("http_request_failed", method=request.method, path=request.url.path)
            structlog.contextvars.clear_contextvars()
            raise

        duration_seconds = time.perf_counter() - started
        route = request.scope.get("route")
        path_template = getattr(route, "path", None) or "unmatched"
        span.set_attribute("http.response.status_code", response.status_code)
        if response.status_code >= 500:
            span.set_status(status=Status(StatusCode.ERROR))
        response.headers["X-Request-ID"] = request_id
        if trace_id:
            response.headers["X-Trace-ID"] = trace_id

        record_api_request(
            request.method,
            path_template,
            response.status_code,
            duration_seconds,
        )
        buffer_api_request(
            request.method,
            path_template,
            response.status_code,
            duration_seconds,
        )
        logger.info(
            "http_request",
            method=request.method,
            path=request.url.path,
            route=path_template,
            status_code=response.status_code,
            duration_ms=round(duration_seconds * 1000, 2),
        )
        structlog.contextvars.clear_contextvars()
        return response


@app.middleware("http")
async def security_headers_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    if settings.security_headers_enabled:
        headers = response.headers
        headers.setdefault("X-Content-Type-Options", "nosniff")
        headers.setdefault("X-Frame-Options", "DENY")
        headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if settings.env.lower() == "production":
            headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.get("/metrics", include_in_schema=False)
async def metrics(request: Request) -> Response:
    if (
        settings.metrics_token
        and request.headers.get("Authorization") != f"Bearer {settings.metrics_token}"
    ):
        return Response(status_code=401, headers={"WWW-Authenticate": "Bearer"})
    content, media_type = render_metrics()
    return Response(content=content, media_type=media_type)


app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(DomainError, domain_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(jobs.router, dependencies=[Depends(api_guard)])
app.include_router(queues.router, dependencies=[Depends(api_guard)])
app.include_router(workers.router, dependencies=[Depends(api_guard)])
app.include_router(reliability.router, dependencies=[Depends(api_guard)])
app.include_router(dead_letters.router, dependencies=[Depends(api_guard)])
app.include_router(schedules.router, dependencies=[Depends(api_guard)])
app.include_router(dependencies.router, dependencies=[Depends(api_guard)])
app.include_router(workflows.router, dependencies=[Depends(api_guard)])
app.include_router(api_keys.router, dependencies=[Depends(api_guard)])
app.include_router(webhooks.router, dependencies=[Depends(api_guard)])
app.include_router(logs.router, dependencies=[Depends(api_guard)])
app.include_router(observability.router, dependencies=[Depends(api_guard)])
app.include_router(alerts.router, dependencies=[Depends(api_guard)])
app.include_router(internal_workers.router)
app.include_router(internal_jobs.router)
