"""answer-trace — one trace per answer through `workspace.reply` (Seams 1, 2, 3, 4, 4d, 4e).

Slice tester, written from `.engine/slices/answer-trace.md`, not from the code. Spans are read after the
answer ended without calling `flush` where the contract says `_answer` flushes itself.
"""

from __future__ import annotations

import contextvars
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from at_fakes import (
    ALICE,
    T0,
    Gemini,
    HangingExporter,
    Plan,
    RaisingExporter,
    ancestors,
    answer,
    ask,
    attr_list,
    attrs,
    card_raw,
    choose,
    configure,
    decisions,
    fa,
    facilitate,
    files,
    hex16,
    hex32,
    llm_calls,
    memory,
    named,
    offer,
    one,
    parent_id,
    put_routing_bytes,
    raw_routing,
    reset_tracing,
    roots,
    routing_path,
    scripted,
    span_id,
    spans,
    store_at,
    topic,
    trace_of,
    tracing,
    vertex,
)

from thinkhow.facilitation import deep
from thinkhow.facilitation.types import PendingDeep
from thinkhow.platform.research import Planned, ResearchUnavailable
from thinkhow.workspace import Delta, Failed, reply, topic_routing


@pytest.fixture(autouse=True)
def fresh_trace() -> Iterator[None]:
    reset_tracing()
    yield
    reset_tracing()


# Seam 1 — «усі spans мають один trace id, корінь `reply` без батька; прямі батьки: `route` і `lead` — діти
#  `reply`, `llm` роутера — дитина `route`, `llm` картки — дитина `lead`»
def test_one_answer_is_one_trace_with_route_lead_and_llm_spans_in_their_places(tmp_path: Path) -> None:
    exporter = memory()
    configure(exporter)
    store = store_at(tmp_path)
    ref = topic(store)
    first = Plan(router=choose("alpha"))
    answer(store, scripted(first), ref, "Хочу відкрити кав'ярню.")
    got = spans(exporter)
    root, route, lead = one(got, "reply"), one(got, "route"), one(got, "lead")
    assert root.parent is None
    assert {trace_of(s) for s in got} == {trace_of(root)}
    assert parent_id(route) == span_id(root)
    assert parent_id(lead) == span_id(root)
    llms = named(got, "llm")
    assert len(llms) == 2
    [router_llm] = [s for s in llms if parent_id(s) == span_id(route)]
    [card_llm] = [s for s in llms if parent_id(s) == span_id(lead)]
    assert attrs(router_llm)["thinkhow.kind"] == first.schemas[0]
    assert attrs(card_llm)["thinkhow.kind"] == first.schemas[1]
    a = attrs(root)
    assert a["thinkhow.topic_id"] == ref.topic_id
    assert str(a["thinkhow.turn"]) == "1"
    assert a["thinkhow.routing"] == routing_path(ref)
    assert attrs(lead)["thinkhow.card_id"] == "alpha"
    assert root.end_time is not None
    assert all(s.end_time is not None and s.end_time <= root.end_time for s in got)
    exporter.clear()
    answer(store, scripted(Plan(router=choose("alpha"))), ref, "Розкажу більше.")
    second = spans(exporter)
    root2 = one(second, "reply")
    assert str(attrs(root2)["thinkhow.turn"]) == "3"
    assert root2.parent is None
    assert trace_of(root2) != trace_of(root)
    assert {trace_of(s) for s in second} == {trace_of(root2)}


# «після рішення атрибути `thinkhow.decision.kind|card_id|candidates`» — candidates of an offer, in order
def test_route_span_names_the_decision_kind_card_and_candidates(tmp_path: Path) -> None:
    exporter = memory()
    configure(exporter)
    store = store_at(tmp_path)
    ref = topic(store)
    answer(store, scripted(Plan(router=choose("beta"))), ref, "Хочу відкрити кав'ярню.")
    chose = attrs(one(spans(exporter), "route"))
    assert chose["thinkhow.decision.kind"] == "choose"
    assert chose["thinkhow.decision.card_id"] == "beta"
    assert "thinkhow.decision.candidates" not in chose
    other = topic(store)
    exporter.clear()
    answer(store, scripted(Plan(router=offer("beta", "alpha"))), other, "Не знаю, з чого почати.")
    offered = attrs(one(spans(exporter), "route"))
    assert offered["thinkhow.decision.kind"] == "offer"
    assert attr_list(offered["thinkhow.decision.candidates"]) == ["beta", "alpha"]
    assert "thinkhow.decision.card_id" not in offered


