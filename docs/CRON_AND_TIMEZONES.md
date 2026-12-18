# Cron and timezones

## Storage

All persisted timestamps are UTC `TIMESTAMPTZ`. A schedule additionally stores an IANA timezone string such as `America/New_York` or `Europe/Paris`. The server's local timezone is never used.

## Cron evaluation

`croniter` evaluates the five-field expression against a **naive local wall-clock time**. Relay then resolves that wall time through `zoneinfo.ZoneInfo` and converts the result to UTC.

## Daylight-saving policy

- **Spring-forward gap:** a nonexistent local time advances minute by minute to the first valid instant after the gap. For example, 02:30 during a spring-forward is executed at 03:00 local time.
- **Fall-back ambiguity:** the first occurrence (`fold=0`) is used. A repeated wall-clock hour executes **once**, not twice.
- Cron progression continues from the wall-clock expression, so the next occurrence after an ambiguous time is the next cron match on the following local day.

These rules intentionally favor no duplicates over executing both sides of a repeated hour.

## Interval schedules

Interval schedules operate on absolute elapsed seconds and are unaffected by DST. A 24-hour interval is 24 real hours, not necessarily the same local clock time.

## Validation

- Unknown timezones are rejected at schema validation.
- Invalid cron expressions are rejected before storage.
- The test suite covers spring-forward and fall-back transitions for `America/New_York`.

## Preview

`GET /api/v1/schedules/{id}/next-occurrences` returns upcoming UTC occurrences without creating jobs.
