"""Reproducible Relay service/API benchmark.

Run against a disposable database:

    $env:RELAY_BENCHMARK_DATABASE_URL='postgresql+asyncpg://relay:relay_secret@127.0.0.1:5433/relay_bench'
    cd backend
    uv run python ../benchmarks/benchmark.py --label baseline

The script refuses to run without RELAY_BENCHMARK_DATABASE_URL because it
truncates Relay tables between scenarios.
"""

import argparse
import asyncio
import json
import os
import platform
import statistics
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

BENCHMARK_URL = os.environ.get("RELAY_BENCHMARK_DATABASE_URL")
if not BENCHMARK_URL:
    raise SystemExit(
        "Set RELAY_BENCHMARK_DATABASE_URL to a disposable PostgreSQL database."
    )

os.environ["RELAY_DATABASE_URL"] = BENCHMARK_URL
os.environ["RELAY_REQUIRE_API_AUTH"] = "false"
os.environ["RELAY_RATE_LIMIT_ENABLED"] = "false"
os.environ["RELAY_WEBHOOK_ALLOW_PRIVATE_NETWORKS"] = "true"

from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from relay.db.session import AsyncSessionLocal, engine  # noqa: E402
from relay.main import app  # noqa: E402
from relay.models.job import Job  # noqa: E402
from relay.models.queue import Queue  # noqa: E402
from relay.models.worker import Worker  # noqa: E402
from relay.schemas.jobs import JobCreate  # noqa: E402
from relay.schemas.assignments import AssignmentComplete  # noqa: E402
from relay.schemas.queues import QueueCreate
from relay.schemas.schedules import ScheduleCreate  # noqa: E402
from relay.schemas.workers import WorkerHeartbeat, WorkerRegister  # noqa: E402
from relay.schemas.workflows import (
    WorkflowCreate,
    WorkflowDefinition,
    WorkflowExecutionCreate,
    WorkflowStepDefinition,
)  # noqa: E402
from relay.services.assignments import AssignmentService  # noqa: E402
from relay.services.jobs import JobService  # noqa: E402
from relay.services.queues import QueueService  # noqa: E402
from relay.services.scheduling import ScheduleRunner, ScheduleService  # noqa: E402
from relay.services.workers import WorkerService  # noqa: E402
from relay.services.workflows import WorkflowService  # noqa: E402

TABLES = (
    "job_assignments, dead_letter_entries, job_dependencies, webhook_deliveries, "
    "webhook_endpoints, api_keys, alert_notifications, alert_instances, alert_rules, "
    "api_request_rollups, service_heartbeats, trace_spans, job_logs, "
    "worker_queue_subscriptions, workers, schedule_executions, schedules, "
    "workflow_step_executions, workflow_executions, workflow_versions, workflows, jobs, queues"
)


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round(fraction * (len(ordered) - 1))))
    return ordered[index]


def summarize(samples: list[float]) -> dict[str, float]:
    return {
        "count": len(samples),
        "mean_ms": round(statistics.fmean(samples), 3) if samples else 0,
        "p50_ms": round(percentile(samples, 0.50), 3),
        "p95_ms": round(percentile(samples, 0.95), 3),
        "p99_ms": round(percentile(samples, 0.99), 3),
        "min_ms": round(min(samples), 3) if samples else 0,
        "max_ms": round(max(samples), 3) if samples else 0,
    }


async def clean() -> None:
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE TABLE {TABLES} RESTART IDENTITY CASCADE"))


async def make_queue(session, name: str) -> Queue:
    return await QueueService(session).create(QueueCreate(name=name))


async def make_worker(session, name: str = "bench-worker", concurrency: int = 64) -> Worker:
    worker, _ = await WorkerService(session).register(
        WorkerRegister(
            name=name,
            hostname="benchmark",
            version="0.1.0",
            supported_queues=["bench"],
            max_concurrency=concurrency,
        )
    )
    return worker


async def timed(operation) -> float:
    started = time.perf_counter()
    await operation()
    return (time.perf_counter() - started) * 1000