# Seam 4d — «Span `route` для рішення з `card_id` None і `candidates: []` не має labels
#  `thinkhow.decision.card_id` і `thinkhow.decision.candidates` (не `"[]"`, не `"None"`).»
def test_route_span_of_an_ask_has_no_card_id_and_no_candidates_labels(tmp_path: Path) -> None:
    exporter = memory()
    configure(exporter)
    store = store_at(tmp_path)
    ref = topic(store)
    answer(store, scripted(Plan(router=ask())), ref, "Щось мене гризе.")
    a = attrs(one(spans(exporter), "route"))
    assert a["thinkhow.decision.kind"] == "ask"
    assert "thinkhow.decision.card_id" not in a
    assert "thinkhow.decision.candidates" not in a


# Seam 2a — «Відповідь споживається потоком, як `_Finishing` (`copy_context().run` в іншому потоці), — spans
#  усе одно в одному trace і `trace_id` у `routing.json` той самий.»
def test_an_answer_consumed_in_another_thread_is_still_one_trace(tmp_path: Path) -> None:
    exporter = memory()
    configure(exporter)
    store = store_at(tmp_path)
    ref = topic(store)
    gen = reply(store, scripted(Plan(router=choose("alpha"))), ALICE, ref, "Хочу відкрити кав'ярню.", T0)
    out: list[Any] = []
    ctx = contextvars.copy_context()
    worker = threading.Thread(target=ctx.run, args=(lambda: out.extend(gen),))
    worker.start()
    worker.join(30)
    assert out, "the answer produced no events"
    got = spans(exporter)
    root = one(got, "reply")
    assert {s.name for s in got} >= {"reply", "route", "lead", "llm"}
    assert {trace_of(s) for s in got} == {trace_of(root)}
    [decision] = decisions(store, ref)
    assert decision["trace_id"] == hex32(trace_of(root))


