"""answer-trace — the module `thinkhow.platform.trace`, `Settings.trace`, `log_event`, the composition root.

Slice tester, written from `.engine/slices/answer-trace.md` «Seam (contract)» and «Hardest seams» (4b, 4c),
not from the code.
"""

from __future__ import annotations

import inspect
import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import requests
from at_fakes import (
    HangingExporter,
    RaisingExporter,
    attrs,
    configure,
    events,
    hex16,
    hex32,
    is_hex,
    memory,
    one,
    reset_tracing,
    settings,
    span_id,
    spans,
    trace_of,
    tracing,
)
from google.auth.transport.requests import AuthorizedSession
from opentelemetry import trace as otel_trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

from thinkhow.platform.config import load_settings
from thinkhow.platform.log import log_event

REPO = Path(__file__).resolve().parents[3]


@pytest.fixture(autouse=True)
def fresh_trace() -> Iterator[None]:
    reset_tracing()
    yield
    reset_tracing()


# «`settings.trace` вимкнено → no-op tracer»
def test_configure_with_tracing_off_records_nothing() -> None:
    tr = tracing()
    exporter = memory()
    tr.configure(settings(trace=False, local=False), exporter)
    with tr.root("reply", **{"thinkhow.topic_id": "t-1"}):
        assert tr.trace_id() is None
        assert tr.log_fields() == {}
        with tr.span("llm", **{"thinkhow.kind": "search"}):
            assert tr.trace_id() is None
    tr.flush()
    assert spans(exporter) == []


# «None → увімкнено поза local, вимкнено в local; явне значення перемагає»
def test_settings_trace_none_follows_the_mode_and_an_explicit_value_wins() -> None:
    tr = tracing()
    unset: Any = load_settings({"THINKHOW_LOCAL": "true"})
    given_on: Any = load_settings({"THINKHOW_LOCAL": "true", "THINKHOW_TRACE": "true"})
    assert unset.trace is None
    assert given_on.trace is True
    cases = [
        (settings(trace=None, local=True), False),
        (settings(trace=None, local=False), True),
        (settings(trace=True, local=True), True),
        (settings(trace=False, local=False), False),
    ]
    given: Any
    for given, recorded in cases:
        exporter = memory()
        tr.configure(given, exporter)
        with tr.root("reply"):
            pass
        tr.flush()
        assert (len(spans(exporter)) == 1) is recorded, (given.local, given.trace)
        tr.reset()


# «новий корінь (без батька, навіть коли поточний span є)»
def test_root_starts_a_new_trace_even_inside_a_current_span() -> None:
    exporter = memory()
    tr = configure(exporter)
    with tr.root("reply"):
        outer = tr.trace_id()
        with tr.root("reply"):
            inner = tr.trace_id()
    tr.flush()
    got = spans(exporter)
    assert len(got) == 2
    assert all(s.parent is None for s in got)
    assert outer != inner
    assert {hex32(trace_of(s)) for s in got} == {outer, inner}


# «коли поточного span-а, що записується, немає, — неробочий span (нічого не записує,
#  нового trace не починає)»
def test_span_without_a_current_recording_span_records_nothing() -> None:
    exporter = memory()
    tr = configure(exporter)
    with tr.span("llm", **{"thinkhow.kind": "RouterAnswer"}):
        assert tr.trace_id() is None
        assert tr.log_fields() == {}
        with tr.span("route"):
            assert tr.trace_id() is None
    tr.flush()
    assert spans(exporter) == []


# «None-атрибути і порожні списки не пишуться (label відсутній»
def test_none_and_empty_list_attributes_are_not_written() -> None:
    exporter = memory()
    tr = configure(exporter)
    with tr.root("reply"):
        with tr.span(
            "route",
            **{
                "thinkhow.decision.kind": "ask",
                "thinkhow.decision.card_id": None,
                "thinkhow.decision.candidates": [],
                "thinkhow.turn": 0,
                "thinkhow.search": False,
            },
        ):
            pass
    tr.flush()
    got = attrs(one(spans(exporter), "route"))
    assert "thinkhow.decision.card_id" not in got
    assert "thinkhow.decision.candidates" not in got
    assert got["thinkhow.decision.kind"] == "ask"
    assert str(got["thinkhow.turn"]) == "0"
    assert got["thinkhow.search"] is False


# «До `configure` і після `reset()` — no-op: `root`/`span` неробочі, `trace_id()` None, `log_fields()` `{}`.»
def test_before_configure_and_after_reset_everything_is_a_no_op() -> None:
    tr = tracing()
    with tr.root("reply"):
        assert tr.trace_id() is None
        assert tr.log_fields() == {}
        with tr.span("llm"):
            assert tr.log_fields() == {}
    tr.flush()
    exporter = memory()
    tr.configure(settings(), exporter)
    with tr.root("reply"):
        assert tr.trace_id() is not None
    tr.reset()
    with tr.root("reply"):
        assert tr.trace_id() is None
        assert tr.log_fields() == {}
    tr.flush()
    assert [s.name for s in spans(exporter)] == ["reply"]


