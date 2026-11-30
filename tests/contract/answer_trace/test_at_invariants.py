"""answer-trace — invariants I1, I2, I3 (I4 is in `test_at_llm.py`).

Slice tester, written from `.engine/slices/answer-trace.md` «Invariants», not from the code. The inputs are
chosen by hand inside each rule's «Domain»: reply, retry and document; a failed answer and one after it;
answers with 0, 1 and 2 router decisions; a history with and without `trace_id`; answers in two threads.
"""

from __future__ import annotations

import contextvars
import json
import threading
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from at_fakes import (
    ALICE,
    T0,
    Plan,
    RaisingExporter,
    answer,
    ask,
    card_raw,
    choose,
    configure,
    decisions,
    files,
    hex32,
    memory,
    named,
    put_routing_bytes,
    raw_routing,
    reset_tracing,
    roots,
    scripted,
    span_id,
    spans,
    store_at,
    topic,
    trace_of,
    tracing,
)
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from thinkhow.platform.storage import LocalStorage
from thinkhow.workspace import Answered, Failed, TopicRef, add_document, reply, retry


@pytest.fixture(autouse=True)
def fresh_trace() -> Iterator[None]:
    reset_tracing()
    yield
    reset_tracing()


def scenario(store: LocalStorage, ref: TopicRef) -> list[tuple[list[Any], dict[str, Any]]]:
    """reply (router chooses, card answers) → reply that fails (card's model is down) → retry → document."""
    steps: list[tuple[list[Any], dict[str, Any]]] = []
    got = answer(store, scripted(Plan(router=choose("alpha"))), ref, "Хочу відкрити кав'ярню.")
    steps.append((got, files(store, ref)))
    got = answer(store, scripted(Plan(router=choose("alpha"), fail_card=True)), ref, "Де взяти гроші?")
    steps.append((got, files(store, ref)))
    got = list(retry(store, scripted(Plan(card=card_raw("Звідки зазвичай беруть гроші?"))), ALICE, ref, T0))
    steps.append((got, files(store, ref)))
    fac = scripted(Plan(card=card_raw("Прочитав нотатки. Що з них головне?")))
    got = list(add_document(store, fac, ALICE, ref, "notes.txt", "Нотатки про кав'ярню".encode(), T0))
    steps.append((got, files(store, ref)))
    return steps


# I1 — «Tracing не змінює відповіді: ті самі події, `conversation.md`, `map.json`, `routing.json` (крім поля
#  `trace_id`), що й з вимкненим tracing.»
def test_I1_tracing_on_off_or_failing_leaves_reply_retry_and_document_the_same(tmp_path: Path) -> None:
    tr = tracing()
    store = store_at(tmp_path / "off")
    want = scenario(store, topic(store))
    assert isinstance(want[0][0][-1], Answered) and isinstance(want[1][0][-1], Failed)
    for name, exporter in (("on", memory()), ("raising", RaisingExporter())):
        tr.reset()
        configure(exporter)
        store = store_at(tmp_path / name)
        ref = topic(store)
        got = scenario(store, ref)
        assert got == want, name
        if isinstance(exporter, InMemorySpanExporter):
            assert len(roots(spans(exporter))) == 4
            assert all("trace_id" in d for d in decisions(store, ref))


def traces(items: list[ReadableSpan]) -> dict[int, list[ReadableSpan]]:
    grouped: dict[int, list[ReadableSpan]] = {}
    for s in items:
        grouped.setdefault(trace_of(s), []).append(s)
    return grouped