# Seam 2b — «Дві відповіді двох тем, кожна у своєму потоці під своїм `copy_context().run`,
#  просуваються по черзі (бар'єр між їхніми дельтами): два різні trace id, жоден span однієї не має
#  батьком span іншої, `routing.json` і рядки `llm_call` кожної теми несуть id саме її trace.»
def test_two_answers_in_two_threads_keep_their_own_traces(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    exporter = memory()
    configure(exporter)
    store = store_at(tmp_path)
    refs = [topic(store), topic(store)]
    barrier = threading.Barrier(2, timeout=20)
    errors: list[BaseException] = []

    def one_answer(index: int) -> None:
        client = Gemini(
            generate_raw=choose("alpha"), stream_raw=card_raw(f"Відповідь {index}."), gate=barrier.wait
        )
        try:
            list(reply(store, facilitate(vertex(client)), ALICE, refs[index], f"Тема {index}.", T0))
        except BaseException as exc:  # the test reports it below
            errors.append(exc)

    capsys.readouterr()
    threads = [
        threading.Thread(target=contextvars.copy_context().run, args=(one_answer, i)) for i in range(2)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert errors == []
    lines = llm_calls(capsys.readouterr().out)
    got = spans(exporter)
    root_of = {attrs(r)["thinkhow.topic_id"]: r for r in named(got, "reply")}
    assert set(root_of) == {r.topic_id for r in refs}
    traces = {r.topic_id: trace_of(root_of[r.topic_id]) for r in refs}
    assert len(set(traces.values())) == 2
    by_id = {span_id(s): s for s in got}
    for s in got:
        if s.parent is not None:
            assert trace_of(by_id[s.parent.span_id]) == trace_of(s)
    for r in refs:
        [decision] = decisions(store, r)
        assert decision["trace_id"] == hex32(traces[r.topic_id])
    llm_by_id = {hex16(span_id(s)): s for s in named(got, "llm")}
    assert len(lines) == 4
    for line in lines:
        own = llm_by_id[line["logging.googleapis.com/spanId"]]
        assert line["trace_id"] == hex32(trace_of(own))
    assert {line["trace_id"] for line in lines} == {hex32(t) for t in traces.values()}


OLD = (
    '{"turn":0,"rev":{"rev":3,"n":7},"kind":"ask","profile":null,"candidates":[],"card_id":null,'
    '"end":null,"why":"давнє питання"}'
)


# Seam 3 — «перше рішення зберігає id першого trace, друге — другого; старе рішення без `trace_id` читається
#  і переписується без нього.»
def test_each_new_decision_keeps_its_own_answers_trace_and_an_old_one_is_rewritten_without_it(
    tmp_path: Path,
) -> None:
    exporter = memory()
    configure(exporter)
    store = store_at(tmp_path)
    ref = topic(store)
    put_routing_bytes(store, ref, ('{"decisions":[' + OLD + "]}").encode())
    old: Any = topic_routing(store, ref)[0]
    assert old.trace_id is None
    answer(store, scripted(Plan(router=ask())), ref, "Щось мене гризе.")
    answer(store, scripted(Plan(router=choose("alpha"))), ref, "Мабуть, кав'ярня.")
    first, second = roots(spans(exporter))
    got = decisions(store, ref)
    assert [d["kind"] for d in got] == ["ask", "ask", "choose"]
    assert "trace_id" not in got[0]
    assert got[1]["trace_id"] == hex32(trace_of(first))
    assert got[2]["trace_id"] == hex32(trace_of(second))
    assert raw_routing(store, ref).startswith(('{"decisions":[' + OLD + ",").encode())


def baseline(tmp_path: Path, plan: Plan, text: str) -> tuple[list[Any], dict[str, Any]]:
    """The same answer with tracing never configured."""
    tr = tracing()
    tr.reset()
    store = store_at(tmp_path / "baseline")
    ref = topic(store)
    got = answer(store, scripted(plan), ref, text)
    return got, files(store, ref)


# Seam 4a — «Експортер, що кидає на `export`» … «відповідь, `conversation.md` і `routing.json` такі самі,
#  як без tracing. Виключає flush/експорт, що піднімає виняток у генератор.»
def test_an_exporter_that_raises_leaves_the_answer_as_it_is_without_tracing(tmp_path: Path) -> None:
    want_events, want_files = baseline(tmp_path, Plan(router=choose("alpha")), "Хочу відкрити кав'ярню.")
    raising = RaisingExporter()
    configure(raising)
    store = store_at(tmp_path / "traced")
    ref = topic(store)
    got = answer(store, scripted(Plan(router=choose("alpha"))), ref, "Хочу відкрити кав'ярню.")
    assert got == want_events
    assert files(store, ref) == want_files
    assert raising.calls >= 1, "the answer's spans never reached the exporter"


# Seam 4b — «фейковий експортер, що висить довше за межу `flush`» … «`_answer` закінчується, `flush`
#  повертається не пізніше ніж за `timeout_s` (+ запас) і нічого не кидає»
def test_an_exporter_that_hangs_does_not_hold_the_answer(tmp_path: Path) -> None:
    want_events, want_files = baseline(tmp_path, Plan(router=choose("alpha")), "Хочу відкрити кав'ярню.")
    hanging = HangingExporter()
    tr = configure(hanging)
    try:
        store = store_at(tmp_path / "traced")
        ref = topic(store)
        started = time.monotonic()
        got = answer(store, scripted(Plan(router=choose("alpha"))), ref, "Хочу відкрити кав'ярню.")
        took = time.monotonic() - started
        assert took < 3.0 + 2.0, took
        assert hanging.entered.wait(5.0), "the answer's flush never reached the exporter"
        assert got == want_events
        assert files(store, ref) == want_files
        started = time.monotonic()
        tr.flush(0.2)
        assert time.monotonic() - started < 0.2 + 1.0
    finally:
        hanging.release.set()


# Seam 4 — «відповідь, що закінчилась `Failed` (фасилітатор кинув виняток), — її spans (`reply` і вже
#  відкриті дочірні) експортовано, корінь закрито. Виключає flush лише після `Answered`.»
def test_a_failed_answer_exports_its_root_and_the_children_already_open(tmp_path: Path) -> None:
    exporter = memory()
    configure(exporter)
    store = store_at(tmp_path)
    ref = topic(store)
    got = answer(
        store, scripted(Plan(router=choose("alpha"), fail_card=True)), ref, "Хочу відкрити кав'ярню."
    )
    assert isinstance(got[-1], Failed)
    exported = spans(exporter)
    root, lead = one(exported, "reply"), one(exported, "lead")
    assert root.end_time is not None
    assert parent_id(lead) == span_id(root)
    assert one(exported, "route").parent is not None
    assert {trace_of(s) for s in exported} == {trace_of(root)}


# «Закриття кореня і `trace.flush()` — у `finally`, що покриває кожен вихід `_answer`» …
#  «і закриття генератора (`GeneratorExit`) — spans невдалої відповіді відправляються так само.»
def test_closing_the_answer_generator_exports_its_spans(tmp_path: Path) -> None:
    exporter = memory()
    configure(exporter)
    store = store_at(tmp_path)
    ref = topic(store)
    gen: Any = reply(store, scripted(Plan(router=choose("alpha"))), ALICE, ref, "Хочу відкрити кав'ярню.", T0)
    for event in gen:
        if isinstance(event, Delta):
            break
    gen.close()
    exported = spans(exporter)
    root = one(exported, "reply")
    assert root.parent is None
    assert parent_id(one(exported, "lead")) == span_id(root)


PENDING = PendingDeep(
    question="Як компанії купують консалтинг?",
    intro="Ось план дослідження. Запускати?",
    plan="1. Ринок. 2. Канали.",
    plan_id="plan-at-1",
    deepest=False,
    started="Дослідження запущено.",
    failed="Не вдалося запустити дослідження.",
)


class Agent:
    def __init__(self, fail: bool) -> None:
        self.fail = fail
        self.starts = 0

    def plan(self, brief: str, previous: str | None) -> Planned:
        raise AssertionError("plan is not part of this scenario")

    def start(self, plan_id: str, plan: str, brief: str, deepest: bool) -> str:
        self.starts += 1
        if self.fail:
            raise ResearchUnavailable("the agent is down (test double)")
        return "research-at-1"

    def state(self, research_id: str) -> Any:
        raise AssertionError("state is not part of this scenario")


# Seam 4e — «`deep_agreed` (згода на глибоке дослідження) всередині кореня `reply` з фейковим `Researcher`:
#  рівно один span `research.start`, у тому самому trace, нащадок `reply`; виняток `researcher.start`
#  не змінює поведінки (подія та сама, що без tracing).»
def test_deep_agreed_inside_an_answer_has_one_research_start_span(tmp_path: Path) -> None:
    ctx = fa.context(routing=(), card_id="alpha")
    tr = tracing()
    want = {fail: list(deep.deep_agreed(PENDING, ctx, Agent(fail))) for fail in (False, True)}
    for fail in (False, True):
        tr.reset()
        exporter = memory()
        configure(exporter)
        agent = Agent(fail)
        with tr.root("reply"):
            got = list(deep.deep_agreed(PENDING, ctx, agent))
        tr.flush()
        assert got == want[fail]
        assert agent.starts == 1
        exported = spans(exporter)
        root, started = one(exported, "reply"), one(exported, "research.start")
        assert trace_of(started) == trace_of(root)
        assert "reply" in ancestors(started, exported)
