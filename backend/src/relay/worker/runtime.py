import asyncio
import inspect
import json
import signal
import socket
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import structlog
from pydantic import ValidationError

from relay import __version__
from relay.schemas.assignments import AssignmentComplete, AssignmentFailure, ClaimedJob
from relay.schemas.workers import WorkerRegister
from relay.worker.client import WorkerAPIClient, WorkerAPIError
from relay.worker.tasks import TaskContext, TaskFailed, TaskRegistry

logger = structlog.get_logger()

MAX_RESULT_BYTES = 256 * 1024


@dataclass(frozen=True)
class WorkerRuntimeConfig:
    name: str
    base_url: str
    queues: tuple[str, ...]
    concurrency: int = 1
    poll_interval: float = 1.0
    shutdown_timeout: float = 30.0
    version: str = __version__
    hostname: str = field(default_factory=socket.gethostname)


class WorkerRuntime:
    def __init__(
        self,
        config: WorkerRuntimeConfig,
        registry: TaskRegistry,
        client: WorkerAPIClient | None = None,
    ) -> None:
        self.config = config
        self.registry = registry
        self.client = client or WorkerAPIClient(config.base_url)
        self._active: dict[uuid.UUID, asyncio.Task[None]] = {}
        self._heartbeat_task: asyncio.Task[None] | None = None
        self._heartbeat_interval = 10.0
        self._draining = False
        self._shutdown = False
        self._worker_id: uuid.UUID | None = None

    def request_shutdown(self) -> None:
        self._shutdown = True
        self._draining = True

    async def run(self) -> None:
        try:
            registration = await self.client.register(
                WorkerRegister(
                    name=self.config.name,
                    hostname=self.config.hostname,
                    version=self.config.version,
                    supported_queues=list(self.config.queues),
                    max_concurrency=self.config.concurrency,
                    metadata={"runtime": "relay-worker"},
                )
            )
        except Exception:
            await self.client.close()
            raise
        self._worker_id = registration.worker_id
        self._heartbeat_interval = registration.heartbeat_interval_seconds
        logger.info(
            "worker_registered",
            worker_id=str(registration.worker_id),
            worker_name=registration.name,
            queues=registration.supported_queues,
            max_concurrency=registration.max_concurrency,
            task_types=list(self.registry.task_types),
        )

        self._install_signal_handlers()
        self._heartbeat_task = asyncio.create_task(self._heartbeat_loop(), name="worker-heartbeat")
        try:
            await self._claim_loop()
        except asyncio.CancelledError:
            self.request_shutdown()
            raise
        finally:
            await self._shutdown_runtime()

    async def _heartbeat_loop(self) -> None:
        while True:
            try:
                response = await self.client.heartbeat()
                if response.drain_requested and not self._draining:
                    logger.info("worker_drain_requested")
                    self._draining = True
            except WorkerAPIError as exc:
                if exc.status_code == 401:
                    logger.error("worker_authentication_lost", error=str(exc))
                    self.request_shutdown()
                    return
                logger.warning("worker_heartbeat_failed", error=str(exc))
            except Exception:
                logger.exception("worker_heartbeat_error")
            await asyncio.sleep(self._heartbeat_interval)

    async def _claim_loop(self) -> None:
        while not self._shutdown:
            if self._draining:
                if not self._active:
                    return
                await asyncio.sleep(0.1)
                continue

            if len(self._active) >= self.config.concurrency:
                await asyncio.sleep(0.05)
                continue

            try:
                claimed = await self.client.claim()
            except WorkerAPIError as exc:
                if exc.status_code == 401:
                    logger.error("worker_authentication_lost", error=str(exc))
                    self.request_shutdown()
                    return
                logger.warning("worker_claim_failed", error=str(exc))
                await asyncio.sleep(self.config.poll_interval)
                continue

            if claimed is None:
                await asyncio.sleep(self.config.poll_interval)
                continue

            task = asyncio.create_task(self._execute(claimed), name=f"job-{claimed.job.id}")
            self._active[claimed.assignment_id] = task

            def discard(
                _: asyncio.Task[None], assignment_id: uuid.UUID = claimed.assignment_id
            ) -> None:
                self._active.pop(assignment_id, None)

            task.add_done_callback(discard)
            logger.info(
                "job_claimed",
                job_id=str(claimed.job.id),
                assignment_id=str(claimed.assignment_id),
                task_type=claimed.job.task_type,
                priority=claimed.job.priority,
            )

    async def _execute(self, claimed: ClaimedJob) -> None:
        job = claimed.job
        bound_logger = logger.bind(
            job_id=str(job.id),
            assignment_id=str(claimed.assignment_id),
            task_type=job.task_type,
        )
        context = TaskContext(
            job_id=job.id,
            assignment_id=claimed.assignment_id,
            task_type=job.task_type,
            payload=job.payload,
            metadata=job.metadata,
            worker_name=self.config.name,
            logger=bound_logger,
        )
        started = time.perf_counter()
        try:
            handler = self.registry.handler_for(job.task_type)
            if handler is None:
                raise TaskFailed(
                    "handler_not_found",
                    f"No task handler is registered for '{job.task_type}'.",
                )
            outcome = handler(context)
            if inspect.isawaitable(outcome):
                outcome = await outcome
            self._ensure_reportable_result(outcome)
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            await self.client.complete(
                claimed.assignment_id,
                AssignmentComplete(
                    fencing_token=claimed.fencing_token,
                    result=outcome,
                    execution_metadata={"duration_ms": duration_ms},
                ),
            )
            bound_logger.info("job_completed", duration_ms=duration_ms)
        except TaskFailed as exc:
            await self._report_failure(
                claimed,
                started,
                code=exc.code,
                message=exc.message,
                details=exc.details,
                failure_reason="task_failed",
            )
        except ValidationError as exc:
            await self._report_failure(
                claimed,
                started,
                code="invalid_payload",
                message="The job payload could not be validated.",
                details={
                    "errors": [
                        {
                            "location": list(error.get("loc", ())),
                            "message": error.get("msg", "Invalid value"),
                            "type": error.get("type", "value_error"),
                        }
                        for error in exc.errors(include_url=False)
                    ]
                },
                failure_reason="invalid_payload",
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            bound_logger.exception("job_handler_crashed")
            await self._report_failure(
                claimed,
                started,
                code="handler_exception",
                message=str(exc) or type(exc).__name__,
                details={"exception_type": type(exc).__name__},
                failure_reason="handler_exception",
            )

    async def _report_failure(
        self,
        claimed: ClaimedJob,
        started: float,
        *,
        code: str,
        message: str,
        details: dict[str, Any] | None,
        failure_reason: str,
    ) -> None:
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        error: dict[str, Any] = {"code": code, "message": message}
        if details:
            error["details"] = details
        try:
            await self.client.fail(
                claimed.assignment_id,
                AssignmentFailure(
                    fencing_token=claimed.fencing_token,
                    error=error,
                    failure_reason=failure_reason,
                    execution_metadata={"duration_ms": duration_ms},
                ),
            )
            logger.info(
                "job_failure_reported",
                assignment_id=str(claimed.assignment_id),
                failure_reason=failure_reason,
                duration_ms=duration_ms,
            )
        except WorkerAPIError as exc:
            logger.error(
                "job_failure_report_rejected",
                assignment_id=str(claimed.assignment_id),
                error=str(exc),
            )
        except Exception:
            logger.exception(
                "job_failure_report_error",
                assignment_id=str(claimed.assignment_id),
            )

    def _ensure_reportable_result(self, outcome: Any) -> None:
        try:
            encoded = json.dumps(outcome, ensure_ascii=False).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise TaskFailed(
                "invalid_result",
                "The task returned a value that is not JSON serializable.",
                {"error": str(exc)},
            ) from exc
        if len(encoded) > MAX_RESULT_BYTES:
            raise TaskFailed(
                "result_too_large",
                f"The task result exceeds {MAX_RESULT_BYTES} bytes.",
                {"bytes": len(encoded)},
            )

    async def _shutdown_runtime(self) -> None:
        self._shutdown = True
        self._draining = True

        active = list(self._active.values())
        if active:
            _, pending = await asyncio.wait(active, timeout=self.config.shutdown_timeout)
            for task in pending:
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)

        if self._heartbeat_task is not None:
            self._heartbeat_task.cancel()
            await asyncio.gather(self._heartbeat_task, return_exceptions=True)

        try:
            await self.client.deregister()
            logger.info("worker_deregistered", worker_id=str(self._worker_id))
        except WorkerAPIError as exc:
            logger.warning("worker_deregistration_failed", error=str(exc))
        except Exception:
            logger.exception("worker_deregistration_error")
        finally:
            await self.client.close()

    def _install_signal_handlers(self) -> None:
        loop = asyncio.get_running_loop()
        for handled_signal in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(handled_signal, self.request_shutdown)
            except (NotImplementedError, RuntimeError):
                # Windows event loops do not support add_signal_handler.
                continue
