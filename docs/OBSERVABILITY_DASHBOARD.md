# Observability dashboard

## Routes

- `/observability` - overview, metrics explorer, queues, workers, workflows, API performance, alerts, traces, and system health.
- `/observability/logs` - searchable persistent job logs with level/source/job/worker/trace filters and pagination.
- `/observability/traces/{traceId}` - span tree, parent/child indentation, durations, errors, and attributes.

The Analytics and Logs navigation entries now point at these routes.

## Data

Every value comes from `/api/v1/observability/*`, `/api/v1/traces`, `/api/v1/alerts`, or `/api/v1/logs`. When the API is unavailable, the page shows an explicit unavailable state. When a metric has no samples, it shows an empty state rather than a fabricated chart.

## Charts

The metrics explorer uses an accessible SVG line chart with bucket count and latest value. No chart library was added in this phase. Chart type is a line for time series; tables carry exact operational values.

## Interaction

- Window selection for the overview and metric series.
- Metric selection through a GET form, preserving state in the URL.
- Log filters and offset pagination through URL parameters.
- Trace links from the trace list.
- Queue diagnostics, worker tables, alert state, and health components are read-only in this phase.

## Theme and responsiveness

The interface inherits Relay's dark/light theme and responsive shell. Tables scroll horizontally within their region rather than overflowing the page.

## Limitations

- No auto-refresh; reload applies the current URL filters.
- No alert-rule editing UI yet (API only).
- No full log-detail drawer; context JSON is shown inline.