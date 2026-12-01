"""Slice eval-set (task 316): the case set, the run with the judge, the comparison with the base, offline.

Contract: `.engine/slices/eval-set.md`. Everything runs through `eval_run.run` with fake `drive`, `judge`,
`count_tokens`, `now` and `repo` (Seam «Залежності»), and through `eval_run.due` on a temporary git
repository.
"""

import importlib.util
import json
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))


def _load(name: str) -> Any:
    """A script of `scripts/` as a module (typed Any: scripts are not a package mypy checks)."""
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


er = _load("eval_run")

ROOT = Path(__file__).resolve().parents[1]
T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


# --- fakes ---------------------------------------------------------------------------------------------


def case(cid: str, criteria: tuple[str, ...] = ("one_question",), card: str | None = "issue-tree") -> Any:
    return er.Case(
        id=cid,
        source="test",
        draft=False,
        turns=[er.Turn(text=f"репліка {cid}", document=None)],
        expect=er.Expect(card=card, also_ok=[]),
        criteria=[(c, f"текст {c}") for c in criteria],
        situation=f"ситуація {cid}",
    )


def draft(cid: str) -> Any:
    c = case(cid)
    return er.Case(**{**c.__dict__, "draft": True})


@dataclass
class Product:
    """`drive`: per case id a list of answers, one per call (the last repeats); counts the calls."""

    plan: dict[str, list[str]] = field(default_factory=dict)  # "ok" | "unavailable"
    card: str = "issue-tree"
    calls: dict[str, int] = field(default_factory=dict)
    earlier: list[str] = field(default_factory=list)

    def __call__(self, c: Any) -> Any:
        n = self.calls.get(c.id, 0)
        self.calls[c.id] = n + 1
        states = self.plan.get(c.id, ["ok"])
        state = states[min(n, len(states) - 1)]
        transcript = [{"role": "user", "text": t.text} for t in c.turns]
        for text in self.earlier:
            transcript.insert(-1, {"role": "model", "text": text})
        if state == "unavailable":
            return er.Driven(None, [], None, [], "unavailable", transcript)
        decision = {"kind": "choose", "card_id": self.card, "candidates": [], "trace_id": "a" * 32}
        lines = [{"event": "llm_call", "prompt_tokens": 1000, "output_tokens": 100, "thought_tokens": 0}]
        return er.Driven(f"відповідь {c.id}", [decision], "a" * 32, lines, "ok", transcript)


@dataclass
class Judge:
    """Per (case id, criterion id) a list of scores per call (the last repeats); None → judge_unavailable."""

    plan: dict[tuple[str, str], list[int | None]] = field(default_factory=dict)
    contexts: list[str] = field(default_factory=list)
    current: str = ""

    def score(self, criterion: str, context: str, response: str) -> Any:
        self.contexts.append(context)
        cid = response.removeprefix("відповідь ")
        key = next(
            (
                k
                for k in self.plan
                if k[0] == cid
                and (criterion == f"текст {k[1]}" or k[1] == "situation" and criterion.startswith("ситуація"))
            ),
            None,
        )
        if key is None:
            return er.Verdict(1, "так", "ok")
        values = self.plan[key]
        count = self._count.get(key, 0)
        self._count[key] = count + 1
        value = values[min(count, len(values) - 1)]
        if value is None:
            return er.Verdict(None, "HTTP 503", "judge_unavailable")
        return er.Verdict(value, "пояснення", "ok")

    def __post_init__(self) -> None:
        self._count: dict[tuple[str, str], int] = {}


class Repo:
    def __init__(self, head: str = "abc", dirty: bool = False, changed: list[str] | None = None) -> None:
        self._head, self._dirty, self._changed = head, dirty, changed or []

    def head(self) -> str:
        return self._head

    def dirty(self, paths: tuple[str, ...]) -> bool:
        return self._dirty

    def changed_since(self, commit: str, paths: tuple[str, ...]) -> list[str]:
        return list(self._changed)