async def benchmark_engine() -> dict[str, dict[str, float]]:
    results: dict[str, dict[str, float]] = {}
    count = 50

    async with AsyncSessionLocal() as session:
        await session.commit(); await clean()
        queue = await make_queue(session, "bench")
        worker = await make_worker(session)
        job_service = JobService(session)
        assignment_service = AssignmentService(session)

        submission: list[float] = []
        for index in range(count):
            submission.append(
                await timed(
                    lambda index=index: job_service.submit(
                        JobCreate(
                            name=f"bench-{index}",
                            task_type="bench.task",
                            queue_id=queue.id,
                            payload={"index": index},
                        )
                    )
                )
            )
        results["job_submit_sequential"] = summarize(submission)

        claim: list[float] = []
        claimed = []
        for _ in range(count):
            started = time.perf_counter()
            result = await assignment_service.claim(worker.id)
            claim.append((time.perf_counter() - started) * 1000)
            claimed.append(result)
        results["job_claim_sequential"] = summarize(claim)

        complete: list[float] = []
        for result in claimed:
            assert result is not None
            complete.append(
                await timed(
                    lambda result=result: assignment_service.complete(
                        worker.id,
                        result.assignment.id,
                        AssignmentComplete(fencing_token=result.assignment.fencing_token),
                    )
                )
            )
        results["job_complete_sequential"] = summarize(complete)

        cancellation: list[float] = []
        for index in range(count):
            job = await job_service.submit(
                JobCreate(
                    name=f"cancel-{index}",
                    task_type="bench.task",
                    queue_id=queue.id,
                )
            )
            cancellation.append(await timed(lambda job=job: job_service.cancel(job.id)))
        results["job_cancel_sequential"] = summarize(cancellation)

        concurrency = 10
        await session.commit(); await clean()
        queue = await make_queue(session, "bench")

        async def submit_one(index: int) -> float:
            async with AsyncSessionLocal() as own:
                service = JobService(own)
                started = time.perf_counter()
                await service.submit(
                    JobCreate(
                        name=f"concurrent-{index}",
                        task_type="bench.task",
                        queue_id=queue.id,
                    )
                )
                return (time.perf_counter() - started) * 1000

        concurrent = await asyncio.gather(
            *(submit_one(index) for index in range(concurrency * 5))
        )
        results["job_submit_concurrency_10"] = summarize(list(concurrent))

        await session.commit(); await clean()
        await make_queue(session, "bench")
        registration: list[float] = []
        for index in range(20):
            registration.append(
                await timed(lambda index=index: make_worker(session, f"bench-worker-{index}"))
            )
        results["worker_registration"] = summarize(registration)

        worker = await make_worker(session, "heartbeat-worker")
        heartbeat: list[float] = []
        for _ in range(100):
            heartbeat.append(
                await timed(lambda: WorkerService(session).heartbeat(worker.id, WorkerHeartbeat()))
            )
        results["worker_heartbeat"] = summarize(heartbeat)

    return results


async def benchmark_scheduler_and_workflow() -> dict[str, dict[str, float]]:
    results: dict[str, dict[str, float]] = {}
    async with AsyncSessionLocal() as session:
        await session.commit(); await clean()
        queue = await make_queue(session, "bench")
        schedule_service = ScheduleService(session)
        schedules = []
        for index in range(20):
            schedules.append(
                await schedule_service.create(
                    ScheduleCreate(
                        name=f"bench-schedule-{index}",
                        queue_id=queue.id,
                        task_type="bench.task",
                        kind="INTERVAL",
                        interval_seconds=60,
                    )
                )
            )
        for schedule in schedules:
            schedule.next_run_at = datetime.now(UTC) - timedelta(seconds=1)
        await session.commit()
        results["schedule_runner_20_due"] = summarize(
            [await timed(lambda: ScheduleRunner(session).run_due())]
        )

        workflow_service = WorkflowService(session)
        prepared = []
        for _ in range(10):
            workflow = await workflow_service.create(
                WorkflowCreate(
                    definition=WorkflowDefinition(
                        name=f"bench-workflow-{uuid.uuid4().hex[:8]}",
                        steps=[
                            WorkflowStepDefinition(
                                id="step",
                                name="Step",
                                task_type="bench.task",
                                queue_id=queue.id,
                            )
                        ],
                    )
                )
            )
            await workflow_service.activate(workflow.id)
            prepared.append(workflow)
        startup: list[float] = []
        for workflow in prepared:
            startup.append(
                await timed(
                    lambda workflow=workflow: workflow_service.start_execution(
                        workflow.id, WorkflowExecutionCreate()
                    )
                )
            )
        results["workflow_startup"] = summarize(startup)
    return results


async def benchmark_api() -> dict[str, dict[str, float]]:
    results: dict[str, dict[str, float]] = {}
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://bench") as client:
        for path, label in (
            ("/health/live", "api_health"),
            ("/api/v1/jobs?limit=20", "api_jobs_list"),
            ("/api/v1/observability/overview", "api_observability_overview"),
            ("/metrics", "api_metrics_exposition"),
        ):
            samples: list[float] = []
            for _ in range(60):
                started = time.perf_counter()
                response = await client.get(path)
                samples.append((time.perf_counter() - started) * 1000)
                assert response.status_code in {200, 401, 503}, (path, response.status_code)
            results[label] = summarize(samples)
    return results


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="run")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    started = time.perf_counter()
    async with AsyncSessionLocal() as session:
        database_version = (await session.execute(text("SELECT version()"))).scalar()

    engine_results = await benchmark_engine()
    scheduler_results = await benchmark_scheduler_and_workflow()
    api_results = await benchmark_api()
    await engine.dispose()

    report = {
        "label": args.label,
        "generated_at": datetime.now(UTC).isoformat(),
        "duration_seconds": round(time.perf_counter() - started, 2),
        "environment": {
            "platform": platform.platform(),
            "python": sys.version,
            "cpu_count": os.cpu_count(),
            "database": database_version,
            "database_url_host": BENCHMARK_URL.split("@")[-1].split("/")[0],
            "dataset_notes": "Disposable benchmark database; tables truncated between scenarios.",
        },
        "results": {**engine_results, **scheduler_results, **api_results},
    }
    output = (
        Path(args.output)
        if args.output
        else Path(__file__).parent / "results" / f"{args.label}.json"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"\nRelay benchmark [{args.label}] in {report['duration_seconds']}s")
    print(f"{'scenario':36} {'n':>4} {'mean ms':>9} {'p50':>8} {'p95':>8} {'p99':>8}")
    for name, values in report["results"].items():
        print(
            f"{name:36} {values['count']:>4} {values['mean_ms']:>9} "
            f"{values['p50_ms']:>8} {values['p95_ms']:>8} {values['p99_ms']:>8}"
        )
    print(f"\nSaved to {output}")


if __name__ == "__main__":
    asyncio.run(main())
