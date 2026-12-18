# Recurring jobs

## Expressions

**Interval:** `kind=INTERVAL` with `interval_seconds` (1 second to 365 days). Cadence is anchored to `starts_at` when provided; otherwise it begins one interval after creation.

**Cron:** `kind=CRON` with a standard five-field expression: minute, hour, day of month, month, day of week. Parsing uses `croniter`. Expressions are validated before persistence.

Examples:

| Expression | Meaning |
| --- | --- |
| `*/5 * * * *` | Every five minutes |
| `0 * * * *` | Hourly, on the hour |
| `30 9 * * 1-5` | Weekdays at 09:30 local time |
| `0 0 1 * *` | First day of each month |

## Creation

```json
{
  "name": "daily-digest",
  "queue_id": "6f1d7c2e-62f7-4d8b-8f0b-2f8f4e7a2b11",
  "task_type": "reports.digest",
  "payload": {"channel": "email"},
  "kind": "CRON",
  "cron_expression": "0 8 * * *",
  "timezone": "Europe/Paris",
  "misfire_policy": "RUN_ONCE",
  "catch_up_limit": 50
}
```

`starts_at` and `ends_at` are optional. Creation is rejected if the schedule window contains no future occurrence.

## Behavior

- Each generated occurrence creates a normal job in the target queue.
- Job metadata includes the schedule ID, name, and intended occurrence time.
- `execution_count` counts created jobs.
- `last_run_at` records the latest processed occurrence.
- `next_run_at` is always the next future occurrence after processing.
- Disabling stops generation without deleting history. Archiving disables permanently and keeps history readable.
- Enabling a schedule with an overdue `next_run_at` applies its misfire policy on the next runner pass.

## API

- `POST /api/v1/schedules`
- `GET /api/v1/schedules`
- `GET/PATCH /api/v1/schedules/{id}`
- `POST /api/v1/schedules/{id}/enable|disable`
- `DELETE /api/v1/schedules/{id}` (archive)
- `GET /api/v1/schedules/{id}/next-occurrences?count=5`
- `GET /api/v1/schedules/{id}/executions`

## History

`schedule_executions` stores the occurrence timestamp, generated job (nullable), status (`CREATED` or `SKIPPED`), misfire flag, and missed count. The unique occurrence constraint prevents duplicate job generation for one schedule instant.
