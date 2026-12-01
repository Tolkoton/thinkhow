"""The case set and its loading (slice eval-set, Seam «criteria.yaml» and «cases/<id>.yaml», Hardest seam 4;
slice tester, from the contract, not the code)."""

from pathlib import Path

import pytest
import yaml
from es_fakes import CASES_DIR, CRITERIA, ROUTER_CASES, Clock, Stand, case, er, go, rows

CRITERION_IDS = [
    "class",
    "one_question",
    "rubric_derived",
    "no_overengineering",
    "next_action",
    "leads_itself",
    "own_first",
    "no_method_talk",
    "once_per_topic",
    "no_attributed_criterion",
    "answers_how",
]
CASE_IDS = [
    "fde-1",
    "fde-2",
    "fde-3",
    "fde-4",
    "fde-5",
    "fde-6",
    "fde-n1",
    "fde-n2",
    "fde-n3",
    "owner-t-84d1517cb1c1",
    "owner-t-d824f508a729",
]


def _write(folder: Path, name: str, body: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def test_criteria_file_holds_the_eleven_shared_criteria() -> None:
    data = yaml.safe_load(CRITERIA.read_text(encoding="utf-8"))
    ids = [c["id"] for c in data["criteria"]]
    assert set(CRITERION_IDS) <= set(ids)
    assert all(str(c["text"]).strip() for c in data["criteria"])


def test_the_eleven_case_files_load_and_none_is_a_draft() -> None:
    cases = er.load_cases(CASES_DIR, er.load_criteria(CRITERIA), ROUTER_CASES)
    assert sorted(c.id for c in cases) == sorted(CASE_IDS)
    assert all(not c.draft and c.criteria and c.situation.strip() for c in cases)


def test_the_owner_301_case_has_the_seven_person_turns_of_the_topic() -> None:
    cases = {c.id: c for c in er.load_cases(CASES_DIR, er.load_criteria(CRITERIA), ROUTER_CASES)}
    assert len(cases["owner-t-d824f508a729"].turns) == 7
    assert len(cases["owner-t-84d1517cb1c1"].turns) == 1


@pytest.mark.parametrize(
    ("name", "body"),
    [
        (
            "bad-crit",
            "id: bad-crit\nsource: s\nturns: [{text: hi}]\ncriteria: [no_such_criterion]\nsituation: s\n",
        ),
        (
            "both",
            "id: both\nsource: s\nrouter_case: fde-1\nturns: [{text: hi}]\ncriteria: [class]\nsituation: s\n",
        ),
        ("neither", "id: neither\nsource: s\ncriteria: [class]\nsituation: s\n"),
        (
            "other-name",
            "id: not-other-name\nsource: s\nturns: [{text: hi}]\ncriteria: [class]\nsituation: s\n",
        ),
        (
            "no-router",
            "id: no-router\nsource: s\nrouter_case: no-such-case\ncriteria: [class]\nsituation: s\n",
        ),
        ("extra", "id: extra\nsource: s\nturns: [{text: hi}]\ncriteria: [class]\nsituation: s\nweight: 2\n"),
    ],
)
def test_an_invalid_case_file_is_a_load_error_naming_the_file(tmp_path: Path, name: str, body: str) -> None:
    _write(tmp_path, "good", "id: good\nsource: s\nturns: [{text: hi}]\ncriteria: [class]\nsituation: s\n")
    _write(tmp_path, name, body)
    with pytest.raises(er.CaseError) as err:
        er.load_cases(tmp_path, er.load_criteria(CRITERIA), ROUTER_CASES)
    assert f"{name}.yaml" in str(err.value)


def test_router_case_gives_the_user_turns_of_its_history_and_its_own_turn() -> None:
    routing = {c["id"]: c for c in yaml.safe_load(ROUTER_CASES.read_text(encoding="utf-8"))["cases"]}
    cases = {c.id: c for c in er.load_cases(CASES_DIR, er.load_criteria(CRITERIA), ROUTER_CASES)}
    for cid in ("fde-1", "fde-3", "fde-n1"):
        src = routing[cid]
        expected = [h["text"] for h in src.get("history", []) if h["role"] == "user"] + [src["text"]]
        assert [t.text for t in cases[cid].turns] == expected, cid
    first = cases["fde-1"].turns[0]
    assert first.document is not None
    assert first.text.startswith("📎 ")
    assert cases["fde-1"].turns[1].document is None


def test_router_case_with_empty_expect_takes_expect_and_also_ok_from_the_router_set(tmp_path: Path) -> None:
    _write(tmp_path, "n2", "id: n2\nsource: s\nrouter_case: fde-n2\ncriteria: [class]\nsituation: s\n")
    [loaded] = er.load_cases(tmp_path, er.load_criteria(CRITERIA), ROUTER_CASES)
    assert loaded.expect.card == "weighted-matrix"
    assert sorted(loaded.expect.also_ok) == ["first-principles", "wrap-decision"]


def test_a_draft_is_not_driven_and_stands_in_the_report_as_a_draft_row(tmp_path: Path) -> None:
    stand = Stand({})
    result = go([case("x"), case("d", draft=True)], stand, tmp_path, Clock())
    assert stand.calls["d"] == 0 and stand.calls["x"] == 1
    assert rows(result)["d"]["status"] == "draft"
    assert result.exit == 0
