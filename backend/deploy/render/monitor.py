"""Logs a bounded resource sample for the Render all-in-one container."""

import json
import os
import time


def _rss_kb(pid: str) -> int:
    try:
        with open(f"/proc/{pid}/status", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1])
    except OSError:
        pass
    return 0


def _processes() -> dict[str, int]:
    found: dict[str, int] = {}
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as handle:
                command = handle.read().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        if "uvicorn" in command:
            found[f"api:{entry}"] = _rss_kb(entry)
        elif "relay-worker" in command:
            found[f"worker:{entry}"] = _rss_kb(entry)
    return found


while True:
    processes = _processes()
    print(
        json.dumps(
            {
                "event": "render_resource_sample",
                "processes_rss_mb": {
                    name: round(kb / 1024, 1) for name, kb in processes.items()
                },
                "total_rss_mb": round(sum(processes.values()) / 1024, 1),
            }
        ),
        flush=True,
    )
    time.sleep(60)
