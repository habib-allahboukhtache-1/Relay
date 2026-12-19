# Performance and scalability report

## 1. Environment

| Item | Value |
| --- | --- |
| Platform | Windows 11 (10.0.26300), Docker Desktop Linux containers |
| Python | 3.12.16, 64-bit |
| CPU count | 28 logical |
| PostgreSQL | 16.16 (Alpine container), host port 5433 |
| Redis | 7 (not exercised by these runs; rate limiting is disabled for the benchmark) |
| API processes | 1 in-process ASGI app per benchmark run |
| Workers | 1 worker with capacity 64 |
| Dataset | Disposable `relay_bench` database, tables truncated between scenarios |
| Duration | Approximately 38-42 seconds per complete run |

These are single-machine developer-workstation measurements. They are not universal capacity guarantees.

## 2. Methodology

`benchmarks/benchmark.py` is a reproducible async benchmark using the real PostgreSQL schema, real Relay services, and the real FastAPI ASGI app through `httpx.ASGITransport`.

It covers:

- 50 sequential job submissions, claims, completions, and cancellations.
- 50 concurrent submissions at concurrency 10 across independent sessions.
- 20 worker registrations and 100 heartbeats.
- One scheduler pass over 20 due recurring schedules.
- 10 workflow execution startups.
- 60 requests each to liveness, job listing, observability overview, and Prometheus exposition.

Each scenario records count, mean, p50, p95, p99, min, and max. Results are stored as JSON under `benchmarks/results/`.

Run:

```powershell
docker exec relay-postgres createdb -U relay relay_bench   # once
$env:RELAY_DATABASE_URL='postgresql+asyncpg://relay:relay_secret@127.0.0.1:5433/relay_bench'
cd backend
uv run alembic upgrade head
$env:RELAY_BENCHMARK_DATABASE_URL=$env:RELAY_DATABASE_URL
uv run python ../benchmarks/benchmark.py --label my-run
```

The script refuses to run without `RELAY_BENCHMARK_DATABASE_URL` because it truncates Relay tables.

## 3. Measured runs

Three configurations were compared:

- **conservative:** queue-name cache disabled, DB pool 5 + overflow 10.
- **cache_only:** queue-name cache enabled, DB pool 5 + overflow 10.
- **optimized:** queue-name cache enabled, DB pool 10 + overflow 20.

Mean milliseconds per operation:

| Scenario | conservative | cache_only | optimized |
| --- | ---: | ---: | ---: |
| job_submit_sequential | 51.45 | 49.98 | 43.22 |
| job_claim_sequential | 76.33 | 73.92 | 58.38 |
| job_complete_sequential | 86.17 | 86.30 | 70.20 |
| job_cancel_sequential | 45.13 | 48.38 | 42.29 |
| job_submit_concurrency_10 | 628.94 | 630.66 | **966.20** |
| worker_registration | 71.33 | 81.82 | 67.73 |
| worker_heartbeat | 49.60 | 50.40 | 46.52 |
| schedule_runner_20_due | 1333.16 | 1411.68 | 1433.95 |
| workflow_startup | 101.68 | 103.45 | 128.66 |
| api_health | 13.80 | 13.40 | 10.68 |
| api_jobs_list | 45.42 | 45.75 | 44.19 |
| api_observability_overview | 88.23 | 92.28 | 89.72 |
| api_metrics_exposition | 12.83 | 14.44 | 14.17 |

An earlier pair produced claim means of 66.65 (optimized) versus 75.15 (conservative) and concurrent submission of 946.24 versus 598.14. The spread between repeated optimized runs is large, which limits how strongly any single row can be interpreted.

## 4. Interpretation and honesty constraints

- The **cache-only** comparison shows no latency change outside run-to-run noise. The queue-name cache removes one query from claim/complete/fail/cancel paths, but this benchmark does not demonstrate a latency improvement.
- The **larger DB pool** did not consistently improve latency. Concurrent submission regressed by roughly 54% in the measured pair (629 ms to 966 ms mean). This may reflect increased lock/index contention rather than a general pool effect. Because the change is not supported by measurement, the default pool is reverted to 5 + 10 overflow; both values remain configurable for deployment-specific tuning.
- No claim of an end-to-end speed-up is made where the data is noisy or contradictory.

## 5. Deterministic request-count reductions

These are code-path reductions, independently verifiable rather than latency claims:

- Queue listing with 20 queues: 1 queue-list request + 20 per-queue stats requests became 1 queue-list request + 1 bulk statistics request. **21 -> 2 server-side API calls.**
- Job listing with 20 jobs: 1 job-list request + 20 per-job assignment requests became 1 job-list request + 1 multi-job assignment request. **21 -> 2 calls.**

Both reduce database round trips and dashboard server work. Their user-visible latency effect was not separately benchmarked.

## 6. Identified bottlenecks

| Area | Observation | Status |
| --- | --- | --- |
| Recurring scheduler | 20 due schedules take ~1.1-1.4 s, ~55-70 ms each | Open |
| Concurrent submission | 10-way concurrency costs ~0.6-1.0 s mean per request | Open; contention under investigation |
| Workflow startup | ~100-130 ms per execution | Open |
| Observability overview | ~90 ms per request | Open; multiple aggregate queries |
| Job claim/complete | ~60-86 ms each | Partially addressed by query-count reductions |
| Worker heartbeat | ~47-50 ms | Open |
| API middleware overhead | Health request ~11-14 ms | Measured, not decomposed |

The scheduler and concurrent-submission costs are the clearest next targets. Likely work includes fewer per-occurrence round trips, batched inserts, queue-level partitioning or shorter lock windows, and caching stable metadata.

## 7. Optimizations implemented

- Explicit, validated DB pool settings (`RELAY_DB_POOL_SIZE`, `RELAY_DB_MAX_OVERFLOW`, timeout, recycle) with defaults matching prior behavior.
- Bounded queue-name cache with TTL and invalidation on queue rename; reduces one query per assignment operation.
- Bulk queue statistics endpoint (`GET /api/v1/queues/statistics`).
- Multi-job assignment filter for dashboard enrichment (`GET /api/v1/assignments?job_ids=...`).
- Reproducible benchmark harness and stored result JSON.

No correctness or reliability guarantee was weakened.

## 8. Recommended deployment planning ranges

These are planning suggestions informed by the measurements, not tested capacity limits:

- Run 2-4 API processes behind a load balancer for availability and concurrency headroom.
- Keep the sum of all process pools (`pool_size + max_overflow`) below PostgreSQL `max_connections`, reserving headroom for workers, migrations, and maintenance.
- Multiple maintenance loops are safe for schedules, retries, and recovery because they use row locks and `SKIP LOCKED`; avoid unbounded scheduler batch sizes.
- Scale workers by CPU and queue concurrency, then measure; this benchmark did not vary worker counts.
- Add Prometheus scraping for per-process counters; aggregate with `sum by (...)` across API instances.

## 9. Remaining limitations

- Single-machine, single-process measurements only.
- No Locust/k6 multi-process HTTP load; ASGITransport bypasses the network stack.
- No frontend render or bundle timings.
- No Redis contention measurements because rate limiting was disabled.
- No API-authentication path measurements (development bypass).
- Small dataset and low sample counts produce noisy p95/p99 values.
- Only one worker and one API process were exercised.
- No long-duration soak or memory-leak test.

## 10. Phases 1-8

The complete backend test suite was rerun after the changes in this phase; results are recorded in the final report. No public API contract was removed, and the dashboard continues to consume the same versioned endpoints.