# «`trace_id() -> str | None` — 32 hex поточного trace, None поза span-ом»
def test_trace_id_is_32_hex_of_the_current_trace_and_none_outside() -> None:
    exporter = memory()
    tr = configure(exporter)
    assert tr.trace_id() is None
    with tr.root("reply"):
        in_root = tr.trace_id()
        with tr.span("route"):
            in_child = tr.trace_id()
    assert tr.trace_id() is None
    tr.flush()
    root = one(spans(exporter), "reply")
    assert is_hex(in_root, 32)
    assert in_root == in_child == hex32(trace_of(root))


# «`log_fields() -> dict[str, str]` — `trace_id` (32 hex), `logging.googleapis.com/trace`,
#  `logging.googleapis.com/spanId` (16 малих hex, `format(span_id, "016x")`» … «`{}` поза span-ом»
def test_log_fields_name_the_trace_and_the_current_span() -> None:
    exporter = memory()
    tr = configure(exporter, project="proj-at-7")
    assert tr.log_fields() == {}
    with tr.root("reply"):
        at_root = tr.log_fields()
        with tr.span("llm"):
            at_child = tr.log_fields()
    assert tr.log_fields() == {}
    tr.flush()
    got = spans(exporter)
    root, child = one(got, "reply"), one(got, "llm")
    tid = hex32(trace_of(root))
    assert at_root == {
        "trace_id": tid,
        "logging.googleapis.com/trace": f"projects/proj-at-7/traces/{tid}",
        "logging.googleapis.com/spanId": hex16(span_id(root)),
    }
    assert at_child == {
        "trace_id": tid,
        "logging.googleapis.com/trace": f"projects/proj-at-7/traces/{tid}",
        "logging.googleapis.com/spanId": hex16(span_id(child)),
    }
    assert is_hex(at_child["logging.googleapis.com/spanId"], 16)


# «ніколи не кидає і повертається не пізніше ніж за `timeout_s` (+ запас)» — Seam 4b: the exporter hangs
def test_flush_returns_within_its_bound_when_the_exporter_hangs() -> None:
    hanging = HangingExporter()
    tr = configure(hanging)
    try:
        with tr.root("reply"):
            with tr.span("llm"):
                pass
        started = time.monotonic()
        tr.flush(0.3)
        took = time.monotonic() - started
        assert hanging.entered.wait(5.0), "the hung export was never reached by flush"
        assert took < 0.3 + 1.0, took
        started = time.monotonic()
        tr.flush(0.2)
        assert time.monotonic() - started < 0.2 + 1.0
    finally:
        hanging.release.set()


# «експорт і flush ловлять усе в OpenTelemetry/`flush`»
def test_flush_never_raises_when_the_exporter_raises() -> None:
    raising = RaisingExporter()
    tr = configure(raising)
    with tr.root("reply"):
        with tr.span("llm"):
            pass
    tr.flush()
    tr.flush(0.5)
    assert raising.calls >= 1


# «`reset() -> None` — назад у no-op; старий провайдер закривається (`shutdown`) так само в daemon-потоці з
#  `join` до 3 с»
def test_reset_returns_within_three_seconds_when_the_exporter_hangs() -> None:
    hanging = HangingExporter()
    tr = configure(hanging)
    try:
        with tr.root("reply"):
            pass
        started = time.monotonic()
        tr.reset()
        took = time.monotonic() - started
        assert took < 3.0 + 1.5, took
        with tr.root("reply"):
            assert tr.trace_id() is None
    finally:
        hanging.release.set()


# «процесор — завжди `BatchSpanProcessor` (і з переданим експортером»
def test_spans_reach_the_given_exporter_through_a_batch_processor() -> None:
    exporter = memory()
    tr = configure(exporter)
    with tr.root("reply"):
        pass
    assert spans(exporter) == [], "a span reached the exporter as it ended: not a BatchSpanProcessor"
    tr.flush()
    assert [s.name for s in spans(exporter)] == ["reply"]


# «Провайдер — змінна модуля, не глобальний провайдер OpenTelemetry (тести переналаштовують).»
def test_configure_again_sends_spans_to_the_new_exporter_and_leaves_the_global_provider() -> None:
    global_before = otel_trace.get_tracer_provider()
    first, second = memory(), memory()
    tr = configure(first)
    with tr.root("reply"):
        pass
    tr.flush()
    tr.reset()
    tr = configure(second)
    with tr.root("reply"):
        pass
    tr.flush()
    assert [s.name for s in spans(first)] == ["reply"]
    assert [s.name for s in spans(second)] == ["reply"]
    assert otel_trace.get_tracer_provider() is global_before


