"""The response eval `scripts/fde_case_eval.py` (slice fde-case, Seam S7, Hardest seams 3, 4, 9, invariants I4
and I5; slice tester, from the contract, not the code).

DISPUTED — question Q1: the tests read the parts of S7's interface the contract names but does not spell out
as follows: `run(cases, rubric, knowledge, llm, judge)` takes the case dicts `router_eval.load_cases`
gives and a `RubricFile` instance; a `Scored` row's fields carry the JSON row's names (`id`, `status`,
`scores`, `found`), `scores` maps every criterion id to `0 | 1 | None` and `situation` stands in `scores`
or beside it; the judge's
`JudgeAnswer` is `{"criteria": [{"id", "score", "reason"}], "situation"}` (`fc_fakes.judge_answer`, the one
place to change); the CLI builds both models with `make_llm` (product `search=True`, judge without).
"""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from fc_fakes import (
    CARDS,
    CASES,
    FDE_IDS,
    RULES,
    Judge,
    Recorder,
    StandLlm,
    always_valid,
    blob,
    choose_raw,
    json_rows,
    json_strings,
    judge_answer,
    knowledge,
    marking_stream,
    patch_make_llm,
    row,
    rubric_dict,
    scores_of,
    script,
    valid_scores,
    write_cases,
)

from thinkhow.facilitation.types import document_turn
from thinkhow.platform import llm as pl
from thinkhow.platform.llm import LlmUnavailable

DOC_TEXT = "Кейс: демо, план і бюджет для двох стейкхолдерів.\nСтрок — два дні.\n"
# `doc_third`'s own document: a case of its own, so its own turn differs from `doc_alone`'s and the fakes
# (which name a case by its own turn) can tell the two apart (objection round 1).
DOC_TEXT_B = "Кейс: міграція звітів клієнта в хмару.\nОдин стейкхолдер, строк — тиждень.\n"
RUBRIC = {
    "rubric": [
        {"id": "C1", "text": "Не більше одного питання, і воно про людину.", "applies": "all"},
        {"id": "C2", "text": "Rubric виведено з кейсу і вакансії.", "applies": "fde"},
    ],
    "cases": {},
}


def rubric_for(cases: list[dict[str, Any]]) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(json.dumps(RUBRIC))
    for case in cases:
        fde = case.get("expect") == "fde-case"
        data["cases"][case["id"]] = {
            "expect_class": "fde-case" if fde else "other",
            "situation": "Веде як кейс.",
        }
    return data


def loaded(tmp: Path, cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    script("fde_case_eval")
    folder = tmp / "set"
    (folder / "docs").mkdir(parents=True, exist_ok=True)
    (folder / "docs" / "case.txt").write_text(DOC_TEXT, encoding="utf-8")
    (folder / "docs" / "case-b.txt").write_text(DOC_TEXT_B, encoding="utf-8")
    result: list[dict[str, Any]] = script("router_eval").load_cases(write_cases(folder, cases))
    return result


def stand(
    tmp: Path, cases: list[dict[str, Any]], rubric: dict[str, Any], llm: Any, judge: Any
) -> list[dict[str, Any]]:
    module = script("fde_case_eval")
    model = module.RubricFile.model_validate(rubric)
    rows = module.run(cases, model, knowledge(tmp / "k"), llm, judge)
    return [row(r) for r in rows]


def by_id(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids)), f"a case has more than one row: {ids}"
    return {r["id"]: r for r in rows}


def doc_alone() -> dict[str, Any]:
    return {
        "id": "fde-a",
        "kind": "positive",
        "expect": "fde-case",
        "text": "📎 Кейс.pdf",
        "document": "docs/case.txt",
    }


def doc_third() -> dict[str, Any]:
    return {
        "id": "fde-b",
        "kind": "positive",
        "expect": "fde-case",
        "history": [
            {"role": "user", "text": "Маю тестове завдання на співбесіду, зараз скину."},
            {"role": "model", "text": "ІСТОРИЧНА ВІДПОВІДЬ ТЕМИ: надсилайте."},
        ],
        "text": "📎 Кейс.pdf",
        "document": "docs/case-b.txt",
    }


def doc_first_then_text() -> dict[str, Any]:
    return {
        "id": "fde-c",
        "kind": "positive",
        "expect": "fde-case",
        "history": [
            {"role": "user", "text": "📎 Кейс.pdf", "document": "docs/case.txt"},
            {"role": "model", "text": "ІСТОРИЧНА ВІДПОВІДЬ ТЕМИ: бачу кейс."},
        ],
        "text": "У мене лише чотири години на все.",
    }