# I2 — «Усі spans однієї відповіді мають один trace id, а spans різних відповідей — різні.»
def test_I2_each_answer_is_one_trace_whatever_its_calls_and_threads(tmp_path: Path) -> None:
    exporter = memory()
    configure(exporter)
    store = store_at(tmp_path)
    ref = topic(store)
    answer(store, scripted(Plan(router=ask())), ref, "Щось мене гризе.")
    answer(store, scripted(Plan(router=choose("alpha"))), ref, "Мабуть, кав'ярня.")
    answer(store, scripted(Plan(router=choose("alpha"))), ref, "Розкажу більше.")
    sequential = roots(spans(exporter))
    assert len(sequential) == 3
    llm_count = Counter(trace_of(s) for s in named(spans(exporter), "llm"))
    assert [llm_count[trace_of(r)] for r in sequential] == [1, 2, 1]
    barrier = threading.Barrier(2, timeout=20)
    others = [topic(store), topic(store)]
    errors: list[BaseException] = []

    def run(index: int) -> None:
        fac = scripted(
            Plan(router=choose("beta"), card=card_raw(f"Відповідь {index}.", "b_one"), gate=barrier.wait)
        )
        try:
            list(reply(store, fac, ALICE, others[index], f"Тема {index}.", T0))
        except BaseException as exc:  # reported below
            errors.append(exc)

    threads = [threading.Thread(target=contextvars.copy_context().run, args=(run, i)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert errors == []
    got = spans(exporter)
    grouped = traces(got)
    assert len(grouped) == 5
    by_id = {span_id(s): s for s in got}
    for members in grouped.values():
        assert [s.name for s in members].count("reply") == 1
        for s in members:
            if s.parent is not None:
                assert trace_of(by_id[s.parent.span_id]) == trace_of(s)


OLD = (
    '{"turn":0,"rev":{"rev":3,"n":7},"kind":"ask","profile":null,"candidates":[],"card_id":null,'
    '"end":null,"why":"давнє питання"}'
)
OLD_TRACED = {
    "turn": 0,
    "rev": {"rev": 3, "n": 7},
    "kind": "ask",
    "profile": None,
    "candidates": [],
    "card_id": None,
    "end": None,
    "why": "ще одне давнє питання",
    "trace_id": "0123456789abcdef0123456789abcdef",
}


# I3 — «Кожне рішення роутера, яке відповідь додає в `routing.json`, має `trace_id` цієї відповіді; рішення,
#  записані раніше, не змінюються.»
def test_I3_new_decisions_carry_their_answers_trace_and_earlier_ones_stay_as_they_were(
    tmp_path: Path,
) -> None:
    exporter = memory()
    configure(exporter)
    store = store_at(tmp_path)
    ref = topic(store)
    traced = json.dumps(OLD_TRACED, ensure_ascii=False, separators=(",", ":"))
    put_routing_bytes(store, ref, ('{"decisions":[' + OLD + "," + traced + "]}").encode())
    answer(store, scripted(Plan(router=ask())), ref, "Щось мене гризе.")
    answer(
        store,
        scripted(Plan(router=choose("alpha"), card=card_raw("Готово.", "a_two", True))),
        ref,
        "Кав'ярня.",
    )
    answer(
        store, scripted(Plan(router=choose("beta"), card=card_raw("Почнімо.", "b_one"))), ref, "Тепер інше."
    )
    answer(store, scripted(Plan(router=choose("beta"), card=card_raw("Далі.", "b_one"))), ref, "Продовжимо.")
    t1, t2, t3, t4 = (hex32(trace_of(r)) for r in roots(spans(exporter)))
    got = decisions(store, ref)
    assert [(d["turn"], d["kind"], d["card_id"]) for d in got] == [
        (0, "ask", None),
        (0, "ask", None),
        (1, "ask", None),
        (3, "choose", "alpha"),
        (3, "end", "alpha"),
        (5, "choose", "beta"),
    ]
    assert "trace_id" not in got[0]
    assert got[1] == OLD_TRACED
    assert [d["trace_id"] for d in got[2:]] == [t1, t2, t2, t3]
    assert t4 not in [d.get("trace_id") for d in got]
    assert all({"profile", "card_id", "end"} <= set(d) for d in got)
    assert raw_routing(store, ref).startswith(('{"decisions":[' + OLD + ",").encode())
