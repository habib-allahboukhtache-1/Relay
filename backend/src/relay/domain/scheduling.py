from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from croniter import croniter


class InvalidScheduleExpression(ValueError):
    pass


def validate_timezone(name: str) -> str:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise InvalidScheduleExpression(f"Unknown timezone: {name}") from exc
    return name


def validate_cron(expression: str) -> str:
    if not croniter.is_valid(expression):
        raise InvalidScheduleExpression(f"Invalid cron expression: {expression}")
    return expression


def _localize(naive: datetime, tz: ZoneInfo) -> datetime:
    """Resolve a wall-clock time, moving forward out of DST gaps.

    Ambiguous times use the first (``fold=0``) offset, so a repeated hour
    executes once rather than twice.
    """

    candidate = naive.replace(tzinfo=tz, fold=0)
    for _ in range(180):
        roundtrip = candidate.astimezone(UTC).astimezone(tz).replace(tzinfo=None)
        if roundtrip == naive:
            return candidate
        naive = naive + timedelta(minutes=1)
        candidate = naive.replace(tzinfo=tz, fold=0)
    return candidate


def next_cron_occurrence(expression: str, timezone: str, after: datetime) -> datetime:
    tz = ZoneInfo(timezone)
    local_after = after.astimezone(tz)
    naive_next = croniter(expression, local_after.replace(tzinfo=None)).get_next(datetime)
    return _localize(naive_next, tz).astimezone(UTC)


def next_interval_occurrence(after: datetime, interval_seconds: int) -> datetime:
    return after + timedelta(seconds=interval_seconds)


def iter_occurrences(
    *,
    kind: str,
    after: datetime,
    interval_seconds: int | None,
    cron_expression: str | None,
    timezone: str,
    until: datetime,
    limit: int,
) -> list[datetime]:
    occurrences: list[datetime] = []
    cursor = after
    while len(occurrences) < limit:
        if kind == "INTERVAL":
            assert interval_seconds is not None
            cursor = next_interval_occurrence(cursor, interval_seconds)
        else:
            assert cron_expression is not None
            cursor = next_cron_occurrence(cron_expression, timezone, cursor)
        if cursor > until:
            break
        occurrences.append(cursor)
    return occurrences