def plain_other() -> dict[str, Any]:
    text = "Завтра кейс-інтерв'ю в консалтинговій компанії: ринок кави, сорок хвилин, без коду."
    return {
        "id": "oth-d",
        "kind": "negative",
        "expect": "issue-tree",
        "not_first": ["fde-case"],
        "text": text,
    }


def framed_call(llm: StandLlm, turn_no: int) -> str:
    calls = llm.calls_for(turn_no)
    assert calls, f"no model call for turn #{turn_no}: {[c.turn_no for c in llm.calls]}"
    return calls[-1].contents[-1].text


# --- I4 -------------------------------------------------------------------------------------------


def test_I4_every_document_part_reaches_the_model_framed_as_the_product_frames_it(tmp_path: Path) -> None:
    # the router set (S6): every part with `document` of every case of the real set
    router_eval = script("router_eval")
    parts = 0
    for case in router_eval.load_cases(CASES):
        ctx = router_eval.context_of(case)
        for i, turn in enumerate(case.get("history", [])):
            if "document" in turn:
                parts += 1
                name = turn["text"].strip()[len("📎 ") :]
                assert ctx.history[i].text == document_turn(name, Path(turn["document"]).read_text("utf-8"))
        if "document" in case:
            parts += 1
            name = case["text"].strip()[len("📎 ") :]
            assert ctx.text == document_turn(name, Path(case["document"]).read_text("utf-8")), case["id"]
    assert parts >= 5, "the set's document parts (fde-1, fde-2, fde-3, fde-4, fde-6)"
    # the stand (S7): the document as turn 1, as turn 3 after a plain turn, and as history before a plain turn
    runs = ((doc_alone(), 1, DOC_TEXT), (doc_third(), 3, DOC_TEXT_B), (doc_first_then_text(), 1, DOC_TEXT))
    for case, turn_no, doc in runs:
        frame = document_turn("Кейс.pdf", doc)
        cases = loaded(tmp_path / case["id"], [case])
        llm = StandLlm(stream=marking_stream(cases))
        judge = Judge(always_valid(rubric_for(cases)))
        stand(tmp_path / case["id"], cases, rubric_for(cases), llm, judge)
        text = framed_call(llm, turn_no)
        assert text.endswith(f"[Репліка людини #{turn_no}]\n{frame}"), (case["id"], text[-400:])


# --- I5 -------------------------------------------------------------------------------------------


def test_I5_one_row_per_situation_and_scores_by_status_in_every_run(tmp_path: Path) -> None:
    cases = [c for c in script("router_eval").load_cases(CASES) if str(c["id"]).startswith("fde-")]
    assert sorted(c["id"] for c in cases) == sorted(FDE_IDS)
    rubric = rubric_dict()
    first = rubric["rubric"][0]["id"]

    def policy(cid: str, n: int) -> dict[str, Any] | Exception:
        if cid == "fde-n2":  # invalid on every call: a score outside 0/1
            return judge_answer({first: 2}, 1)
        if cid == "fde-n3":
            return LlmUnavailable("the judge's model is down")
        return always_valid(rubric)(cid, n)

    llm = StandLlm(stream=marking_stream(cases, fail=["fde-n1"]))
    rows = by_id(stand(tmp_path, cases, rubric, llm, Judge(policy)))
    assert sorted(rows) == sorted(FDE_IDS)
    statuses = {cid: r["status"] for cid, r in rows.items()}
    assert statuses == {cid: "ok" for cid in FDE_IDS} | {
        "fde-n1": "unavailable",
        "fde-n2": "judge_invalid",
        "fde-n3": "judge_unavailable",
    }
    for cid, r in rows.items():
        scores = scores_of(r)
        if r["status"] == "ok":
            expected = valid_scores(rubric, cid) | {"situation": 1}
            assert scores == expected, cid
        else:
            ids = [c["id"] for c in rubric["rubric"]]
            assert all(scores.get(i) is None for i in [*ids, "situation"]), (cid, scores)


# --- the stand ------------------------------------------------------------------------------------


