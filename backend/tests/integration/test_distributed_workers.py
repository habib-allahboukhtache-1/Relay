import asyncio
import os
import socket
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TextIO

import httpx
import pytest
from sqlalchemy import select

from relay.db.session import AsyncSessionLocal
from relay.models.assignment import JobAssignment
from relay.models.assignment_status import AssignmentStatus
from relay.models.worker import Worker
from tests.integration.support import requires_database

pytestmark = [
    requires_database,
    pytest.mark.distributed,
    pytest.mark.skipif(
        os.environ.get("RELAY_DISTRIBUTED_TESTS") != "1",
        reason="set RELAY_DISTRIBUTED_TESTS=1 to start real API and worker processes",
    ),
]

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


async def wait_for(
    check, *, timeout: float = 20.0, interval: float = 0.2, label: str = "condition"
):
    deadline = time.monotonic() + timeout
    last: Any = None
    while time.monotonic() < deadline:
        last = await check()
        if last:
            return last
        await asyncio.sleep(interval)
    raise AssertionError(f"Timed out waiting for {label}; last value: {last!r}")


@dataclass
class WorkerHandle:
    name: str
    process: asyncio.subprocess.Process
    log: TextIO


@dataclass
class Stack:
    base_url: str
    server: asyncio.subprocess.Process
    server_log: TextIO
    env: dict[str, str]
    log_dir: Path
    workers: dict[str, WorkerHandle] = field(default_factory=dict)

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.base_url, timeout=10)


async def _healthy(base_url: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=1) as client:
            response = await client.get(f"{base_url}/health/live")
            return response.status_code == 200
    except httpx.HTTPError:
        return False


@pytest.fixture
async def stack(tmp_path: Path):
    port = free_port()
    env = os.environ.copy()
    env.update(
        {
            "RELAY_DATABASE_URL": os.environ["RELAY_TEST_DATABASE_URL"],
            "RELAY_WORKER_HEARTBEAT_INTERVAL_SECONDS": "1",
            "RELAY_WORKER_UNHEALTHY_AFTER_SECONDS": "3",
            "RELAY_WORKER_OFFLINE_AFTER_SECONDS": "6",
            "RELAY_ASSIGNMENT_LEASE_SECONDS": "4",
            "RELAY_WORKER_REAPER_INTERVAL_SECONDS": "1",
        }
    )
    server_log = open(tmp_path / "server.log", "w", encoding="utf-8")  # noqa: ASYNC230, SIM115
    server = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "uvicorn",
        "relay.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--log-level",
        "warning",
        cwd=str(BACKEND_ROOT),
        env=env,
        stdout=server_log,
        stderr=asyncio.subprocess.STDOUT,
    )
    base_url = f"http://127.0.0.1:{port}"
    relay_stack = Stack(
        base_url=base_url,
        server=server,
        server_log=server_log,
        env=env,
        log_dir=tmp_path,
    )
    try:
        await wait_for(lambda: _healthy(base_url), timeout=30, label="API health")
        yield relay_stack
    finally:
        for handle in relay_stack.workers.values():
            if handle.process.returncode is None:
                handle.process.kill()
                await handle.process.wait()
            handle.log.close()
        if server.returncode is None:
            server.kill()
            await server.wait()
        server_log.close()


async def start_worker(stack: Stack, name: str, *, concurrency: int = 1) -> WorkerHandle:
    log = open(stack.log_dir / f"{name}.log", "w", encoding="utf-8")  # noqa: ASYNC230, SIM115
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "relay.worker",
        "--name",
        name,
        "--url",
        stack.base_url,
        "--queues",
        "email",
        "--concurrency",
        str(concurrency),
        "--poll-interval",
        "0.1",
        "--shutdown-timeout",
        "5",
        "--log-level",
        "INFO",
        "--examples",
        cwd=str(BACKEND_ROOT),
        env=stack.env,
        stdout=log,
        stderr=asyncio.subprocess.STDOUT,
    )
    handle = WorkerHandle(name=name, process=process, log=log)
    stack.workers[name] = handle
    return handle


