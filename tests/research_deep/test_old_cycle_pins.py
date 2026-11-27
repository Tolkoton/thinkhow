"""Pins of the old deep cycle's helpers (research-deep), written before deep-research-agent removes them: what
`_search_one`, `_search_all`, `_findings`, `_united_sources`, `_united_queries`, `_suggestions`, `_fact_items`
and `_Searched` did, so their removal is a decision the history shows (delete guard, way 1). Runs on the code
before the change; removed together with that code."""

from typing import Any

import pytest

from thinkhow.facilitation import deep
from thinkhow.facilitation.types import FacilitationContext, MapItem, ProblemMap, Source
from thinkhow.platform import llm as model

REV = (1, 1)


class _Llm:
    def __init__(self, fail: set[str]) -> None:
        self.fail = fail

    def search_text(self, system: str, question: str, rev: Any) -> tuple[str, model.Found]:
        if question in self.fail:
            raise model.LlmUnavailable("down")
        found = model.Found((f"q:{question}",), (Source("t", f"https://x/{question}"),), f"<s>{question}</s>")
        return f"text {question}", found


def _ctx(items: list[MapItem] | None = None) -> FacilitationContext:
    return FacilitationContext("pre-mortem", [], ProblemMap(items=items or []), 3, "hi")


def test_search_one_drops_an_unanswered_search() -> None:
    assert deep._search_one(_Llm({"a"}), "sys", "a", REV) is None  # type: ignore[arg-type]
    got = deep._search_one(_Llm(set()), "sys", "b", REV)  # type: ignore[arg-type]
    assert isinstance(got, deep._Searched) and got.text == "text b"


def test_search_all_keeps_the_order_and_fails_only_when_all_fail() -> None:
    got = deep._search_all(["a", "b", "c"], _ctx(), _Llm({"b"}), REV)  # type: ignore[arg-type]
    assert [s.question for s in got] == ["a", "c"]
    with pytest.raises(model.LlmUnavailable):
        deep._search_all(["a", "b"], _ctx(), _Llm({"a", "b"}), REV)  # type: ignore[arg-type]


def test_findings_united_and_suggestions() -> None:
    one = deep._Searched("a", "ta", model.Found(("q1", "q2"), (Source("A", "https://a"),), None))
    two = deep._Searched(
        "b", "tb", model.Found(("q2",), (Source("A2", "https://a"), Source("B", "https://b")), "<x>")
    )
    none = deep._Searched("c", "tc", None)
    assert deep._findings("Q", [one, two]) == "[Питання людини]\nQ\n\n[Знахідки]\n## a\nta\n\n## b\ntb"
    assert deep._united_sources([one, two, none]) == (Source("A", "https://a"), Source("B", "https://b"))
    assert deep._united_queries([one, two, none]) == ("q1", "q2")
    assert deep._suggestions([one, two, none]) == "<x>"
    assert deep._suggestions([one]) is None


def test_fact_items_get_ids_free_in_the_map_and_the_answer() -> None:
    ctx = _ctx([MapItem(id="d3-1", type="fact", text="x", turn="t1")])
    got = deep._fact_items(["f1", "f2"], ctx, frozenset({"d3-2"}))
    assert [(u.id, u.text, u.turn) for u in got] == [("d3-3", "f1", "t3"), ("d3-4", "f2", "t3")]
