"""One trace per answer (slice answer-trace, ADR-0008): OpenTelemetry spans sent by OTLP to Cloud Trace.

Only `root` starts a trace (workspace's `reply`); `span` is a child of the current recording span or
nothing, so a model call outside an answer has no trace. The provider is this module's own, not
OpenTelemetry's global one, so tests can configure and `reset` it. Before `configure` and after
`reset` everything here is a no-op.
"""

import json
import sys
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from opentelemetry import context as otel_context
from opentelemetry import trace as otel_trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter

from thinkhow.platform.config import Settings

ENDPOINT = "https://telemetry.googleapis.com/v1/traces"
EXPORT_TIMEOUT_S = 3.0  # one request's bound: a hung background export frees the export lock in time
FLUSH_TIMEOUT_S = 3.0
SCOPE = "thinkhow"

Attribute = str | int | bool | float | Sequence[str] | None

_state: dict[str, Any] = {"provider": None, "project": ""}


def configure(settings: Settings, exporter: SpanExporter | None = None) -> None:
    """Flow: tracing off → no-op; else the exporter (given, or OTLP to the Telemetry API with ADC)
    behind a batch processor. Without ADC: one `trace_unavailable` line and no-op — never raises."""
    reset()
    if not enabled(settings):
        return
    if exporter is None:
        exporter = _otlp(settings.project)
        if exporter is None:
            return
    resource = Resource.create({"service.name": SCOPE, "gcp.project_id": settings.project})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    _state.update(provider=provider, project=settings.project)


def enabled(settings: Settings) -> bool:
    """`trace` None → on outside local mode, off in it; an explicit value wins."""
    return (not settings.local) if settings.trace is None else settings.trace


def reset() -> None:
    """Back to no-op; the old provider is shut down in a daemon thread, waited for at most FLUSH_TIMEOUT_S."""
    provider = _state["provider"]
    _state.update(provider=None, project="")
    if provider is not None:
        _bounded(provider.shutdown, FLUSH_TIMEOUT_S)


@contextmanager
def root(name: str, **attributes: Attribute) -> Iterator[otel_trace.Span]:
    """A new trace: the span has no parent even inside a current span."""
    provider = _state["provider"]
    if provider is None:
        yield otel_trace.INVALID_SPAN
        return
    tracer = provider.get_tracer(SCOPE)
    with tracer.start_as_current_span(name, context=otel_context.Context()) as current:
        set_attributes(current, **attributes)
        yield current


@contextmanager
def span(name: str, **attributes: Attribute) -> Iterator[otel_trace.Span]:
    """A child of the current recording span; without one — a span that records nothing."""
    provider = _state["provider"]
    if provider is None or not otel_trace.get_current_span().is_recording():
        yield otel_trace.INVALID_SPAN
        return
    with provider.get_tracer(SCOPE).start_as_current_span(name) as current:
        set_attributes(current, **attributes)
        yield current


def set_attributes(current: otel_trace.Span, **attributes: Attribute) -> None:
    """`thinkhow.`-free names as given; None and empty lists are not written."""
    for key, value in attributes.items():
        if value is None or (isinstance(value, (list, tuple)) and not value):
            continue
        current.set_attribute(key, list(value) if isinstance(value, (list, tuple)) else value)


def annotate(**attributes: Attribute) -> None:
    """Attributes on the current recording span (dotted keys go by `**{...}`); else nothing."""
    current = otel_trace.get_current_span()
    if _state["provider"] is not None and current.is_recording():
        set_attributes(current, **attributes)


def trace_id() -> str | None:
    """The current trace as 32 hex; None outside a recording span."""
    ctx = _recording()
    return None if ctx is None else format(ctx.trace_id, "032x")


def log_fields() -> dict[str, str]:
    """The current span for a log line: its trace for Cloud Logging and its span id (16 hex); {} outside."""
    ctx = _recording()
    if ctx is None:
        return {}
    tid = format(ctx.trace_id, "032x")
    return {
        "trace_id": tid,
        "logging.googleapis.com/trace": f"projects/{_state['project']}/traces/{tid}",
        "logging.googleapis.com/spanId": format(ctx.span_id, "016x"),
    }


def flush(timeout_s: float = FLUSH_TIMEOUT_S) -> None:
    """Send what is queued, waiting at most `timeout_s`: the SDK's force_flush has no timeout of its own
    (opentelemetry-python issue 4568), so it runs in a daemon thread. Never raises."""
    provider = _state["provider"]
    if provider is not None:
        _bounded(provider.force_flush, timeout_s)


def _recording() -> otel_trace.SpanContext | None:
    if _state["provider"] is None:
        return None
    current = otel_trace.get_current_span()
    return current.get_span_context() if current.is_recording() else None


def _bounded(call: Callable[[], object], timeout_s: float) -> None:
    def run() -> None:
        try:
            call()
        except Exception:  # noqa: BLE001 — tracing never fails an answer (I1)
            pass

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(timeout_s)


def _otlp(project: str) -> SpanExporter | None:
    """OTLP/HTTP to the Telemetry API with the default credentials; None and a log line without them."""
    try:
        import google.auth
        from google.auth.transport.requests import AuthorizedSession
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        session = AuthorizedSession(credentials)  # type: ignore[no-untyped-call]
        session.headers["x-goog-user-project"] = project
        return OTLPSpanExporter(
            endpoint=ENDPOINT,
            headers={"x-goog-user-project": project},
            timeout=EXPORT_TIMEOUT_S,
            session=session,
        )
    except Exception as exc:  # noqa: BLE001 — no credentials: tracing stays off, the service starts
        line = {"severity": "WARNING", "event": "trace_unavailable", "error": type(exc).__name__}
        sys.stdout.write(json.dumps(line) + "\n")
        sys.stdout.flush()
        return None