# Seam 4c — «`configure(settings)` з `exporter=None` будує OTLP-експортер з endpoint
#  `https://telemetry.googleapis.com/v1/traces`, таймаутом 3 с і заголовком `x-goog-user-project` = проєкт»
def test_configure_without_an_exporter_builds_the_otlp_exporter_without_a_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tr = tracing()
    adc = tmp_path / "adc.json"
    adc.write_text(
        json.dumps(
            {
                "type": "authorized_user",
                "client_id": "fake-id",
                "client_secret": "fake-secret",
                "refresh_token": "r",
            }
        )
    )
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(adc))
    for name in (
        "OTEL_EXPORTER_OTLP_ENDPOINT",
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
        "OTEL_EXPORTER_OTLP_HEADERS",
        "OTEL_EXPORTER_OTLP_TRACES_HEADERS",
        "OTEL_EXPORTER_OTLP_TIMEOUT",
        "OTEL_EXPORTER_OTLP_TRACES_TIMEOUT",
    ):
        monkeypatch.delenv(name, raising=False)
    built: list[dict[str, Any]] = []
    original = OTLPSpanExporter.__init__

    def recording_init(self: OTLPSpanExporter, *args: Any, **kwargs: Any) -> None:
        bound = inspect.signature(original).bind(self, *args, **kwargs)
        built.append(dict(bound.arguments))
        original(self, *args, **kwargs)

    sent: list[Any] = []

    def no_network(self: requests.Session, request: Any, **kwargs: Any) -> Any:
        sent.append(request)
        raise requests.ConnectionError("no network in this test")

    monkeypatch.setattr(OTLPSpanExporter, "__init__", recording_init)
    monkeypatch.setattr(requests.Session, "send", no_network)
    tr.configure(settings(trace=True, local=False, project="proj-at-4c"))
    assert len(built) == 1, built
    args = built[0]
    assert args.get("endpoint") == "https://telemetry.googleapis.com/v1/traces"
    assert args.get("timeout") == 3
    session = args.get("session")
    assert isinstance(session, AuthorizedSession)
    headers = {str(k).lower(): v for k, v in dict(args.get("headers") or {}).items()}
    session_headers = {str(k).lower(): v for k, v in dict(session.headers).items()}
    assert "proj-at-4c" in (headers.get("x-goog-user-project"), session_headers.get("x-goog-user-project"))
    assert sent == []


# «якщо ADC не знайдено (`google.auth.default()` кидає), `configure` пише рядок логу
#  `trace_unavailable` і лишає
#  no-op — ніколи не кидає»
def test_configure_without_adc_logs_trace_unavailable_and_stays_a_no_op(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    tr = tracing()
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(tmp_path / "no-such-adc.json"))
    tr.configure(settings(trace=True, local=False))
    with tr.root("reply"):
        assert tr.trace_id() is None
        assert tr.log_fields() == {}
    assert len(events(capsys.readouterr().out, "trace_unavailable")) == 1


# «**`platform.log.log_event`** додає `trace.log_fields()` до рядка
#  (поля з викликача перемагають, як і зараз).»
def test_log_event_adds_the_trace_fields_and_the_callers_fields_win(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exporter = memory()
    tr = configure(exporter)
    capsys.readouterr()
    log_event("at_outside")
    with tr.root("reply"):
        with tr.span("llm"):
            log_event("at_inside", kind="x")
            log_event("at_override", trace_id="caller-wins")
    tr.flush()
    out = capsys.readouterr().out
    llm = one(spans(exporter), "llm")
    tid = hex32(trace_of(llm))
    [outside] = events(out, "at_outside")
    [inside] = events(out, "at_inside")
    [override] = events(out, "at_override")
    assert not {"trace_id", "logging.googleapis.com/trace", "logging.googleapis.com/spanId"} & set(outside)
    assert inside["trace_id"] == tid
    assert inside["logging.googleapis.com/trace"] == f"projects/pocket-lawyer-431614/traces/{tid}"
    assert inside["logging.googleapis.com/spanId"] == hex16(span_id(llm))
    assert inside["kind"] == "x"
    assert override["trace_id"] == "caller-wins"
    assert override["logging.googleapis.com/spanId"] == hex16(span_id(llm))


# «**composition roots**: `web/app.build_deps` і стенди (`scripts/`) викликають `trace.configure(settings)`.»
def test_build_deps_configures_tracing_from_its_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tr = tracing()
    from thinkhow.web.app import build_deps

    adc = tmp_path / "adc.json"
    adc.write_text(
        json.dumps(
            {
                "type": "authorized_user",
                "client_id": "fake-id",
                "client_secret": "fake-secret",
                "refresh_token": "r",
            }
        )
    )
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(adc))

    def no_network(self: requests.Session, request: Any, **kwargs: Any) -> Any:
        raise requests.ConnectionError("no network in this test")

    monkeypatch.setattr(requests.Session, "send", no_network)
    environ = {
        "THINKHOW_LOCAL": "true",
        "THINKHOW_LOCAL_DIR": str(tmp_path / "local"),
        "THINKHOW_OWNER_EMAIL": "owner@localhost",
        "THINKHOW_TRACE": "true",
    }
    build_deps(environ, REPO / "cards")
    with tr.root("reply"):
        on = tr.trace_id()
    tr.reset()
    build_deps({k: v for k, v in environ.items() if k != "THINKHOW_TRACE"}, REPO / "cards")
    with tr.root("reply"):
        off = tr.trace_id()
    assert is_hex(on, 32)
    assert off is None
