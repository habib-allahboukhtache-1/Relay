WEBHOOK_EVENTS = frozenset(
    {
        "job.created",
        "job.started",
        "job.completed",
        "job.failed",
        "job.cancelled",
        "job.retry_scheduled",
        "job.dead_lettered",
        "worker.online",
        "worker.offline",
        "schedule.executed",
        "workflow.started",
        "workflow.completed",
        "workflow.failed",
        "workflow.cancelled",
    }
)


def validate_webhook_events(events: list[str]) -> list[str]:
    unknown = sorted(set(events) - WEBHOOK_EVENTS)
    if unknown:
        raise ValueError(f"Unknown webhook events: {', '.join(unknown)}")
    return sorted(set(events))
