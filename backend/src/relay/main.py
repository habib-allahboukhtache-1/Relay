import asyncio
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress

import structlog
from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from relay import __version__
from relay.api.api_auth import api_guard
from relay.api.errors import (
    domain_exception_handler,
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from relay.api.routes import (
    api_keys,
    dead_letters,
    dependencies,
    health,
    internal_jobs,
    internal_workers,
    jobs,
    queues,
    reliability,
    schedules,
    webhooks,
    workers,
    workflows,
)
from relay.core.config import settings
from relay.core.logging import configure_logging
from relay.db.session import engine
from relay.infrastructure.redis import redis_client
from relay.reaper import worker_reaper_loop
from relay.services.errors import DomainError

configure_logging()
logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger.info("relay_api_starting", env=settings.env)
    reaper = asyncio.create_task(worker_reaper_loop())
    yield
    logger.info("relay_api_shutting_down")
    reaper.cancel()
    with suppress(asyncio.CancelledError):
        await reaper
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
async def request_logging_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = _request_id(request)
    request.state.request_id = request_id
    start_time = time.perf_counter()

    response = await call_next(request)
    process_time = (time.perf_counter() - start_time) * 1000

    response.headers["X-Request-ID"] = request_id

    logger.info(
        "http_request",
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        duration_ms=round(process_time, 2),
        request_id=request_id,
    )
    return response


app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(DomainError, domain_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)

app.include_router(health.router)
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
app.include_router(internal_workers.router)
app.include_router(internal_jobs.router)