def clock(*times: datetime) -> Callable[[], datetime]:
    seq = list(times) or [T0]
    state = {"i": 0}

    def now() -> datetime:
        value = seq[min(state["i"], len(seq) - 1)]
        state["i"] += 1
        return value

    return now


def tokens(text: str) -> int:
    return len(text) // 4


def go(
    tmp: Path,
    cases: list[Any],
    product: Product | None = None,
    judge: Judge | None = None,
    at: datetime = T0,
    only: list[str] | None = None,
    count: Callable[[str], int] = tokens,
) -> Any:
    return er.run(
        cases,
        product or Product(),
        judge or Judge(),
        count,
        clock(at),
        Repo(),
        tmp,
        er.choose_base(tmp),
        only=only,
        label="t",
    )


def report(result: Any) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(result.json_path.read_text(encoding="utf-8"))
    return data


def row(result: Any, cid: str) -> dict[str, Any]:
    return next(r for r in report(result)["rows"] if r["id"] == cid)


def later(n: int) -> datetime:
    return T0 + timedelta(hours=n)


# --- Seam 1: comparison and base ------------------------------------------------------------------------


def rows_of(*items: tuple[str, str, dict[str, int | None], bool | None]) -> list[dict[str, Any]]:
    return [{"id": i, "status": s, "scores": sc, "router_ok": ro} for i, s, sc, ro in items]


def test_compare_names_worse_better_status_new_gone_unknown() -> None:
    prev = rows_of(
        ("a", "ok", {"k": 1, "m": 0}, True),
        ("b", "ok", {"k": 1}, True),
        ("c", "ok", {"k": None}, True),
        ("gone", "ok", {"k": 1}, True),
    )
    cur = rows_of(
        ("a", "ok", {"k": 0, "m": 1}, False),
        ("b", "unavailable", {"k": None}, None),
        ("c", "ok", {"k": 0}, True),
        ("new", "ok", {"k": 1}, True),
    )
    got = er.compare(prev, cur)
    assert set(got.worse) == {("a", "k"), ("a", "router_ok")}
    assert set(got.better) == {("a", "m")}
    assert got.status_worse == ["b"]
    assert got.new == ["new"] and got.gone == ["gone"]
    assert ("c", "k") in got.unknown and ("c", "k") not in got.worse


def test_draft_rows_are_new_or_gone_not_a_status_drop() -> None:
    prev = rows_of(("a", "ok", {"k": 1}, True))
    cur = rows_of(("a", "draft", {}, None))
    got = er.compare(prev, cur)
    assert got.status_worse == []
    assert got.gone == ["a"]


@pytest.mark.parametrize(
    "decision, expect, ok",
    [
        ({"kind": "choose", "card_id": "x", "candidates": []}, "x", True),
        ({"kind": "offer", "card_id": None, "candidates": [{"card_id": "x"}, {"card_id": "y"}]}, "x", True),
        ({"kind": "ask", "card_id": None, "candidates": [{"card_id": "y"}]}, "x", False),
        ({"kind": "ask", "card_id": None, "candidates": [{"card_id": "x"}]}, "x", True),
        ({"kind": "answer", "card_id": None, "candidates": [{"card_id": "x"}]}, "x", False),
        ({"kind": "end", "card_id": "x", "candidates": []}, "x", False),
    ],
)
def test_router_ok_by_the_first_card(decision: dict[str, Any], expect: str, ok: bool) -> None:
    assert er.router_ok(er.Expect(card=expect, also_ok=[]), [decision]) is ok


def test_router_ok_without_a_decision_and_without_an_expectation() -> None:
    assert er.router_ok(er.Expect(card="x", also_ok=[]), []) is False
    assert er.router_ok(er.Expect(card=None, also_ok=[]), []) is None
    choose = {"kind": "choose", "card_id": "y", "candidates": []}
    assert er.router_ok(er.Expect(card="x", also_ok=["y"]), [choose]) is True


