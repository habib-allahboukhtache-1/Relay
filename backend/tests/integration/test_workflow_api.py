import uuid

from httpx import AsyncClient

from tests.integration.support import requires_database

pytestmark = requires_database


async def create_queue(client: AsyncClient, name: str = "email") -> dict:
    response = await client.post("/api/v1/queues", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


async def test_schedule_api_round_trip(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)

    created = await api_client.post(
        "/api/v1/schedules",
        json={
            "name": "hourly-report",
            "queue_id": queue["id"],
            "task_type": "examples.echo",
            "kind": "CRON",
            "cron_expression": "0 * * * *",
            "timezone": "UTC",
        },
    )
    assert created.status_code == 201, created.text
    schedule = created.json()
    assert schedule["kind"] == "CRON"

    listed = await api_client.get("/api/v1/schedules")
    assert listed.json()["total"] == 1

    upcoming = await api_client.get(f"/api/v1/schedules/{schedule['id']}/next-occurrences?count=3")
    assert len(upcoming.json()["occurrences"]) == 3

    disabled = await api_client.post(f"/api/v1/schedules/{schedule['id']}/disable")
    assert disabled.json()["enabled"] is False
    enabled = await api_client.post(f"/api/v1/schedules/{schedule['id']}/enable")
    assert enabled.json()["enabled"] is True

    history = await api_client.get(f"/api/v1/schedules/{schedule['id']}/executions")
    assert history.status_code == 200
    assert history.json()["total"] == 0

    archived = await api_client.delete(f"/api/v1/schedules/{schedule['id']}")
    assert archived.json()["archived_at"] is not None


async def test_dependency_api(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)

    async def make_job(name: str) -> dict:
        response = await api_client.post(
            "/api/v1/jobs",
            json={"name": name, "task_type": "examples.echo", "queue_id": queue["id"]},
        )
        assert response.status_code == 201, response.text
        return response.json()

    first = await make_job("first")
    second = await make_job("second")

    added = await api_client.post(
        f"/api/v1/jobs/{second['id']}/dependencies",
        json={"depends_on_job_ids": [first["id"]], "condition": "ALL_SUCCESS"},
    )
    assert added.status_code == 200, added.text
    assert added.json()["job"]["dependency_state"] == "WAITING"

    dependencies = await api_client.get(f"/api/v1/jobs/{second['id']}/dependencies")
    dependents = await api_client.get(f"/api/v1/jobs/{first['id']}/dependents")
    graph = await api_client.get(f"/api/v1/jobs/{second['id']}/dependency-graph")

    assert dependencies.json()["dependencies"][0]["id"] == first["id"]
    assert dependents.json()["dependents"][0]["id"] == second["id"]
    assert len(graph.json()["edges"]) == 1


async def test_workflow_api_round_trip(api_client: AsyncClient) -> None:
    queue = await create_queue(api_client)
    definition = {
        "schema_version": 1,
        "name": f"workflow-{uuid.uuid4().hex[:6]}",
        "failure_strategy": "FAIL_FAST",
        "steps": [
            {
                "id": "fetch",
                "name": "Fetch",
                "task_type": "examples.echo",
                "queue_id": queue["id"],
                "payload": {"n": 1},
            }
        ],
    }

    validated = await api_client.post("/api/v1/workflows/validate", json={"definition": definition})
    assert validated.status_code == 200, validated.text

    created = await api_client.post("/api/v1/workflows", json={"definition": definition})
    assert created.status_code == 201, created.text
    workflow = created.json()

    activated = await api_client.post(f"/api/v1/workflows/{workflow['id']}/activate")
    assert activated.json()["status"] == "ACTIVE"

    started = await api_client.post(f"/api/v1/workflows/{workflow['id']}/executions", json={})
    assert started.status_code == 200, started.text
    execution = started.json()

    detail = await api_client.get(f"/api/v1/workflow-executions/{execution['id']}")
    assert detail.status_code == 200
    assert len(detail.json()["steps"]) == 1
    assert detail.json()["steps"][0]["job_id"] is not None

    graph = await api_client.get(
        f"/api/v1/workflows/{workflow['id']}/graph?execution_id={execution['id']}"
    )
    assert graph.json()["nodes"][0]["status"] == "SCHEDULED"

    paused = await api_client.post(f"/api/v1/workflows/{workflow['id']}/pause")
    assert paused.json()["status"] == "PAUSED"
    resumed = await api_client.post(f"/api/v1/workflows/{workflow['id']}/resume")
    assert resumed.json()["status"] == "RUNNING"
    cancelled = await api_client.post(f"/api/v1/workflows/{workflow['id']}/cancel")
    assert cancelled.json()["status"] == "CANCELLED"
