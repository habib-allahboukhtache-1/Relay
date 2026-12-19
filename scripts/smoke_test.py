#!/usr/bin/env python3
"""Smoke test a deployed Relay API using only the standard library.

Environment:
  RELAY_API_URL       required
  RELAY_API_KEY       optional; enables authenticated queue/job checks
  RELAY_FRONTEND_URL  optional; checks the dashboard responds

Run: python scripts/smoke_test.py
"""

import json
import os
import sys
import urllib.error
import urllib.request
import uuid

API_URL = os.environ.get("RELAY_API_URL", "").rstrip("/")
API_KEY = os.environ.get("RELAY_API_KEY", "")
FRONTEND_URL = os.environ.get("RELAY_FRONTEND_URL", "").rstrip("/")
TIMEOUT = 90


def request(method: str, path: str, body: dict | None = None):
    url = f"{API_URL}{path}"
    headers = {"Accept": "application/json"}
    data = None
    if API_KEY:
        headers["X-API-Key"] = API_KEY
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode(errors="replace")
    except urllib.error.URLError as error:
        return 0, str(error.reason)


def require(label: str, status: int, expected: int = 200):
    if status != expected:
        raise SystemExit(f"FAIL {label}: expected {expected}, got {status}")
    print(f"ok   {label} ({status})")


def main() -> int:
    if not API_URL:
        print("RELAY_API_URL is required", file=sys.stderr)
        return 2

    print(f"Relay smoke test against {API_URL}")
    require("liveness", request("GET", "/health/live")[0])
    require("readiness", request("GET", "/health/ready")[0])

    if FRONTEND_URL:
        req = urllib.request.Request(FRONTEND_URL)
        with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
            require("frontend", response.status)

    if not API_KEY:
        print("skip authenticated job flow: RELAY_API_KEY is not set")
        return 0

    suffix = uuid.uuid4().hex[:8]
    status, queue = request("POST", "/api/v1/queues", {"name": f"smoke-{suffix}"})
    require("create queue", status, 201)
    status, job = request(
        "POST",
        "/api/v1/jobs",
        {
            "name": "smoke test job",
            "task_type": "examples.echo",
            "queue_id": queue["id"],
            "payload": {"smoke": True},
        },
    )
    require("submit job", status, 201)
    require("get job", request("GET", f"/api/v1/jobs/{job['id']}")[0])
    require("list jobs", request("GET", f"/api/v1/jobs?queue_id={queue['id']}")[0])
    require("cancel job", request("POST", f"/api/v1/jobs/{job['id']}/cancel")[0])
    require("observability overview", request("GET", "/api/v1/observability/overview")[0])
    print("Smoke test passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