def write_report(out: Path, name: str, meta: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.json").write_text(json.dumps({"meta": meta, "rows": rows}), encoding="utf-8")


def test_base_is_the_latest_full_run_that_did_not_exit_2(tmp_path: Path) -> None:
    write_report(tmp_path, "2026-12-01T080000Z-a", {"schema": 1, "only": None, "exit": 0, "stamp": "1"}, [])
    write_report(tmp_path, "2026-12-01T090000Z-b", {"schema": 1, "only": None, "exit": 2, "stamp": "2"}, [])
    write_report(tmp_path, "2026-12-01T100000Z-c", {"schema": 1, "only": ["x"], "exit": 0, "stamp": "3"}, [])
    base = er.choose_base(tmp_path)
    assert base is not None and base.meta["stamp"] == "1"


def test_a_base_of_unknown_schema_ends_the_run_with_exit_2(tmp_path: Path) -> None:
    write_report(tmp_path, "2026-12-01T080000Z-a", {"schema": 2, "only": None, "exit": 0}, [])
    with pytest.raises(er.BaseError):
        er.choose_base(tmp_path)


# --- Seam 2: the confirming retry ------------------------------------------------------------------------


def test_a_drop_confirmed_by_the_retry_exits_1(tmp_path: Path) -> None:
    assert go(tmp_path, [case("a"), case("b")]).exit == 0
    judge = Judge({("a", "one_question"): [0, 0]})
    product = Product()
    result = go(tmp_path, [case("a"), case("b")], product, judge, later(1))
    assert result.exit == 1
    assert product.calls == {"a": 2, "b": 1}
    assert {"id": "a", "check": "one_question"} in report(result)["meta"]["open"]
    assert "Погіршилось" in result.md_path.read_text(encoding="utf-8")
    r = row(result, "a")
    assert r["retried"] is True and r["first"]["one_question"] == 0


def test_a_drop_the_retry_does_not_confirm_exits_0(tmp_path: Path) -> None:
    go(tmp_path, [case("a")])
    result = go(tmp_path, [case("a")], judge=Judge({("a", "one_question"): [0, 1]}), at=later(1))
    assert result.exit == 0
    assert report(result)["meta"]["open"] == []
    assert row(result, "a")["scores"]["one_question"] == 1
    assert "повтор не підтвердив" in result.md_path.read_text(encoding="utf-8")


def test_a_retry_without_a_score_confirms(tmp_path: Path) -> None:
    go(tmp_path, [case("a"), case("b")])
    result = go(
        tmp_path, [case("a"), case("b")], judge=Judge({("a", "one_question"): [0, None]}), at=later(1)
    )
    assert result.exit == 1


def test_a_status_drop_confirmed_and_not_confirmed(tmp_path: Path) -> None:
    go(tmp_path, [case("a"), case("b")])
    confirmed = go(
        tmp_path, [case("a"), case("b")], Product({"a": ["unavailable", "unavailable"]}), at=later(1)
    )
    assert confirmed.exit == 1
    assert {"id": "a", "check": "status"} in report(confirmed)["meta"]["open"]
    out2 = tmp_path / "second"
    go(out2, [case("a"), case("b")])
    back = go(out2, [case("a"), case("b")], Product({"a": ["unavailable", "ok"]}), at=later(1))
    assert back.exit == 0


# --- Seam 3: the open drop across runs ------------------------------------------------------------------


def test_an_open_drop_stays_until_it_returns(tmp_path: Path) -> None:
    cases = [case("a"), case("b")]
    go(tmp_path, cases)
    zero = Judge({("a", "one_question"): [0]})
    assert go(tmp_path, cases, judge=zero, at=later(1)).exit == 1
    product3 = Product()
    run3 = go(tmp_path, cases, product3, Judge({("a", "one_question"): [0]}), later(2))
    assert run3.exit == 1 and product3.calls["a"] == 1
    assert {"id": "a", "check": "one_question"} in report(run3)["meta"]["open"]
    run4 = go(tmp_path, cases, judge=Judge({("a", "one_question"): [0]}), at=later(3))
    assert run4.exit == 1
    run5 = go(tmp_path, cases, at=later(4))
    assert run5.exit == 0 and report(run5)["meta"]["open"] == []


def test_an_open_drop_whose_check_is_gone_closes_visibly(tmp_path: Path) -> None:
    go(tmp_path, [case("a", ("one_question", "next_action"))])
    go(
        tmp_path,
        [case("a", ("one_question", "next_action"))],
        judge=Judge({("a", "one_question"): [0]}),
        at=later(1),
    )
    result = go(tmp_path, [case("a", ("next_action",))], at=later(2))
    assert result.exit == 0
    assert "Закрито зникненням" in result.md_path.read_text(encoding="utf-8")
    assert report(result)["meta"]["open"] == []


def test_an_open_drop_closes_when_a_retry_for_another_drop_brings_it_back(tmp_path: Path) -> None:
    cases = [case("a", ("one_question", "next_action"))]
    go(tmp_path, cases)
    go(tmp_path, cases, judge=Judge({("a", "one_question"): [0]}), at=later(1))
    judge = Judge({("a", "one_question"): [0, 1], ("a", "next_action"): [0, 0]})
    result = go(tmp_path, cases, judge=judge, at=later(2))
    assert report(result)["meta"]["open"] == [{"id": "a", "check": "next_action"}]


def test_a_drop_through_a_missing_score_is_still_a_drop(tmp_path: Path) -> None:
    cases = [case("a"), case("b")]
    go(tmp_path, cases)
    go(tmp_path, cases, judge=Judge({("a", "one_question"): [None]}), at=later(1))
    result = go(tmp_path, cases, judge=Judge({("a", "one_question"): [0]}), at=later(2))
    assert result.exit == 1


def test_a_drop_through_a_status_outage_is_still_a_drop(tmp_path: Path) -> None:
    cases = [case("a"), case("b")]
    go(tmp_path, cases)
    go(tmp_path, cases, Product({"a": ["unavailable"]}), at=later(1))
    result = go(tmp_path, cases, judge=Judge({("a", "one_question"): [0]}), at=later(2))
    assert result.exit == 1


# --- Seam 4: loading the cases --------------------------------------------------------------------------


def test_the_set_loads_eleven_valid_cases() -> None:
    cases = er.load_set()
    assert len([c for c in cases if not c.draft]) == 11
    ids = {c.id for c in cases}
    assert {f"fde-{n}" for n in range(1, 7)} | {"fde-n1", "fde-n2", "fde-n3"} <= ids
    assert {"owner-t-84d1517cb1c1", "owner-t-d824f508a729"} <= ids


def test_a_router_case_brings_the_same_turns_and_expectation() -> None:
    by_id = {c.id: c for c in er.load_set()}
    routing = {
        c["id"]: c for c in yaml.safe_load((ROOT / "tests/fixtures/routing/cases.yaml").read_text())["cases"]
    }
    for cid in ("fde-1", "fde-3", "fde-n1"):
        source = routing[cid]
        user = [t for t in source.get("history", []) if t["role"] == "user"] + [source]
        assert [t.text.strip() for t in by_id[cid].turns] == [str(t["text"]).strip() for t in user]
        folder = ROOT / "tests/fixtures/routing"
        docs = [str((folder / t["document"]).resolve()) if t.get("document") else None for t in user]
        assert [t.document for t in by_id[cid].turns] == docs
        assert all(Path(d).is_file() for d in docs if d)
        assert by_id[cid].expect.card == source["expect"]
        assert by_id[cid].expect.also_ok == list(source.get("also_ok", []))


def write_case(folder: Path, name: str, body: dict[str, Any]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.yaml").write_text(yaml.safe_dump(body, allow_unicode=True), encoding="utf-8")


GOOD = {
    "id": "x",
    "source": "s",
    "turns": [{"text": "привіт"}],
    "expect": {"card": None},
    "criteria": ["one_question"],
    "situation": "s",
}


@pytest.mark.parametrize(
    "name, body",
    [
        ("x", {**GOOD, "criteria": ["no_such"]}),
        ("x", {**GOOD, "router_case": "fde-1"}),
        ("y", GOOD),
        ("x", {k: v for k, v in GOOD.items() if k != "turns"} | {"router_case": "no-such-case"}),
        ("x", {k: v for k, v in GOOD.items() if k != "turns"}),
        ("x", {**GOOD, "turns": [{"text": "📎 a.pdf", "document": "no/such/file.txt"}]}),
    ],
)
def test_an_invalid_case_file_fails_before_any_call(tmp_path: Path, name: str, body: dict[str, Any]) -> None:
    write_case(tmp_path, name, body)
    with pytest.raises(er.CaseError) as err:
        er.load_cases(tmp_path, er.load_criteria(er.CRITERIA), er.ROUTER_CASES)
    assert f"{name}.yaml" in str(err.value)


def test_a_draft_is_not_run_and_has_its_row(tmp_path: Path) -> None:
    product = Product()
    result = go(tmp_path, [case("a"), draft("d")], product)
    assert "d" not in product.calls
    assert row(result, "d")["status"] == "draft"


# --- Seam 5: the judge -----------------------------------------------------------------------------------


class Response:
    def __init__(self, status: int, body: dict[str, Any] | str) -> None:
        self.status_code = status
        self._body = body
        self.text = body if isinstance(body, str) else json.dumps(body)

    def json(self) -> Any:
        return self._body


class Session:
    def __init__(self, *answers: Response) -> None:
        self.answers = list(answers)
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def post(self, url: str, json: dict[str, Any], timeout: float) -> Response:  # noqa: A002
        self.calls.append((url, json))
        return self.answers[min(len(self.calls) - 1, len(self.answers) - 1)]


def judge_with(*answers: Response) -> tuple[Any, Session]:
    session = Session(*answers)
    return er.EvalServiceJudge(session, "pocket-lawyer-431614", "gemini-4-argon"), session


def test_the_judge_asks_the_service_with_our_template() -> None:
    judge, session = judge_with(Response(200, {"pointwiseMetricResult": {"score": 0.0, "explanation": "ні"}}))
    verdict = judge.score("Не більше одного питання.", "Людина: привіт", "Що? Як?")
    assert verdict == er.Verdict(0, "ні", "ok")
    url, body = session.calls[0]
    assert url == (
        "https://aiplatform.googleapis.com/v1beta1/projects/pocket-lawyer-431614/locations/global:evaluateInstances"
    )
    metric = body["pointwise_metric_input"]
    assert "Не більше одного питання." in metric["metric_spec"]["metric_prompt_template"]
    assert json.loads(metric["instance"]["json_instance"]) == {
        "prompt": "Людина: привіт",
        "response": "Що? Як?",
    }
    assert body["autorater_config"]["autorater_model"] == (
        "projects/pocket-lawyer-431614/locations/global/publishers/google/models/gemini-4-argon"
    )


@pytest.mark.parametrize(
    "answers, status, calls",
    [
        ([Response(200, {"pointwiseMetricResult": {"score": 3}})], "judge_invalid", 2),
        ([Response(200, {"pointwiseMetricResult": {"explanation": "x"}})], "judge_invalid", 2),
        ([Response(500, "boom")], "judge_unavailable", 2),
        ([Response(400, "request too large")], "judge_unavailable", 2),
        (
            [
                Response(500, "boom"),
                Response(200, {"pointwiseMetricResult": {"score": 1, "explanation": "так"}}),
            ],
            "ok",
            2,
        ),
    ],
)
def test_the_judge_statuses(answers: list[Response], status: str, calls: int) -> None:
    judge, session = judge_with(*answers)
    verdict = judge.score("k", "c", "r")
    assert verdict.status == status
    assert len(session.calls) == calls
    if status == "judge_unavailable":
        assert verdict.score is None and str(answers[0].status_code) in verdict.explanation
    if status == "ok":
        assert verdict.score == 1


# --- Seam 5b and I5: the judge's context ----------------------------------------------------------------


def test_I5_the_judge_sees_the_products_earlier_replies_in_order(tmp_path: Path) -> None:
    judge = Judge()
    c = er.Case(**{**case("a").__dict__, "turns": [er.Turn("перша", None), er.Turn("друга", None)]})
    go(tmp_path, [c], Product(earlier=["A1", "A2"]), judge)
    assert judge.contexts
    for context in judge.contexts:
        assert context.index("A1") < context.index("A2")
        assert "перша" in context


# --- Seam 6: the report ----------------------------------------------------------------------------------


def test_the_report_has_trace_cost_and_a_row_per_case(tmp_path: Path) -> None:
    result = go(tmp_path, [case("a"), case("b"), draft("d")])
    data = report(result)
    assert [r["id"] for r in data["rows"]] == ["a", "b", "d"]
    assert row(result, "a")["trace_id"] == "a" * 32
    cost = data["meta"]["cost"]
    assert cost["product"]["input_tokens"] == 2000 and cost["product"]["output_tokens"] == 200
    assert cost["judge"]["method"] == "count_tokens" and cost["judge"]["input_tokens"] > 0
    assert cost["usd"] > 0
    assert data["meta"]["schema"] == 1 and data["meta"]["only"] is None
    assert "бази немає" in result.md_path.read_text(encoding="utf-8")


def test_a_token_counter_that_fails_falls_back_to_characters(tmp_path: Path) -> None:
    def broken(text: str) -> int:
        raise RuntimeError("no count_tokens")

    result = go(tmp_path, [case("a")], count=broken)
    assert report(result)["meta"]["cost"]["judge"]["method"] == "chars/4"


def test_a_second_report_at_the_same_time_gets_a_suffix(tmp_path: Path) -> None:
    first = go(tmp_path, [case("a")])
    before = first.json_path.read_bytes()
    second = go(tmp_path, [case("a")])
    assert second.json_path.name.endswith("-2.json") and second.md_path.name.endswith("-2.md")
    assert first.json_path.read_bytes() == before


def test_a_partial_run_is_not_a_base_and_never_exits_1(tmp_path: Path) -> None:
    go(tmp_path, [case("a"), case("b")])
    partial = go(
        tmp_path, [case("a"), case("b")], judge=Judge({("a", "one_question"): [0]}), at=later(1), only=["a"]
    )
    assert partial.exit == 0
    assert report(partial)["meta"]["only"] == ["a"]
    assert er.choose_base(tmp_path) is not None
    assert er.choose_base(tmp_path).meta["only"] is None


def test_the_product_down_on_the_whole_set_exits_2(tmp_path: Path) -> None:
    result = go(tmp_path, [case("a"), case("b")], Product({"a": ["unavailable"], "b": ["unavailable"]}))
    assert result.exit == 2


def test_the_judge_down_on_the_whole_set_exits_2(tmp_path: Path) -> None:
    judge = Judge({("a", "one_question"): [None], ("a", "situation"): [None]})
    judge2 = Judge({**judge.plan, ("b", "one_question"): [None], ("b", "situation"): [None]})
    result = go(tmp_path, [case("a"), case("b")], judge=judge2)
    assert result.exit == 2


# --- I1–I4 ------------------------------------------------------------------------------------------------


def test_I1_exit_1_only_for_a_confirmed_drop(tmp_path: Path) -> None:
    cases = [case("a", ("one_question", "next_action")), case("b")]
    go(tmp_path, cases)
    assert go(tmp_path, cases, judge=Judge({("a", "next_action"): [0, 1]}), at=later(1)).exit == 0
    status_drop = Judge({("b", "one_question"): [None]})
    assert go(tmp_path, cases, judge=status_drop, at=later(2)).exit == 1  # a status drop (b)
    assert go(tmp_path, cases, at=later(3)).exit == 0  # back: the open status closes
    assert go(tmp_path, cases, judge=Judge({("a", "next_action"): [0, 0]}), at=later(4)).exit == 1


def test_I2_every_case_file_has_exactly_one_row(tmp_path: Path) -> None:
    cases = [case("a"), case("b"), draft("d")]
    result = go(tmp_path, cases, Product({"b": ["unavailable"]}), Judge({("a", "one_question"): [None]}))
    assert sorted(r["id"] for r in report(result)["rows"]) == ["a", "b", "d"]


def test_I3_compare_is_symmetric() -> None:
    a = rows_of(("x", "ok", {"k": 1, "m": 0, "n": None}, True), ("y", "ok", {"k": 1}, None))
    b = rows_of(("x", "ok", {"k": 0, "m": 1, "n": 1}, False), ("y", "unavailable", {"k": None}, None))
    ab, ba = er.compare(a, b), er.compare(b, a)
    assert set(ab.worse) == set(ba.better) and set(ab.better) == set(ba.worse)
    assert ab.status_worse == ba.status_better


def test_I4_open_and_known_after_a_run(tmp_path: Path) -> None:
    cases = [case("a", ("one_question", "next_action")), case("b")]
    go(tmp_path, cases)
    run2 = go(
        tmp_path, cases, judge=Judge({("a", "one_question"): [0], ("b", "one_question"): [None]}), at=later(1)
    )
    meta = report(run2)["meta"]
    assert {(o["id"], o["check"]) for o in meta["open"]} == {("a", "one_question"), ("b", "status")}
    assert meta["known"]["a"]["one_question"] == 0
    assert meta["known"]["b"]["one_question"] == 1


# --- Seam 7: --due -----------------------------------------------------------------------------------------


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "cards").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "cards" / "x.yaml").write_text("a: 1\n")
    (root / "tests" / "t.py").write_text("x = 1\n")
    git(root, "init", "-q")
    git(root, "-c", "user.email=t@t", "-c", "user.name=t", "add", ".")
    git(root, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "base")
    return root


