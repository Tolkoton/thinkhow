"""answer-trace — the span `llm` of `VertexLlm` and `ScriptedLlm`; trace fields of `llm_call` (Seam 5, I4).

Slice tester, written from `.engine/slices/answer-trace.md`, not from the code.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from at_fakes import (
    Gemini,
    ancestors,
    attrs,
    configure,
    hex16,
    hex32,
    llm_calls,
    memory,
    named,
    one,
    reset_tracing,
    span_id,
    spans,
    trace_of,
    vertex,
)

from thinkhow.facilitation.types import StepOutcome
from thinkhow.platform import llm as pl

STEP = '{"answered": true, "outcome": "worked", "clearer": "yes", "said": "вийшло"}'
TURNS = [pl.Turn("user", "Чи вийшло?")]


@pytest.fixture(autouse=True)
def fresh_trace() -> Iterator[None]:
    reset_tracing()
    yield
    reset_tracing()


def three_calls(llm: pl.VertexLlm) -> list[Callable[[], Any]]:
    return [
        lambda: list(llm.stream_json("sys", TURNS, StepOutcome, None)),
        lambda: llm.generate_json("sys", TURNS, StepOutcome, None),
        lambda: llm.search_text("sys", "Скільки коштує оренда?", None),
    ]


def run(call: Callable[[], Any]) -> None:
    try:
        call()
    except pl.LlmUnavailable:
        pass


# Seam 5 — «на кожен з `stream_json`, `generate_json`, `search_text` — рівно один span `llm` з `thinkhow.kind`
#  (= `kind` рядка), `thinkhow.model`, `thinkhow.search`, `thinkhow.outcome`, `thinkhow.attempts` і токенами
#  (= полям рядка `llm_call`), також для `unavailable`»
def test_each_vertex_call_has_one_llm_span_whose_attributes_are_its_llm_call_line(
    capsys: pytest.CaptureFixture[str],
) -> None:
    for down in (False, True):
        reset_tracing()
        exporter = memory()
        tr = configure(exporter)
        llm = vertex(Gemini(generate_raw=STEP, stream_raw=STEP, down=down))
        for call in three_calls(llm):
            capsys.readouterr()
            with tr.root("reply"):
                run(call)
            tr.flush()
            [line] = llm_calls(capsys.readouterr().out)
            got = spans(exporter)
            [llm_span] = named(got, "llm")
            assert ancestors(llm_span, got) == ["reply"]
            a = attrs(llm_span)
            assert a["thinkhow.kind"] == line["kind"]
            assert a["thinkhow.model"] == line["model"] == "gemini-4-argon"
            assert a["thinkhow.search"] == line["search"]
            assert a["thinkhow.outcome"] == line["outcome"] == ("unavailable" if down else "ok")
            assert str(a["thinkhow.attempts"]) == str(line["attempts"])
            exporter.clear()


# «рядок `llm_call` пишеться всередині span-а (отже несе його поля)» —
#  Seam 5: «`logging.googleapis.com/spanId` рядка `llm_call` = id саме цього span-а `llm`, не батька»
def test_I4_every_llm_call_inside_an_answer_carries_its_trace_and_its_own_llm_span(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exporter = memory()
    tr = configure(exporter)
    ok = vertex(Gemini(generate_raw=STEP, stream_raw=STEP))
    down = vertex(Gemini(down=True))
    capsys.readouterr()
    with tr.root("reply"):
        for call in [*three_calls(ok), *three_calls(down)]:
            run(call)
    for call in three_calls(ok):
        run(call)
    tr.flush()
    lines = llm_calls(capsys.readouterr().out)
    assert len(lines) == 9
    got = spans(exporter)
    root = one(got, "reply")
    tid = hex32(trace_of(root))
    llm_spans = named(got, "llm")
    assert len(llm_spans) == 6
    own_ids = [hex16(span_id(s)) for s in sorted(llm_spans, key=lambda s: s.start_time or 0)]
    inside, outside = lines[:6], lines[6:]
    assert [line["outcome"] for line in inside] == ["ok"] * 3 + ["unavailable"] * 3
    for line, own in zip(inside, own_ids, strict=True):
        assert line["trace_id"] == tid
        assert line["logging.googleapis.com/trace"] == f"projects/pocket-lawyer-431614/traces/{tid}"
        assert line["logging.googleapis.com/spanId"] == own
        assert line["logging.googleapis.com/spanId"] != hex16(span_id(root))
    for line in outside:
        assert not {"trace_id", "logging.googleapis.com/trace", "logging.googleapis.com/spanId"} & set(line)


# «виклик `VertexLlm` поза відповіддю при налаштованому tracing (як стенд роутера) — span-а немає, цих полів
#  немає, нового trace немає»
def test_a_vertex_call_outside_an_answer_has_no_span_and_no_trace_fields(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exporter = memory()
    tr = configure(exporter)
    llm = vertex(Gemini(generate_raw=STEP, stream_raw=STEP))
    capsys.readouterr()
    for call in three_calls(llm):
        call()
    tr.flush()
    lines = llm_calls(capsys.readouterr().out)
    assert len(lines) == 3
    assert spans(exporter) == []
    for line in lines:
        assert not {"trace_id", "logging.googleapis.com/trace", "logging.googleapis.com/spanId"} & set(line)


# «`ScriptedLlm` (local) — так само span `llm` з `thinkhow.kind`, без мережі.»
def test_scripted_llm_calls_are_llm_spans_with_their_kind_inside_an_answer_only() -> None:
    exporter = memory()
    tr = configure(exporter)
    llm = pl.ScriptedLlm(lambda system, contents, schema: STEP, search_script=lambda s, p: ("знайдено", None))
    with tr.root("reply"):
        list(llm.stream_json("sys", TURNS, StepOutcome, None))
        llm.generate_json("sys", TURNS, StepOutcome, None)
        llm.search_text("sys", "Скільки коштує оренда?", None)
    list(llm.stream_json("sys", TURNS, StepOutcome, None))
    tr.flush()
    got = spans(exporter)
    llm_spans = sorted(named(got, "llm"), key=lambda s: s.start_time or 0)
    assert [attrs(s)["thinkhow.kind"] for s in llm_spans] == ["StepOutcome", "StepOutcome", "search"]
    assert all(ancestors(s, got) == ["reply"] for s in llm_spans)
    assert len(got) == 4
