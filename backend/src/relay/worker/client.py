import uuid
from typing import Any

import httpx

from relay.observability.tracing import inject_trace_context
from relay.schemas.assignments import (
    AssignmentCancellation,
    AssignmentComplete,
    AssignmentFailure,
    ClaimedJob,
    ReportedExecution,
)
from relay.schemas.workers import (
    WorkerHeartbeat,
    WorkerHeartbeatResponse,
    WorkerRead,
    WorkerRegister,
    WorkerRegistration,
)


class WorkerAPIError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        detail: str,
        request_id: str | None = None,
    ) -> None:
        super().__init__(f"{status_code} {code}: {detail}")
        self.status_code = status_code
        self.code = code
        self.detail = detail
        self.request_id = request_id


class WorkerAPIClient:
    def __init__(self, base_url: str, *, timeout_seconds: float = 10.0) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout_seconds,
        )
        self._token: str | None = None

    async def close(self) -> None:
        await self._client.aclose()

    async def register(self, data: WorkerRegister) -> WorkerRegistration:
        response = await self._client.post(
            "/internal/v1/workers/register",
            json=data.model_dump(mode="json"),
            headers=inject_trace_context({}),
        )
        registration = WorkerRegistration.model_validate(self._body(response))
        self._token = registration.token
        return registration

    async def me(self) -> WorkerRead:
        response = await self._client.get("/internal/v1/workers/me", headers=self._headers())
        return WorkerRead.model_validate(self._body(response))

    async def heartbeat(
        self, active_assignment_ids: list[uuid.UUID] | None = None
    ) -> WorkerHeartbeatResponse:
        body = WorkerHeartbeat(active_assignment_ids=active_assignment_ids)
        response = await self._client.post(
            "/internal/v1/workers/heartbeat",
            json=body.model_dump(mode="json"),
            headers=self._headers(),
        )
        return WorkerHeartbeatResponse.model_validate(self._body(response))

    async def claim(self) -> ClaimedJob | None:
        response = await self._client.post("/internal/v1/jobs/claim", headers=self._headers())
        if response.status_code == httpx.codes.NO_CONTENT:
            return None
        return ClaimedJob.model_validate(self._body(response))

    async def complete(
        self, assignment_id: uuid.UUID, data: AssignmentComplete
    ) -> ReportedExecution:
        response = await self._client.post(
            f"/internal/v1/assignments/{assignment_id}/complete",
            json=data.model_dump(mode="json"),
            headers=self._headers(),
        )
        return ReportedExecution.model_validate(self._body(response))

    async def fail(self, assignment_id: uuid.UUID, data: AssignmentFailure) -> ReportedExecution:
        response = await self._client.post(
            f"/internal/v1/assignments/{assignment_id}/fail",
            json=data.model_dump(mode="json"),
            headers=self._headers(),
        )
        return ReportedExecution.model_validate(self._body(response))

    async def cancel_assignment(
        self, assignment_id: uuid.UUID, data: AssignmentCancellation
    ) -> ReportedExecution:
        response = await self._client.post(
            f"/internal/v1/assignments/{assignment_id}/cancel",
            json=data.model_dump(mode="json"),
            headers=self._headers(),
        )
        return ReportedExecution.model_validate(self._body(response))

    async def report_logs(self, assignment_id: uuid.UUID, entries: list[dict[str, Any]]) -> None:
        response = await self._client.post(
            f"/internal/v1/assignments/{assignment_id}/logs",
            json={"entries": entries},
            headers=self._headers(),
        )
        self._body(response)

    async def drain(self) -> WorkerRead:
        response = await self._client.post("/internal/v1/workers/drain", headers=self._headers())
        return WorkerRead.model_validate(self._body(response))

    async def deregister(self) -> WorkerRead:
        response = await self._client.post(
            "/internal/v1/workers/deregister", headers=self._headers()
        )
        return WorkerRead.model_validate(self._body(response))

    def _headers(self) -> dict[str, str]:
        headers = inject_trace_context({})
        if self._token is not None:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def _body(self, response: httpx.Response) -> Any:
        if response.is_success:
            return response.json()
        try:
            problem = response.json()
        except ValueError:
            problem = {}
        raise WorkerAPIError(
            response.status_code,
            str(problem.get("code", "worker_api_error")),
            str(problem.get("detail", response.text or "Worker request failed.")),
            problem.get("request_id"),
        )
