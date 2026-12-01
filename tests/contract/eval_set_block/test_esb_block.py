"""Block tests of feature eval-tracing: the connection answer-trace → eval-set, and the acceptance
criterion of the set run (AC3), offline. The real stand of `scripts/eval_run.py` drives the real product
(workspace, router, facilitator, tracing) with a fake Gemini and an OTLP exporter that keeps its spans;
nothing goes to the network.

Slice tester, mode `block`: written from the contracts and the public signatures, not from the code.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from esb_fakes import (
    CARD,
    PERSON,
    Clock,
    Judge,
    Repo,
    er,
    hex32,
    is_hex32,
    md,
    offline,
    report,
    two_turns,
)


def test_block_drive_trace_id_is_the_routing_trace(monkeypatch: pytest.MonkeyPatch) -> None:
    """Driven.trace_id is the trace of the evaluated turn's answer: the id of its `reply` root span (the
    last turn's, not the first's) and the id the routing.json decisions of that turn carry."""
    state = offline(monkeypatch)
    drive, _count = er.stand()

    driven = drive(two_turns("b1"))

    assert driven.status == "ok", driven
    assert is_hex32(driven.trace_id), driven.trace_id
    roots = state.replies()
    assert len(roots) == 2, [s.name for s in state.spans]
    assert hex32(roots[-1]) == driven.trace_id
    assert hex32(roots[0]) != driven.trace_id

    state.spans.clear()
    routed = drive(two_turns("b1r", turns=PERSON[:1]))

    assert routed.status == "ok", routed
    assert routed.decisions, "the router decided on the topic's first turn (it chooses five-whys)"
    assert [d.get("trace_id") for d in routed.decisions] == [routed.trace_id] * len(routed.decisions)
    assert is_hex32(routed.trace_id)
    assert hex32(state.replies()[-1]) == routed.trace_id


def test_block_drive_lines_carry_the_answer_trace(monkeypatch: pytest.MonkeyPatch) -> None:
    """The `llm_call` lines the stand returns carry the evaluated answer's trace: one line per `llm` span
    of that trace, each with the same trace id."""
    state = offline(monkeypatch)
    drive, _count = er.stand()

    driven = drive(two_turns("b2"))

    assert driven.status == "ok", driven
    mine = [line for line in driven.lines if line.get("trace_id") == driven.trace_id]
    assert all(line.get("event") == "llm_call" for line in mine), mine
    assert len(mine) == len(state.in_trace(driven.trace_id, "llm")) >= 1


def test_block_run_row_names_the_answer_trace(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A run over the real stand: the report row has the trace id of the evaluated answer's `reply` span,
    the router's decision from routing.json (`choose` → `five-whys`, so `router_ok` is True), and the
    `.md` names the trace id."""
    state = offline(monkeypatch)
    drive, count = er.stand()
    case = two_turns("b3", turns=PERSON[:1])

    result = er.run([case], drive, Judge(), count, Clock(), Repo(), tmp_path, None)

    rows = {r["id"]: r for r in report(result)["rows"]}
    row = rows["b3"]
    assert row["status"] == "ok", row
    trace = hex32(state.replies()[-1])
    assert row["trace_id"] == trace
    assert row["router"]["kind"] == "choose"
    assert row["router"]["card_id"] == CARD
    assert row["router_ok"] is True
    assert trace in md(result)


def test_block_judge_context_holds_the_product_replies(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The judge's context is the stand's transcript: the person's first turn and the product's own first
    reply of this run («Відповідь продукту 1»), in that order, before the person's evaluated turn; the
    response judged is the reply to the last turn («Відповідь продукту 2»)."""
    offline(monkeypatch)
    drive, count = er.stand()
    judge = Judge()

    er.run([two_turns("b4")], drive, judge, count, Clock(), Repo(), tmp_path, None)

    assert judge.calls, "the judge was called"
    for _criterion, context, response in judge.calls:
        assert response == "Відповідь продукту 2"
        first = context.find(PERSON[0])
        reply1 = context.find("Відповідь продукту 1")
        second = context.find(PERSON[1])
        assert -1 < first < reply1 < second, context


def test_block_second_run_compares_with_the_first(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """AC3 offline: two full runs on the same code over the real stand; the second chooses the first as
    its base, names its `.json`, and with the same scores exits 0; both have a row per case with status
    ok and a score for each criterion and the situation."""
    offline(monkeypatch)
    drive, count = er.stand()
    cases = [two_turns("b5"), two_turns("b6", card=None, criteria=("c1", "c2"))]
    clock = Clock()

    first = er.run(
        cases, drive, Judge(), count, clock, Repo(), tmp_path, er.choose_base(tmp_path), label="перший"
    )
    second = er.run(
        cases, drive, Judge(), count, clock, Repo(), tmp_path, er.choose_base(tmp_path), label="другий"
    )

    assert first.exit == 0
    assert second.exit == 0
    assert Path(first.json_path).name in md(second)
    for result in (first, second):
        rows = {r["id"]: r for r in report(result)["rows"]}
        assert sorted(rows) == ["b5", "b6"]
        assert rows["b5"]["scores"] == {"c1": 1, "situation": 1}
        assert rows["b6"]["scores"] == {"c1": 1, "c2": 1, "situation": 1}
        assert all(r["status"] == "ok" for r in rows.values())
