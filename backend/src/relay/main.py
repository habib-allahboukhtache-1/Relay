import time
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import structlog

from relay.api.errors import problem_exception_handler
from relay.api.routes import health
from relay.core.config import settings
from relay.core.logging import configure_logging
from relay.db.session import engine
from relay.infrastructure.redis import redis_client

configure_logging()
logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("relay_api_starting", env=settings.env)
    yield
    logger.info("relay_api_shutting_down")
    await engine.dispose()
    await redis_client.close()


app = FastAPI(
    title="Relay Control Plane API",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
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


app.add_exception_handler(Exception, problem_exception_handler)

app.include_router(health.router)