def test_the_model_items_of_history_are_not_replayed_the_product_writes_its_own(tmp_path: Path) -> None:
    cases = loaded(tmp_path, [doc_first_then_text()])
    llm = StandLlm(stream=marking_stream(cases))
    rows = stand(tmp_path, cases, rubric_for(cases), llm, Judge(always_valid(rubric_for(cases))))
    assert [r["status"] for r in rows] == ["ok"]
    seen = "\n".join(c.everything for c in llm.calls_for(3))
    assert "ІСТОРИЧНА ВІДПОВІДЬ ТЕМИ" not in seen
    assert "Скільки годин у вас є?" in seen  # the fake product's own reply to turn 1, now turn 2 of the topic
    assert "[[fde-c]]" in rows[0]["reply"]


def test_each_case_gets_a_fresh_topic(tmp_path: Path) -> None:
    cases = loaded(tmp_path, [doc_third(), plain_other()])
    llm = StandLlm(stream=marking_stream(cases))
    stand(tmp_path, cases, rubric_for(cases), llm, Judge(always_valid(rubric_for(cases))))
    other = [c for c in llm.calls if "кейс-інтерв'ю" in c.text]
    assert other, "the second case never reached the product"
    for call in other:
        assert call.turn_no == 1, "the second case's turn is not the first turn of its own topic"
        assert "Маю тестове завдання" not in call.everything


# --- Hardest seam 4: the judge's answer -----------------------------------------------------------


def test_an_invalid_judge_answer_is_retried_once_then_recorded_judge_invalid(tmp_path: Path) -> None:
    fde, other = doc_alone(), plain_other()
    second = doc_third()
    cases = loaded(tmp_path, [fde, other, second])
    rubric = rubric_for(cases)
    bad = {
        "fde-a": judge_answer({"C1": 1, "C2": None}, 1),  # null on a criterion that applies
        "oth-d": judge_answer({"C1": 1, "C2": 0}, 1),  # a score on a criterion that does not apply
        "fde-b": judge_answer({"C1": 2, "C2": 1}, 1),  # a score outside 0/1
    }
    judge = Judge(lambda cid, n: bad[cid])
    rows = by_id(stand(tmp_path, cases, rubric, StandLlm(stream=marking_stream(cases)), judge))
    for cid in bad:
        assert rows[cid]["status"] == "judge_invalid", cid
        assert all(v is None for v in scores_of(rows[cid]).values()), cid
        assert judge.counts[cid] == 2, (cid, judge.counts)


def test_a_judge_invalid_once_then_valid_gives_an_ok_row(tmp_path: Path) -> None:
    cases = loaded(tmp_path, [doc_alone()])
    rubric = rubric_for(cases)

    def policy(cid: str, n: int) -> dict[str, Any] | Exception:
        if n == 1:
            return judge_answer({"C1": None, "C2": 1}, 1)
        return judge_answer({"C1": 1, "C2": 0}, 0)

    (only,) = stand(tmp_path, cases, rubric, StandLlm(stream=marking_stream(cases)), Judge(policy))
    assert only["status"] == "ok"
    assert scores_of(only) == {"C1": 1, "C2": 0, "situation": 0}


def test_a_judge_outage_on_one_case_leaves_judge_unavailable_and_the_others_ok(tmp_path: Path) -> None:
    cases = loaded(tmp_path, [doc_alone(), plain_other(), doc_third()])
    rubric = rubric_for(cases)
    valid = always_valid(rubric)

    def policy(cid: str, n: int) -> dict[str, Any] | Exception:
        return LlmUnavailable("down") if cid == "oth-d" else valid(cid, n)

    rows = by_id(stand(tmp_path, cases, rubric, StandLlm(stream=marking_stream(cases)), Judge(policy)))
    assert {cid: r["status"] for cid, r in rows.items()} == {
        "fde-a": "ok",
        "oth-d": "judge_unavailable",
        "fde-b": "ok",
    }
    assert "[[oth-d]]" in rows["oth-d"]["reply"], "the row keeps its reply"
    assert all(v is None for v in scores_of(rows["oth-d"]).values())
    assert scores_of(rows["fde-a"]) == {"C1": 1, "C2": 1, "situation": 1}
    assert scores_of(rows["fde-b"]) == {"C1": 1, "C2": 1, "situation": 1}


def test_a_facilitate_that_always_fails_gives_unavailable_and_the_next_case_is_ok(tmp_path: Path) -> None:
    cases = loaded(tmp_path, [plain_other(), doc_alone()])
    rubric = rubric_for(cases)
    judge = Judge(always_valid(rubric))
    rows = by_id(
        stand(tmp_path, cases, rubric, StandLlm(stream=marking_stream(cases, fail=["oth-d"])), judge)
    )
    assert rows["oth-d"]["status"] == "unavailable"
    assert all(v is None for v in scores_of(rows["oth-d"]).values())
    assert "oth-d" not in judge.counts, "an unanswered case is not judged"
    assert rows["fde-a"]["status"] == "ok"
    assert scores_of(rows["fde-a"]) == {"C1": 1, "C2": 1, "situation": 1}


