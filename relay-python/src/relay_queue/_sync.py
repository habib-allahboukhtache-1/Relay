import time
from collections.abc import Iterator, Sequence
from typing import Any
from uuid import UUID

import httpx

from relay_queue.errors import (
    RelayAPIError,
    RelayAuthenticationError,
    RelayAuthorizationError,
    RelayConflictError,
    RelayNetworkError,
    RelayNotFoundError,
    RelayRateLimitError,
    RelayServerError,
    RelayTimeoutError,
    RelayValidationError,
)
from relay_queue.models import (
    ApiKey,
    ApiKeyCreated,
    Assignment,
    DeadLetter,
    Job,
    Page,
    Queue,
    QueueStats,
    Schedule,
    ScheduleExecution,
    Webhook,
    WebhookCreated,
    WebhookDelivery,
    Worker,
    Workflow,
    WorkflowExecution,
    WorkflowExecutionDetail,
    WorkflowStepExecution,
)


def _params(**values: Any) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None}


def _error(response: httpx.Response) -> RelayAPIError:
    try:
        problem = response.json()
    except ValueError:
        problem = {}
    code = str(problem.get("code", "api_error"))
    detail = str(problem.get("detail", response.text or "Relay request failed."))
    common = {
        "request_id": problem.get("request_id"),
        "errors": problem.get("errors"),
        "retry_after": int(response.headers["Retry-After"])
        if response.headers.get("Retry-After", "").isdigit()
        else None,
    }
    status = response.status_code
    if status == 401:
        return RelayAuthenticationError(status, code, detail, **common)
    if status == 403:
        return RelayAuthorizationError(status, code, detail, **common)
    if status == 404:
        return RelayNotFoundError(status, code, detail, **common)
    if status == 409:
        return RelayConflictError(status, code, detail, **common)
    if status == 422:
        return RelayValidationError(status, code, detail, **common)
    if status == 429:
        return RelayRateLimitError(status, code, detail, **common)
    if status >= 500:
        return RelayServerError(status, code, detail, **common)
    return RelayAPIError(status, code, detail, **common)


class Relay:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str = "http://localhost:8000",
        timeout: float = 10.0,
        max_retries: int = 2,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        headers = {"User-Agent": "relay-python/0.1.0"}
        if api_key:
            headers["X-API-Key"] = api_key
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            headers=headers,
            transport=transport,
        )
        self.max_retries = max_retries
        self.jobs = JobsResource(self)
        self.queues = QueuesResource(self)
        self.workers = WorkersResource(self)
        self.schedules = SchedulesResource(self)
        self.workflows = WorkflowsResource(self)
        self.workflow_executions = WorkflowExecutionsResource(self)
        self.attempts = AttemptsResource(self)
        self.dead_letters = DeadLettersResource(self)
        self.webhooks = WebhooksResource(self)
        self.api_keys = ApiKeysResource(self)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "Relay":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> Any:
        retry_safe = method in {"GET", "HEAD"} or idempotency_key is not None
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else None
        for attempt in range(self.max_retries + 1):
            try:
                response = self._client.request(
                    method, path, params=params, json=json, headers=headers
                )
            except httpx.TimeoutException as exc:
                if retry_safe and attempt < self.max_retries:
                    time.sleep(min(2**attempt, 5))
                    continue
                raise RelayTimeoutError("Relay request timed out.", cause=exc) from exc
            except httpx.HTTPError as exc:
                if retry_safe and attempt < self.max_retries:
                    time.sleep(min(2**attempt, 5))
                    continue
                raise RelayNetworkError("Relay could not be reached.", cause=exc) from exc

            if (response.status_code == 429 or response.status_code >= 500) and retry_safe:
                if attempt < self.max_retries:
                    retry_after = response.headers.get("Retry-After")
                    time.sleep(
                        int(retry_after)
                        if retry_after and retry_after.isdigit()
                        else min(2**attempt, 5)
                    )
                    continue
            if response.is_success:
                return response.json() if response.content else None
            raise _error(response)
        raise RelayAPIError(0, "retry_exhausted", "Relay retries were exhausted.")


