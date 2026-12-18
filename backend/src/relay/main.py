import asyncio
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from relay import __version__
from relay.api.errors import (
    domain_exception_handler,
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from relay.api.routes import (
    dead_letters,
    dependencies,
    health,
    internal_jobs,
    internal_workers,
    jobs,
    queues,
    reliability,
    schedules,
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
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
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
app.include_router(jobs.router)
app.include_router(queues.router)
app.include_router(workers.router)
app.include_router(reliability.router)
app.include_router(dead_letters.router)
app.include_router(schedules.router)
app.include_router(dependencies.router)
app.include_router(workflows.router)
app.include_router(internal_workers.router)
app.include_router(internal_jobs.router)