async def create_queue(client: httpx.AsyncClient, **overrides) -> dict:
    payload = {"name": "email", **overrides}
    response = await client.post("/api/v1/queues", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def submit(client: httpx.AsyncClient, queue_id: str, **overrides) -> dict:
    payload = {
        "name": "distributed job",
        "task_type": "examples.echo",
        "queue_id": queue_id,
        "payload": {"hello": "world"},
    }
    payload.update(overrides)
    response = await client.post("/api/v1/jobs", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def get_job(client: httpx.AsyncClient, job_id: str) -> dict:
    response = await client.get(f"/api/v1/jobs/{job_id}")
    assert response.status_code == 200, response.text
    return response.json()


async def wait_for_job(
    client: httpx.AsyncClient, job_id: str, statuses: set[str], *, timeout: float = 25
) -> dict:
    async def check():
        job = await get_job(client, job_id)
        return job if job["status"] in statuses else None

    return await wait_for(check, timeout=timeout, label=f"job {job_id} in {statuses}")


async def assignments_for(job_id: uuid.UUID) -> list[JobAssignment]:
    async with AsyncSessionLocal() as session:
        return list(
            (
                await session.scalars(select(JobAssignment).where(JobAssignment.job_id == job_id))
            ).all()
        )


async def registered_workers(client: httpx.AsyncClient, names: set[str]) -> list[dict]:
    async def check():
        response = await client.get("/api/v1/workers?limit=100")
        items = response.json()["items"]
        by_name = {item["name"]: item for item in items}
        if names.issubset(by_name) and all(
            by_name[name]["status"] in {"ONLINE", "BUSY"} for name in names
        ):
            return [by_name[name] for name in sorted(names)]
        return None

    return await wait_for(check, timeout=20, label="workers registered")


async def test_multiple_worker_processes_execute_jobs(stack: Stack) -> None:
    async with stack.client() as client:
        queue = await create_queue(client)
        await start_worker(stack, "worker-a", concurrency=1)
        await start_worker(stack, "worker-b", concurrency=1)
        await registered_workers(client, {"worker-a", "worker-b"})

        slow_one = await submit(
            client, queue["id"], task_type="examples.sleep", payload={"seconds": 1}
        )
        slow_two = await submit(
            client, queue["id"], task_type="examples.sleep", payload={"seconds": 1}
        )
        await wait_for_job(client, slow_one["id"], {"COMPLETED"})
        await wait_for_job(client, slow_two["id"], {"COMPLETED"})

        first_assignments = await assignments_for(uuid.UUID(slow_one["id"]))
        second_assignments = await assignments_for(uuid.UUID(slow_two["id"]))
        assert len(first_assignments) == 1
        assert len(second_assignments) == 1
        assert first_assignments[0].worker_id != second_assignments[0].worker_id

        echo = await submit(client, queue["id"], task_type="examples.echo", payload={"n": 2})
        structured = await submit(
            client,
            queue["id"],
            task_type="examples.structured",
            payload={"name": "relay", "count": 2},
        )
        invalid_payload = await submit(
            client,
            queue["id"],
            task_type="examples.structured",
            payload={"name": "", "count": 0},
        )
        expected_failure = await submit(client, queue["id"], task_type="examples.always_fails")
        missing_handler = await submit(client, queue["id"], task_type="examples.unknown")

        echo_done = await wait_for_job(client, echo["id"], {"COMPLETED"})
        structured_done = await wait_for_job(client, structured["id"], {"COMPLETED"})
        invalid_done = await wait_for_job(client, invalid_payload["id"], {"FAILED"})
        failed_done = await wait_for_job(client, expected_failure["id"], {"FAILED"})
        missing_done = await wait_for_job(client, missing_handler["id"], {"FAILED"})

        assert echo_done["result"] == {"echo": {"n": 2}}
        assert structured_done["result"]["greeting"] == "Hello, relay"
        assert invalid_done["error"]["code"] == "invalid_payload"
        assert failed_done["error"]["code"] == "example_failure"
        assert missing_done["error"]["code"] == "handler_not_found"

        for job in (echo, structured, invalid_payload, expected_failure, missing_handler):
            assert len(await assignments_for(uuid.UUID(job["id"]))) == 1


async def test_worker_disconnection_is_detected(stack: Stack) -> None:
    async with stack.client() as client:
        queue = await create_queue(client)
        await start_worker(stack, "worker-a", concurrency=1)
        await start_worker(stack, "worker-b", concurrency=1)
        await registered_workers(client, {"worker-a", "worker-b"})

        long_job = await submit(
            client,
            queue["id"],
            task_type="examples.sleep",
            payload={"seconds": 10},
            retry_policy={
                "max_attempts": 3,
                "strategy": "FIXED",
                "initial_delay_seconds": 60,
                "max_delay_seconds": 60,
                "backoff_multiplier": 1,
                "jitter": 0,
            },
        )
        running = await wait_for_job(client, long_job["id"], {"RUNNING"})
        assert running["status"] == "RUNNING"

        assignment = (await assignments_for(uuid.UUID(long_job["id"])))[0]
        async with AsyncSessionLocal() as session:
            owner = await session.get(Worker, assignment.worker_id)
        assert owner is not None
        owner_handle = stack.workers[owner.name]
        owner_handle.process.kill()
        await owner_handle.process.wait()

        retrying = await wait_for_job(client, long_job["id"], {"RETRY_WAIT"}, timeout=25)
        assert retrying["failure_reason"] == "assignment_expired"

        expired = (await assignments_for(uuid.UUID(long_job["id"])))[0]
        assert expired.status is AssignmentStatus.EXPIRED

        async def owner_offline():
            response = await client.get(f"/api/v1/workers/{owner.id}")
            return response.json()["status"] == "OFFLINE"

        await wait_for(owner_offline, timeout=20, label="killed worker offline")

        cancelled = await client.post(f"/api/v1/jobs/{long_job['id']}/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "CANCELLED"

        follow_up = await submit(
            client, queue["id"], task_type="examples.echo", payload={"ok": True}
        )
        completed = await wait_for_job(client, follow_up["id"], {"COMPLETED"})
        assert completed["result"] == {"echo": {"ok": True}}


async def test_lost_worker_job_is_retried_and_completed_by_another_worker(
    stack: Stack,
) -> None:
    retry_policy = {
        "max_attempts": 3,
        "strategy": "FIXED",
        "initial_delay_seconds": 0.5,
        "max_delay_seconds": 5,
        "backoff_multiplier": 2,
        "jitter": 0,
    }
    async with stack.client() as client:
        queue = await create_queue(client, default_retry_policy=retry_policy)
        await start_worker(stack, "worker-a", concurrency=1)
        await start_worker(stack, "worker-b", concurrency=1)
        await registered_workers(client, {"worker-a", "worker-b"})

        job = await submit(client, queue["id"], task_type="examples.recoverable")
        await wait_for_job(client, job["id"], {"RUNNING"})

        assignment = (await assignments_for(uuid.UUID(job["id"])))[0]
        async with AsyncSessionLocal() as session:
            owner = await session.get(Worker, assignment.worker_id)
        assert owner is not None
        stack.workers[owner.name].process.kill()
        await stack.workers[owner.name].process.wait()

        completed = await wait_for_job(client, job["id"], {"COMPLETED"}, timeout=35)
        assert completed["attempt_count"] == 2
        assert completed["result"] == {"attempt": 2, "recovered": True}

        history = await assignments_for(uuid.UUID(job["id"]))
        assert {item.status for item in history} == {
            AssignmentStatus.EXPIRED,
            AssignmentStatus.COMPLETED,
        }
        assert len({item.worker_id for item in history}) == 2


async def test_workflow_steps_execute_through_independent_workers(stack: Stack) -> None:
    async with stack.client() as client:
        queue = await create_queue(client)
        await start_worker(stack, "worker-a", concurrency=2)
        await start_worker(stack, "worker-b", concurrency=2)
        await registered_workers(client, {"worker-a", "worker-b"})

        definition = {
            "schema_version": 1,
            "name": f"distributed-workflow-{uuid.uuid4().hex[:6]}",
            "failure_strategy": "FAIL_FAST",
            "steps": [
                {
                    "id": "a",
                    "name": "Fetch",
                    "task_type": "examples.echo",
                    "queue_id": queue["id"],
                    "payload": {"name": "relay"},
                },
                {
                    "id": "b",
                    "name": "Transform",
                    "task_type": "examples.structured",
                    "queue_id": queue["id"],
                    "depends_on": ["a"],
                    "input_from": {"name": {"step": "a", "path": ["echo", "name"]}},
                    "payload": {"count": 2},
                },
                {
                    "id": "c",
                    "name": "Finish",
                    "task_type": "examples.echo",
                    "queue_id": queue["id"],
                    "depends_on": ["b"],
                    "payload": {"done": True},
                },
            ],
        }
        created = await client.post("/api/v1/workflows", json={"definition": definition})
        assert created.status_code == 201, created.text
        workflow_id = created.json()["id"]
        await client.post(f"/api/v1/workflows/{workflow_id}/activate")
        started = await client.post(f"/api/v1/workflows/{workflow_id}/executions", json={})
        assert started.status_code == 200, started.text
        execution_id = started.json()["id"]

        async def completed():
            response = await client.get(f"/api/v1/workflow-executions/{execution_id}")
            body = response.json()
            if body["execution"]["status"] == "COMPLETED":
                return body
            return None

        detail = await wait_for(completed, timeout=40, label="workflow completion")

        steps = {step["step_id"]: step for step in detail["steps"]}
        assert steps["b"]["output"]["greeting"] == "Hello, relay"
        assert all(step["status"] == "COMPLETED" for step in steps.values())
        job_ids = {step["job_id"] for step in steps.values()}
        assert len(job_ids) == 3
        for job_id in job_ids:
            assignments = await assignments_for(uuid.UUID(job_id))
            assert len(assignments) == 1
            assert assignments[0].status is AssignmentStatus.COMPLETED