class JobsResource:
    def __init__(self, relay: Relay) -> None:
        self._relay = relay

    def create(
        self,
        *,
        task_type: str,
        queue_id: UUID | str,
        payload: Any = None,
        name: str | None = None,
        priority: int | None = None,
        scheduled_at: str | None = None,
        timeout_seconds: int | None = None,
        retry_policy: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> Job:
        body = _params(
            name=name or task_type,
            task_type=task_type,
            queue_id=str(queue_id),
            payload=payload if payload is not None else {},
            priority=priority,
            scheduled_at=scheduled_at,
            timeout_seconds=timeout_seconds,
            retry_policy=retry_policy,
            metadata=metadata,
        )
        return Job.model_validate(
            self._relay._request(
                "POST", "/api/v1/jobs", json=body, idempotency_key=idempotency_key
            )
        )

    def get(self, job_id: UUID | str) -> Job:
        return Job.model_validate(self._relay._request("GET", f"/api/v1/jobs/{job_id}"))

    def list(
        self,
        *,
        status: str | None = None,
        queue_id: UUID | str | None = None,
        priority: int | None = None,
        q: str | None = None,
        order_by: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> Page[Job]:
        return Page[Job].model_validate(
            self._relay._request(
                "GET",
                "/api/v1/jobs",
                params=_params(
                    status=status,
                    queue_id=str(queue_id) if queue_id else None,
                    priority=priority,
                    q=q,
                    order_by=order_by,
                    limit=limit,
                    offset=offset,
                ),
            )
        )

    def list_iter(self, **filters: Any) -> Iterator[Job]:
        limit = int(filters.pop("limit", 100))
        offset = 0
        while True:
            page = self.list(limit=limit, offset=offset, **filters)
            yield from page.items
            if len(page.items) < limit:
                return
            offset += limit

    def cancel(self, job_id: UUID | str) -> Job:
        return Job.model_validate(
            self._relay._request("POST", f"/api/v1/jobs/{job_id}/cancel")
        )

    def update_retry_policy(self, job_id: UUID | str, retry_policy: dict[str, Any]) -> Job:
        return Job.model_validate(
            self._relay._request(
                "PATCH",
                f"/api/v1/jobs/{job_id}/retry-policy",
                json={"retry_policy": retry_policy},
            )
        )

    def attempts(
        self, job_id: UUID | str, *, limit: int = 20, offset: int = 0
    ) -> Page[Assignment]:
        return Page[Assignment].model_validate(
            self._relay._request(
                "GET",
                f"/api/v1/jobs/{job_id}/attempts",
                params={"limit": limit, "offset": offset},
            )
        )

    def attempt(self, job_id: UUID | str, attempt_id: UUID | str) -> Assignment:
        return Assignment.model_validate(
            self._relay._request(
                "GET", f"/api/v1/jobs/{job_id}/attempts/{attempt_id}"
            )
        )


class QueuesResource:
    def __init__(self, relay: Relay) -> None:
        self._relay = relay

    def create(self, name: str, **options: Any) -> Queue:
        return Queue.model_validate(
            self._relay._request(
                "POST", "/api/v1/queues", json={"name": name, **options}
            )
        )

    def get(self, queue_id: UUID | str) -> Queue:
        return Queue.model_validate(
            self._relay._request("GET", f"/api/v1/queues/{queue_id}")
        )

    def list(self, *, limit: int = 20, offset: int = 0) -> Page[Queue]:
        return Page[Queue].model_validate(
            self._relay._request(
                "GET", "/api/v1/queues", params={"limit": limit, "offset": offset}
            )
        )

    def update(self, queue_id: UUID | str, **changes: Any) -> Queue:
        return Queue.model_validate(
            self._relay._request(
                "PATCH", f"/api/v1/queues/{queue_id}", json=changes
            )
        )

    def activate(self, queue_id: UUID | str) -> Queue:
        return Queue.model_validate(
            self._relay._request("POST", f"/api/v1/queues/{queue_id}/activate")
        )

    def deactivate(self, queue_id: UUID | str) -> Queue:
        return Queue.model_validate(
            self._relay._request("POST", f"/api/v1/queues/{queue_id}/deactivate")
        )

    def stats(self, queue_id: UUID | str) -> QueueStats:
        return QueueStats.model_validate(
            self._relay._request("GET", f"/api/v1/queues/{queue_id}/stats")
        )

    def jobs(
        self, queue_id: UUID | str, *, status: str | None = None, limit: int = 20, offset: int = 0
    ) -> Page[Job]:
        return Page[Job].model_validate(
            self._relay._request(
                "GET",
                f"/api/v1/queues/{queue_id}/jobs",
                params=_params(status=status, limit=limit, offset=offset),
            )
        )


class WorkersResource:
    def __init__(self, relay: Relay) -> None:
        self._relay = relay

    def list(self, *, status: str | None = None, limit: int = 20, offset: int = 0) -> Page[Worker]:
        return Page[Worker].model_validate(
            self._relay._request(
                "GET",
                "/api/v1/workers",
                params=_params(status=status, limit=limit, offset=offset),
            )
        )

    def get(self, worker_id: UUID | str) -> Worker:
        return Worker.model_validate(
            self._relay._request("GET", f"/api/v1/workers/{worker_id}")
        )

    def drain(self, worker_id: UUID | str) -> Worker:
        return Worker.model_validate(
            self._relay._request("POST", f"/api/v1/workers/{worker_id}/drain")
        )

    def deregister(self, worker_id: UUID | str) -> Worker:
        return Worker.model_validate(
            self._relay._request("POST", f"/api/v1/workers/{worker_id}/deregister")
        )

    def assignments(
        self, worker_id: UUID | str, *, status: str | None = None, limit: int = 20, offset: int = 0
    ) -> Page[Assignment]:
        return Page[Assignment].model_validate(
            self._relay._request(
                "GET",
                f"/api/v1/workers/{worker_id}/assignments",
                params=_params(status=status, limit=limit, offset=offset),
            )
        )


class SchedulesResource:
    def __init__(self, relay: Relay) -> None:
        self._relay = relay

    def create(self, **definition: Any) -> Schedule:
        return Schedule.model_validate(
            self._relay._request("POST", "/api/v1/schedules", json=definition)
        )

    def get(self, schedule_id: UUID | str) -> Schedule:
        return Schedule.model_validate(
            self._relay._request("GET", f"/api/v1/schedules/{schedule_id}")
        )

    def list(self, *, limit: int = 20, offset: int = 0) -> Page[Schedule]:
        return Page[Schedule].model_validate(
            self._relay._request(
                "GET", "/api/v1/schedules", params={"limit": limit, "offset": offset}
            )
        )

    def update(self, schedule_id: UUID | str, **changes: Any) -> Schedule:
        return Schedule.model_validate(
            self._relay._request(
                "PATCH", f"/api/v1/schedules/{schedule_id}", json=changes
            )
        )

    def enable(self, schedule_id: UUID | str) -> Schedule:
        return Schedule.model_validate(
            self._relay._request("POST", f"/api/v1/schedules/{schedule_id}/enable")
        )

    def disable(self, schedule_id: UUID | str) -> Schedule:
        return Schedule.model_validate(
            self._relay._request("POST", f"/api/v1/schedules/{schedule_id}/disable")
        )

    def archive(self, schedule_id: UUID | str) -> Schedule:
        return Schedule.model_validate(
            self._relay._request("DELETE", f"/api/v1/schedules/{schedule_id}")
        )

    def next_occurrences(self, schedule_id: UUID | str, *, count: int = 5) -> Sequence[str]:
        data = self._relay._request(
            "GET",
            f"/api/v1/schedules/{schedule_id}/next-occurrences",
            params={"count": count},
        )
        return list(data["occurrences"])

    def executions(
        self, schedule_id: UUID | str, *, limit: int = 20, offset: int = 0
    ) -> Page[ScheduleExecution]:
        return Page[ScheduleExecution].model_validate(
            self._relay._request(
                "GET",
                f"/api/v1/schedules/{schedule_id}/executions",
                params={"limit": limit, "offset": offset},
            )
        )


class WorkflowsResource:
    def __init__(self, relay: Relay) -> None:
        self._relay = relay

    def validate(self, definition: dict[str, Any]) -> dict[str, Any]:
        return self._relay._request(
            "POST", "/api/v1/workflows/validate", json={"definition": definition}
        )

    def create(self, definition: dict[str, Any], *, metadata: dict[str, Any] | None = None) -> Workflow:
        return Workflow.model_validate(
            self._relay._request(
                "POST",
                "/api/v1/workflows",
                json={"definition": definition, "metadata": metadata},
            )
        )

    def get(self, workflow_id: UUID | str) -> Workflow:
        return Workflow.model_validate(
            self._relay._request("GET", f"/api/v1/workflows/{workflow_id}")
        )

    def list(self, *, limit: int = 20, offset: int = 0) -> Page[Workflow]:
        return Page[Workflow].model_validate(
            self._relay._request(
                "GET", "/api/v1/workflows", params={"limit": limit, "offset": offset}
            )
        )

    def activate(self, workflow_id: UUID | str) -> Workflow:
        return Workflow.model_validate(
            self._relay._request("POST", f"/api/v1/workflows/{workflow_id}/activate")
        )

    def create_version(self, workflow_id: UUID | str, definition: dict[str, Any]) -> dict[str, Any]:
        return self._relay._request(
            "POST",
            f"/api/v1/workflows/{workflow_id}/versions",
            json={"definition": definition},
        )

    def start_execution(
        self,
        workflow_id: UUID | str,
        *,
        version: int | None = None,
        parameters: dict[str, Any] | None = None,
    ) -> WorkflowExecution:
        return WorkflowExecution.model_validate(
            self._relay._request(
                "POST",
                f"/api/v1/workflows/{workflow_id}/executions",
                json={"version": version, "parameters": parameters or {}},
            )
        )

    def executions(
        self, workflow_id: UUID | str, *, limit: int = 20, offset: int = 0
    ) -> Page[WorkflowExecution]:
        return Page[WorkflowExecution].model_validate(
            self._relay._request(
                "GET",
                f"/api/v1/workflows/{workflow_id}/executions",
                params={"limit": limit, "offset": offset},
            )
        )

    def graph(self, workflow_id: UUID | str, *, execution_id: UUID | str | None = None) -> dict[str, Any]:
        return self._relay._request(
            "GET",
            f"/api/v1/workflows/{workflow_id}/graph",
            params=_params(execution_id=str(execution_id) if execution_id else None),
        )

    def pause(self, workflow_id: UUID | str, *, execution_id: UUID | str | None = None) -> WorkflowExecution:
        return WorkflowExecution.model_validate(
            self._relay._request(
                "POST",
                f"/api/v1/workflows/{workflow_id}/pause",
                params=_params(execution_id=str(execution_id) if execution_id else None),
            )
        )

    def resume(self, workflow_id: UUID | str, *, execution_id: UUID | str | None = None) -> WorkflowExecution:
        return WorkflowExecution.model_validate(
            self._relay._request(
                "POST",
                f"/api/v1/workflows/{workflow_id}/resume",
                params=_params(execution_id=str(execution_id) if execution_id else None),
            )
        )

    def cancel(self, workflow_id: UUID | str, *, execution_id: UUID | str | None = None) -> WorkflowExecution:
        return WorkflowExecution.model_validate(
            self._relay._request(
                "POST",
                f"/api/v1/workflows/{workflow_id}/cancel",
                params=_params(execution_id=str(execution_id) if execution_id else None),
            )
        )


class WorkflowExecutionsResource:
    def __init__(self, relay: Relay) -> None:
        self._relay = relay

    def get(self, execution_id: UUID | str) -> WorkflowExecutionDetail:
        return WorkflowExecutionDetail.model_validate(
            self._relay._request("GET", f"/api/v1/workflow-executions/{execution_id}")
        )

    def steps(self, execution_id: UUID | str) -> list[WorkflowStepExecution]:
        data = self._relay._request(
            "GET", f"/api/v1/workflow-executions/{execution_id}/steps"
        )
        return [WorkflowStepExecution.model_validate(item) for item in data]


class AttemptsResource:
    def __init__(self, relay: Relay) -> None:
        self._relay = relay

    def list_for_job(self, job_id: UUID | str, *, limit: int = 20, offset: int = 0) -> Page[Assignment]:
        return Page[Assignment].model_validate(
            self._relay._request(
                "GET",
                f"/api/v1/jobs/{job_id}/attempts",
                params={"limit": limit, "offset": offset},
            )
        )

    def get(self, job_id: UUID | str, attempt_id: UUID | str) -> Assignment:
        return Assignment.model_validate(
            self._relay._request(
                "GET", f"/api/v1/jobs/{job_id}/attempts/{attempt_id}"
            )
        )


class DeadLettersResource:
    def __init__(self, relay: Relay) -> None:
        self._relay = relay

    def list(self, *, reason: str | None = None, limit: int = 20, offset: int = 0) -> Page[DeadLetter]:
        return Page[DeadLetter].model_validate(
            self._relay._request(
                "GET",
                "/api/v1/dead-letters",
                params=_params(reason=reason, limit=limit, offset=offset),
            )
        )

    def get(self, entry_id: UUID | str) -> dict[str, Any]:
        return self._relay._request("GET", f"/api/v1/dead-letters/{entry_id}")

    def requeue(self, entry_id: UUID | str) -> dict[str, Any]:
        return self._relay._request("POST", f"/api/v1/dead-letters/{entry_id}/requeue")

    def discard(self, entry_id: UUID | str, *, confirm: bool, reason: str | None = None) -> DeadLetter:
        return DeadLetter.model_validate(
            self._relay._request(
                "POST",
                f"/api/v1/dead-letters/{entry_id}/discard",
                json={"confirm": confirm, "reason": reason},
            )
        )


class WebhooksResource:
    def __init__(self, relay: Relay) -> None:
        self._relay = relay

    def create(self, **definition: Any) -> WebhookCreated:
        return WebhookCreated.model_validate(
            self._relay._request("POST", "/api/v1/webhooks", json=definition)
        )

    def list(self, *, limit: int = 20, offset: int = 0) -> Page[Webhook]:
        return Page[Webhook].model_validate(
            self._relay._request(
                "GET", "/api/v1/webhooks", params={"limit": limit, "offset": offset}
            )
        )

    def get(self, webhook_id: UUID | str) -> Webhook:
        return Webhook.model_validate(
            self._relay._request("GET", f"/api/v1/webhooks/{webhook_id}")
        )

    def update(self, webhook_id: UUID | str, **changes: Any) -> Webhook:
        return Webhook.model_validate(
            self._relay._request("PATCH", f"/api/v1/webhooks/{webhook_id}", json=changes)
        )

    def delete(self, webhook_id: UUID | str) -> Webhook:
        return Webhook.model_validate(
            self._relay._request("DELETE", f"/api/v1/webhooks/{webhook_id}")
        )

    def rotate_secret(self, webhook_id: UUID | str) -> dict[str, Any]:
        return self._relay._request(
            "POST", f"/api/v1/webhooks/{webhook_id}/rotate-secret"
        )

    def deliveries(
        self, webhook_id: UUID | str, *, status: str | None = None, limit: int = 20, offset: int = 0
    ) -> Page[WebhookDelivery]:
        return Page[WebhookDelivery].model_validate(
            self._relay._request(
                "GET",
                f"/api/v1/webhooks/{webhook_id}/deliveries",
                params=_params(status=status, limit=limit, offset=offset),
            )
        )

    def delivery(self, delivery_id: UUID | str) -> WebhookDelivery:
        return WebhookDelivery.model_validate(
            self._relay._request("GET", f"/api/v1/webhooks/deliveries/{delivery_id}")
        )


class ApiKeysResource:
    def __init__(self, relay: Relay) -> None:
        self._relay = relay

    def create(self, *, name: str, scopes: list[str], expires_at: str | None = None) -> ApiKeyCreated:
        return ApiKeyCreated.model_validate(
            self._relay._request(
                "POST",
                "/api/v1/api-keys",
                json=_params(name=name, scopes=scopes, expires_at=expires_at),
            )
        )

    def list(self, *, limit: int = 20, offset: int = 0) -> Page[ApiKey]:
        return Page[ApiKey].model_validate(
            self._relay._request(
                "GET", "/api/v1/api-keys", params={"limit": limit, "offset": offset}
            )
        )

    def get(self, key_id: UUID | str) -> ApiKey:
        return ApiKey.model_validate(
            self._relay._request("GET", f"/api/v1/api-keys/{key_id}")
        )

    def revoke(self, key_id: UUID | str) -> ApiKey:
        return ApiKey.model_validate(
            self._relay._request("POST", f"/api/v1/api-keys/{key_id}/revoke")
        )

    def rotate(self, key_id: UUID | str, **options: Any) -> ApiKeyCreated:
        return ApiKeyCreated.model_validate(
            self._relay._request(
                "POST", f"/api/v1/api-keys/{key_id}/rotate", json=options
            )
        )
