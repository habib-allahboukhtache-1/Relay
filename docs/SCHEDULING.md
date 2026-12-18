# Scheduling

## Delayed jobs

A job can be submitted with `scheduled_at`. Future jobs are stored as `PENDING`; the scheduler activates them to `QUEUED` once PostgreSQL time reaches the timestamp. Past timestamps queue immediately.

`SchedulerService.activate_due_jobs()` uses `FOR UPDATE SKIP LOCKED`, so multiple API or scheduler instances cannot activate the same job twice. It also respects `dependency_state`: jobs waiting on dependencies are not activated. Priority and FIFO ordering remain the claim order after activation.

Cancellation before activation transitions the job to `CANCELLED`. Retry scheduling uses the separate `next_retry_at` field and `RETRY_WAIT` status, so a retry never rewrites the original `scheduled_at`.

## Recurring schedules

A `Schedule` is a persistent definition that generates ordinary Relay jobs. It is not executed directly by the scheduler.

Fields include queue, task type, payload, metadata, priority, timeout, retry policy, kind (`INTERVAL` or `CRON`), expression, IANA timezone, start/end window, next and last run timestamps, enabled flag, misfire policy, catch-up limit, execution count, and archive timestamp.

## Scheduler service

`ScheduleRunner.run_due()` selects due schedules, commits the ID list, then processes each ID in its own transaction with `FOR UPDATE SKIP LOCKED`. For one schedule it:

1. Locks the schedule and shared-locks the target queue.
2. Enumerates up to `catch_up_limit + 1` due occurrences from `next_run_at`.
3. Applies the misfire policy.
4. Creates jobs and `schedule_executions` history entries in one transaction.
5. Advances `next_run_at` past the current time.
6. Commits.

A process failure rolls the whole schedule occurrence back; the schedule remains due and is retried by the next maintenance pass. Multiple schedulers safely skip each other's locked schedules. Unique `(schedule_id, occurrence_at)` history prevents duplicate occurrences.

## Maintenance integration

The API maintenance loop runs delayed-job activation, recurring schedule processing, retry activation, worker health, assignment recovery, and workflow reconciliation. All authoritative state is in PostgreSQL. Redis is not required for scheduling correctness.

## Known limitations

- Occurrence counting during a very long outage is capped by the catch-up limit rather than computed exactly.
- Schedules do not lock out inactive queues; generated jobs wait until the queue is active.
- Schedule editing recomputes the next occurrence from the current time.