# --- Hardest seam 9: search -----------------------------------------------------------------------

FOUND = pl.Found(
    queries=("codecentric Forward Deployed Engineer вакансія",),
    sources=(pl.Source(title="codecentric — вакансія", url="https://example.com/fde-job"),),
    suggestions_html=None,
)


def test_found_is_read_from_the_research_entry_of_the_judged_turn(tmp_path: Path) -> None:
    searched, silent, earlier = doc_alone(), plain_other(), doc_first_then_text()
    cases = loaded(tmp_path, [searched, silent, earlier])
    own = marking_stream(cases, found={"fde-a": FOUND})

    def stream(no: int, text: str) -> tuple[str, pl.Found | None]:
        reply, found = own(no, text)
        if no == 1 and "[[" not in reply:  # fde-c's history turn: a search on a reply that is not judged
            return reply, FOUND
        return reply, found

    rubric = rubric_for(cases)
    rows = by_id(stand(tmp_path, cases, rubric, StandLlm(stream=stream), Judge(always_valid(rubric))))
    assert rows["fde-a"]["found"], "the judged reply's search is not in its row"
    text = json.dumps(rows["fde-a"]["found"], ensure_ascii=False, default=str)
    assert "codecentric Forward Deployed Engineer вакансія" in text and "https://example.com/fde-job" in text
    assert not rows["oth-d"]["found"]
    assert not rows["fde-c"]["found"], "a search on an earlier reply is not the judged turn's"


# --- the CLI --------------------------------------------------------------------------------------


def cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, label: str = "тест") -> tuple[Recorder, Path]:
    module = script("fde_case_eval")
    cases = [c for c in script("router_eval").load_cases(CASES) if str(c["id"]).startswith("fde-")]
    assert cases, "the fde-* cases are not in the set yet"
    rubric = rubric_dict()
    judge = Judge(always_valid(rubric))
    product = StandLlm(router=lambda no, text: choose_raw(), stream=marking_stream(cases), judge=judge)
    recorder = Recorder(product=product, judge=judge)
    patch_make_llm(monkeypatch, module, recorder)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["fde_case_eval.py", "--out", str(out), "--label", label])
    try:
        module.main()
    except SystemExit as exc:
        assert not exc.code, f"fde_case_eval exited: {exc.code}"
    return recorder, out


def test_the_cli_builds_the_product_with_search_and_the_judge_without(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    recorder, _ = cli(tmp_path, monkeypatch)
    product = [b for b in recorder.built if b.search]
    judges = [b for b in recorder.built if not b.search]
    assert product and judges, recorder.built
    for built in recorder.built:
        assert (built.model, built.location) == ("gemini-4-argon", "eu"), built


def test_the_cli_writes_md_and_json_named_by_time_and_label_with_a_row_per_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, out = cli(tmp_path, monkeypatch, label="перший")
    names = sorted(p.name for p in out.iterdir())
    md = [n for n in names if n.endswith("-перший.md")]
    js = [n for n in names if n.endswith("-перший.json")]
    assert len(md) == 1 and len(js) == 1, names
    assert md[0][: -len(".md")] == js[0][: -len(".json")]
    rows = json_rows(json.loads((out / js[0]).read_text(encoding="utf-8")))
    assert sorted(r["id"] for r in rows) == sorted(FDE_IDS)
    for r in rows:
        for key in ("id", "expect_class", "reply", "scores", "reasons", "model", "found", "status"):
            assert key in r, (r["id"], key)
        assert r["status"] == "ok", r["id"]


def test_the_cli_record_carries_the_cards_hash_and_the_rules_blob(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, out = cli(tmp_path, monkeypatch)
    (js,) = [p for p in out.iterdir() if p.suffix == ".json"]
    found = json_strings(json.loads(js.read_text(encoding="utf-8")))
    rules = blob(RULES)
    cards = script("router_eval").cards_hash(CARDS)
    assert rules in found, "the git hash-object of rules.md is not in the record"
    assert any(s in (cards, cards[:12]) for s in found), "the cards/ hash is not in the record"
    assert subprocess.run(["git", "--version"], capture_output=True, check=False).returncode == 0
