"""The comparison, the router check and the choice of the base (slice eval-set, Hardest seam 1, invariant I3;
slice tester, from the contract, not the code)."""

import json
from pathlib import Path
from typing import Any

import pytest
from es_fakes import Clock, Stand, case, er, go, report, row


def test_compare_one_to_zero_is_worse_and_zero_to_one_is_better() -> None:
    before = [row("x", c1=1, c2=0)]
    after = [row("x", c1=0, c2=1)]
    cmp = er.compare(before, after)
    assert cmp.worse == [("x", "c1")]
    assert cmp.better == [("x", "c2")]
    assert cmp.status_worse == [] and cmp.unknown == []


def test_compare_router_ok_is_a_check() -> None:
    cmp = er.compare([row("x", router_ok=True, c1=1)], [row("x", router_ok=False, c1=1)])
    assert cmp.worse == [("x", "router_ok")]


def test_compare_ok_to_unavailable_is_status_worse_and_back_is_status_better() -> None:
    ok = [row("x", c1=1)]
    down = [row("x", status="unavailable", c1=None)]
    assert er.compare(ok, down).status_worse == ["x"]
    assert er.compare(ok, down).worse == []
    assert er.compare(down, ok).status_better == ["x"]


def test_compare_none_on_either_side_at_ok_is_unknown_never_worse() -> None:
    cmp = er.compare([row("x", c1=1, c2=None)], [row("x", c1=None, c2=0)])
    assert cmp.worse == [] and cmp.better == []
    assert sorted(cmp.unknown) == [("x", "c1"), ("x", "c2")]


def test_compare_new_gone_and_draft_like_new_and_gone() -> None:
    before = [row("a", c1=1), row("b", c1=1), row("d", status="draft")]
    after = [row("a", status="draft"), row("c", c1=1), row("d", c1=1)]
    cmp = er.compare(before, after)
    assert sorted(cmp.gone) == ["a", "b"]
    assert sorted(cmp.new) == ["c", "d"]
    assert cmp.status_worse == [] and cmp.status_better == [] and cmp.worse == []


@pytest.mark.parametrize(
    ("decisions", "expected"),
    [
        ([{"kind": "choose", "card_id": "c", "candidates": []}], True),
        ([{"kind": "ask", "card_id": None, "candidates": [{"card_id": "c", "why": "w"}]}], True),
        ([{"kind": "offer", "card_id": None, "candidates": [{"card_id": "d", "why": "w"}]}], True),
        ([{"kind": "offer", "card_id": None, "candidates": [{"card_id": "e", "why": "w"}]}], False),
        ([{"kind": "answer", "card_id": None, "candidates": [{"card_id": "c", "why": "w"}]}], False),
        ([{"kind": "end", "card_id": None, "candidates": [{"card_id": "c", "why": "w"}]}], False),
        ([{"kind": "ask", "card_id": None, "candidates": []}], False),
        ([], False),
        (
            [
                {"kind": "answer", "card_id": None, "candidates": []},
                {"kind": "choose", "card_id": "c", "candidates": []},
            ],
            False,
        ),
    ],
)
def test_router_ok_takes_the_first_card_of_the_first_decision(
    decisions: list[dict[str, Any]], expected: bool
) -> None:
    assert er.router_ok(er.Expect(card="c", also_ok=["d"]), decisions) is expected


def test_router_ok_is_none_when_no_card_is_expected() -> None:
    assert er.router_ok(er.Expect(card=None, also_ok=[]), [{"kind": "answer", "candidates": []}]) is None


def test_base_is_the_latest_full_run_not_only_and_not_exit_2(tmp_path: Path) -> None:
    clock = Clock()
    x = case("x")
    good = go([x], Stand({"x": [{}]}), tmp_path, clock, label="good")
    assert good.exit == 0
    down = go([x], Stand({"x": [{"status": "unavailable"}]}), tmp_path, clock, label="down")
    assert down.exit == 2
    partial = go([x], Stand({"x": [{}]}), tmp_path, clock, only=["x"], label="partial")
    base = er.choose_base(tmp_path)
    assert base is not None
    assert Path(base.path) == Path(good.json_path)
    assert Path(base.path) not in (Path(down.json_path), Path(partial.json_path))


def test_base_of_another_schema_is_refused(tmp_path: Path) -> None:
    result = go([case("x")], Stand({"x": [{}]}), tmp_path, Clock(), label="old")
    data = report(result)
    data["meta"]["schema"] = 2
    Path(result.json_path).write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(er.BaseError):
        er.choose_base(tmp_path)


def test_I3_compare_is_symmetric() -> None:
    a = [
        row("p", router_ok=True, c1=1, c2=0, c3=None),
        row("q", status="unavailable", c1=None),
        row("r", c1=0),
        row("s", status="draft"),
        row("t", c1=1),
    ]
    b = [
        row("t", c1=0),
        row("s", c1=1),
        row("r", status="judge_unavailable", c1=None),
        row("q", c1=1),
        row("p", router_ok=False, c1=None, c2=1, c3=0),
        row("u", c1=1),
    ]
    for left, right in ((a, b), (b, a), (a, a), ([], b)):
        ab, ba = er.compare(left, right), er.compare(right, left)
        assert sorted(ab.worse) == sorted(ba.better)
        assert sorted(ab.better) == sorted(ba.worse)
        assert sorted(ab.status_worse) == sorted(ba.status_better)
        assert sorted(ab.status_better) == sorted(ba.status_worse)
    ab = er.compare(a, b)
    assert sorted(ab.worse) == [("p", "router_ok"), ("t", "c1")]
    assert sorted(ab.better) == [("p", "c2")]
    assert ab.status_worse == ["r"] and ab.status_better == ["q"]
