from enum import StrEnum


class Scope(StrEnum):
    JOBS_READ = "jobs:read"
    JOBS_WRITE = "jobs:write"
    QUEUES_READ = "queues:read"
    QUEUES_WRITE = "queues:write"
    WORKERS_READ = "workers:read"
    WORKERS_WRITE = "workers:write"
    SCHEDULES_READ = "schedules:read"
    SCHEDULES_WRITE = "schedules:write"
    WORKFLOWS_READ = "workflows:read"
    WORKFLOWS_WRITE = "workflows:write"
    ANALYTICS_READ = "analytics:read"
    OBSERVABILITY_READ = "observability:read"
    ALERTS_MANAGE = "alerts:manage"
    WEBHOOKS_MANAGE = "webhooks:manage"
    API_KEYS_MANAGE = "api_keys:manage"


ALLOWED_SCOPES = frozenset(scope.value for scope in Scope)


def validate_scopes(scopes: list[str]) -> list[str]:
    unknown = sorted(set(scopes) - ALLOWED_SCOPES)
    if unknown:
        raise ValueError(f"Unknown scopes: {', '.join(unknown)}")
    return sorted(set(scopes))
