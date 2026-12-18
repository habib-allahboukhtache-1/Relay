# Misfire policies

A misfire occurs when a schedule occurrence is still unprocessed after its intended time, usually because Relay was unavailable. Relay allows a grace period (`RELAY_SCHEDULE_MISFIRE_GRACE_SECONDS`, default 60) so ordinary scheduler lag is not treated as an outage.

## Policies

| Policy | Behavior |
| --- | --- |
| `SKIP` | Create no jobs. Record one `SKIPPED` history entry with the missed count, then advance to the next future occurrence. |
| `RUN_ONCE` | Create one job for the latest missed occurrence, record it as `CREATED` with the missed count, then advance. |
| `CATCH_UP` | Create jobs for missed occurrences up to `catch_up_limit`. If more were missed, record one `SKIPPED` entry for the remainder and advance. |

`catch_up_limit` is 1-1000. This bounds work after long outages.

## Duplicate prevention

`(schedule_id, occurrence_at)` is unique in `schedule_executions`. Schedule rows are locked with `SKIP LOCKED` while occurrences are created, so concurrent scheduler processes cannot both generate the same occurrence.

## History

Each entry records intended occurrence time, generated job (or null), status, misfire flag, and missed count. History survives schedule edits and archiving.

## Long outages

Occurrence enumeration is capped at `catch_up_limit + 1`. The recorded missed count is therefore a bounded observation rather than an exact count for an arbitrarily long outage. The schedule always advances past the current time.

## Restart behavior

`next_run_at` is persisted. A scheduler restart sees the same overdue schedule and applies the configured policy. A failed transaction leaves the schedule due, so no occurrence is silently lost.
