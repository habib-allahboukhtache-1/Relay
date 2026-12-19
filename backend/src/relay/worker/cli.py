import argparse
import asyncio
import importlib
import os
import re
import socket

import structlog

from relay.core.logging import configure_logging
from relay.observability.tracing import setup_tracing
from relay.worker.client import WorkerAPIError
from relay.worker.runtime import WorkerRuntime, WorkerRuntimeConfig
from relay.worker.tasks import TaskRegistry


def _default_worker_name() -> str:
    raw = f"worker-{socket.gethostname()}-{os.getpid()}".lower()
    cleaned = re.sub(r"[^a-z0-9_-]+", "-", raw).strip("-")
    return (cleaned or f"worker-{os.getpid()}")[:100]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="relay-worker",
        description="Run a Relay worker process.",
    )
    parser.add_argument(
        "--name",
        default=os.environ.get("RELAY_WORKER_NAME") or _default_worker_name(),
        help="Unique worker name (lowercase slug).",
    )
    parser.add_argument(
        "--url",
        default=os.environ.get("RELAY_WORKER_URL", "http://localhost:8000"),
        help="Relay control-plane base URL.",
    )
    parser.add_argument(
        "--queues",
        default=os.environ.get("RELAY_WORKER_QUEUES"),
        help="Comma-separated queue names to subscribe to.",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=int(os.environ.get("RELAY_WORKER_CONCURRENCY", "1")),
        help="Maximum simultaneous jobs (1-64).",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=float(os.environ.get("RELAY_WORKER_POLL_INTERVAL", "1.0")),
        help="Seconds to wait when no job is available.",
    )
    parser.add_argument(
        "--shutdown-timeout",
        type=float,
        default=float(os.environ.get("RELAY_WORKER_SHUTDOWN_TIMEOUT", "30")),
        help="Seconds to wait for active jobs during graceful shutdown.",
    )
    parser.add_argument(
        "--log-level",
        default=os.environ.get("RELAY_WORKER_LOG_LEVEL", "INFO"),
        help="Logging level.",
    )
    parser.add_argument(
        "--examples",
        action="store_true",
        help="Register the example tasks from relay.worker.examples.",
    )
    parser.add_argument(
        "--tasks-module",
        action="append",
        dest="task_modules",
        default=None,
        help=(
            "Import a module exposing register_tasks(registry). Repeatable. "
            "Defaults to RELAY_WORKER_TASK_MODULES (comma-separated)."
        ),
    )
    return parser


async def _run(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    raw_queues = args.queues or ""
    queues = tuple(name.strip() for name in raw_queues.split(",") if name.strip())
    if not queues:
        parser.error("At least one queue is required via --queues or RELAY_WORKER_QUEUES.")
    if not 1 <= args.concurrency <= 64:
        parser.error("--concurrency must be between 1 and 64.")

    registry = TaskRegistry()
    if args.examples:
        from relay.worker.examples import register_tasks

        register_tasks(registry)

    modules = args.task_modules
    if modules is None:
        modules = [
            item.strip()
            for item in os.environ.get("RELAY_WORKER_TASK_MODULES", "").split(",")
            if item.strip()
        ]
    for module_name in modules:
        module = importlib.import_module(module_name)
        register = getattr(module, "register_tasks", None)
        if not callable(register):
            parser.error(f"Task module '{module_name}' does not expose register_tasks(registry).")
        register(registry)
    runtime = WorkerRuntime(
        WorkerRuntimeConfig(
            name=args.name,
            base_url=args.url,
            queues=queues,
            concurrency=args.concurrency,
            poll_interval=max(0.05, args.poll_interval),
            shutdown_timeout=max(1.0, args.shutdown_timeout),
        ),
        registry,
    )
    await runtime.run()


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    configure_logging(args.log_level)
    setup_tracing("relay-worker")
    log = structlog.get_logger()
    try:
        asyncio.run(_run(args, parser))
    except KeyboardInterrupt:
        pass
    except WorkerAPIError as exc:
        log.error("worker_start_failed", error=str(exc), code=exc.code)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
