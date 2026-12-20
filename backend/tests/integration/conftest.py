import os
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from relay.db.session import AsyncSessionLocal, engine
from relay.main import app

TEST_DATABASE_URL = os.environ.get("RELAY_TEST_DATABASE_URL")
requires_database = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="set RELAY_TEST_DATABASE_URL to a disposable PostgreSQL database",
)


@pytest.fixture(autouse=True)
async def clean_database() -> AsyncIterator[None]:
    if not TEST_DATABASE_URL:
        yield
        return
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE TABLE job_assignments, dead_letter_entries, job_dependencies, "
                "webhook_deliveries, webhook_endpoints, api_keys, "
                "alert_notifications, alert_instances, alert_rules, "
                "api_request_rollups, service_heartbeats, trace_spans, job_logs, "
                "worker_queue_subscriptions, workers, schedule_executions, schedules, "
                "workflow_step_executions, workflow_executions, workflow_versions, "
                "workflows, jobs, queues, user_sessions, users RESTART IDENTITY CASCADE"
            )
        )
    yield
    # Connections must not leak between pytest event loops.
    await engine.dispose()


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionLocal() as database_session:
        yield database_session


@pytest.fixture
async def api_client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
