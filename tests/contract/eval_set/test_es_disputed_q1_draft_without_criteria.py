"""DISPUTED — question Q1 (slice eval-set; slice tester, from the contract, not the code).

The Seam says a case has `criteria: [<id>…] (з criteria.yaml, ≥ 1)`, and `eval_case_from_topic.py` writes a
draft «з … порожнім criteria і situation»; «draft: true не проганяється і стоїть у звіті рядком зі статусом
draft». Reading taken: the rule «≥ 1» binds a case that runs; a fresh draft with empty `criteria` and
`situation` loads, and a run gives it a `draft` row (otherwise the command's own output stops the whole set).
"""

from pathlib import Path

from es_fakes import CRITERIA, ROUTER_CASES, Clock, Stand, er, go, rows


def test_q1_a_draft_with_empty_criteria_loads_and_is_a_draft_row(tmp_path: Path) -> None:
    folder = tmp_path / "cases"
    folder.mkdir()
    (folder / "fresh.yaml").write_text(
        "id: fresh\nsource: topic t-x turn 3\ndraft: true\nturns:\n  - text: hello\n"
        "criteria: []\nsituation: ''\n",
        encoding="utf-8",
    )
    (folder / "ready.yaml").write_text(
        "id: ready\nsource: s\nturns:\n  - text: hello\ncriteria: [class]\nsituation: says hello\n",
        encoding="utf-8",
    )
    cases = er.load_cases(folder, er.load_criteria(CRITERIA), ROUTER_CASES)
    assert sorted(c.id for c in cases) == ["fresh", "ready"]
    stand = Stand({})
    result = go(cases, stand, tmp_path / "out", Clock())
    assert rows(result)["fresh"]["status"] == "draft"
    assert stand.calls["fresh"] == 0