def due_with(root: Path, dirty: bool = False) -> tuple[int, list[str]]:
    out = root / "runs"
    head = git(root, "rev-parse", "HEAD").strip()
    write_report(
        out,
        "2026-12-01T080000Z-a",
        {"schema": 1, "only": None, "exit": 0, "commit": head, "dirty": dirty},
        [],
    )
    result: tuple[int, list[str]] = er.due(er.GitRepo(root), out)
    return result


def test_due_after_a_card_change(repo: Path) -> None:
    (repo / "cards" / "x.yaml").write_text("a: 2\n")
    code, lines = due_with(repo)
    assert code == 1 and any("cards/x.yaml" in line for line in lines)


def test_due_not_after_a_test_change(repo: Path) -> None:
    (repo / "tests" / "t.py").write_text("x = 2\n")
    assert due_with(repo)[0] == 0


def test_due_after_a_new_untracked_card(repo: Path) -> None:
    (repo / "cards" / "y.yaml").write_text("b: 1\n")
    code, lines = due_with(repo)
    assert code == 1 and any("cards/y.yaml" in line for line in lines)


def test_due_after_a_dirty_base(repo: Path) -> None:
    code, lines = due_with(repo, dirty=True)
    assert code == 1 and any("dirty" in line for line in lines)


def test_due_without_runs(repo: Path) -> None:
    assert er.due(er.GitRepo(repo), repo / "none")[0] == 2
