from relay.core.logging import redact_value
from relay.observability.metrics import record_job_submitted, render_metrics
from relay.observability.tracing import (
    extract_trace_context,
    inject_trace_context,
    recent_spans,
    reset_for_tests,
    start_span,
)


def test_secret_redaction_is_recursive() -> None:
    value = {
        "api_key": "rk_secret",
        "nested": {"password": "hunter2", "safe": 1},
        "items": [{"authorization": "Bearer abc"}],
    }

    redacted = redact_value(value)

    assert redacted["api_key"] == "[REDACTED]"
    assert redacted["nested"]["password"] == "[REDACTED]"
    assert redacted["nested"]["safe"] == 1
    assert redacted["items"][0]["authorization"] == "[REDACTED]"


def test_metric_rendering_contains_bounded_labels() -> None:
    record_job_submitted("email", "examples.echo")

    payload, content_type = render_metrics()

    assert content_type.startswith("text/plain")
    assert b'relay_jobs_submitted_total{queue="email",task_type="examples.echo"}' in payload


def test_parent_child_span_relationship() -> None:
    reset_for_tests()

    with start_span("parent"), start_span("child"):
        pass

    spans = {span["name"]: span for span in recent_spans()}
    assert spans["child"]["trace_id"] == spans["parent"]["trace_id"]
    assert spans["child"]["parent_span_id"] == spans["parent"]["span_id"]


def test_trace_context_round_trip() -> None:
    reset_for_tests()
    carrier: dict[str, str] = {}

    with start_span("origin"):
        inject_trace_context(carrier)

    assert "traceparent" in carrier
    context = extract_trace_context(carrier)
    with start_span("continued", context=context):
        pass

    spans = {span["name"]: span for span in recent_spans()}
    assert spans["continued"]["trace_id"] == spans["origin"]["trace_id"]
    assert spans["continued"]["parent_span_id"] == spans["origin"]["span_id"]
