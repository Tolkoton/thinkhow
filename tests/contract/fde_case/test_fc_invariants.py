"""The invariants I1, I2, I3 and I6 of slice fde-case (slice tester; from the contract, not the code).

I4 and I5 run through the eval stand, whose interface the tests read as question Q1 says: they live in
`test_fc_disputed_q1_eval_stand.py`.
"""

import difflib
import re
from pathlib import Path
from typing import Any

import yaml
from fc_fakes import BASE, CARDS, CASES, ROOT, old_router_eval, old_text, script, strings, yaml_cases

RESEARCH = ROOT / "docs" / "research" / "2026-11-27-fde-case-deep-research.md"
RESEARCH_SOURCE = Path("/home/lao/thinkhow-desk-files/research/2026-11-27-fde-case-deep-research.md")


def test_I1_old_cases_and_their_reading_do_not_change(tmp_path: Path) -> None:
    old_cases = yaml.safe_load(old_text("tests/fixtures/routing/cases.yaml"))["cases"]
    assert len(old_cases) == 119
    old = old_router_eval(tmp_path)
    new = script("router_eval")
    in_file = {c["id"]: c for c in yaml_cases()}
    loaded = {c["id"]: c for c in new.load_cases(CASES)}
    for case in old_cases:
        cid = case["id"]
        assert in_file.get(cid) == case, f"{cid}: the case changed in cases.yaml"
        assert loaded.get(cid) == case, f"{cid}: load_cases does not give the YAML dict unchanged"
        new_ctx, old_ctx = new.context_of(loaded[cid]), old.context_of(case)
        assert new_ctx == old_ctx, f"{cid}: read differently than at {BASE}"
        assert new_ctx.routing == old_ctx.routing, f"{cid}: its routing state differs from {BASE}"


def test_I2_the_research_copy_is_the_source_file_byte_for_byte() -> None:
    assert RESEARCH.is_file(), "docs/research/2026-11-27-fde-case-deep-research.md is missing"
    assert RESEARCH_SOURCE.is_file(), f"the source {RESEARCH_SOURCE} is missing on this machine"
    assert RESEARCH.read_bytes() == RESEARCH_SOURCE.read_bytes()


MONTHS = (
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?"
    r"|січ\w*|лют\w*|берез\w*|квіт\w*|трав\w*|черв\w*|лип\w*|серп\w*|верес\w*|жовт\w*|листопад\w*|груд\w*"
)
CURRENCY = r"(?:[$€£₴]|USD|EUR|UAH|GBP|грн|гривн\w*|гривен\w*|євро|долар\w*|dollars?|euros?)"
REFUSED = [
    re.compile(r"[$€£₴]\s?\d"),
    re.compile(r"\d[\d  .,]*\s?" + CURRENCY + r"(?![A-Za-zА-Яа-яІіЇїЄєҐґ])"),
    re.compile(r"\b\d{1,2}\.\d{1,2}\.\d{2,4}\b"),
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(r"\b(?:" + MONTHS + r")\s+\d{1,2}\b", re.IGNORECASE),
    re.compile(r"\b\d{1,2}\s+(?:" + MONTHS + r")", re.IGNORECASE),
]


def amount_or_date(text: str) -> list[str]:
    return [m.group(0) for p in REFUSED for m in p.finditer(text)]


def test_I3_no_currency_amount_and_no_calendar_date_in_any_text_of_the_new_card() -> None:
    # the detector on the contract's own edges, by hand: a publication's year passes, the rest is refused
    for allowed in [
        "Кляйн, 2007",
        "1–2 дні роботи",
        "10–15 прикладів",
        "30 хвилин на двох слухачів",
        "у 2007 році",
    ]:
        assert amount_or_date(allowed) == [], allowed
    for refused in ["≈ $0.05", "€1 300 за людино-день", "$2/$10", "Dec 1, 2026", "18.03.2026", "1 300 євро",
                    "2026-12-01", "1 грудня"]:  # fmt: skip
        assert amount_or_date(refused), refused
    path = CARDS / "fde-case.yaml"
    assert path.is_file(), "cards/fde-case.yaml is missing"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    texts = strings(data)
    assert texts, "the card has no text"
    found = {t[:60]: amount_or_date(t) for t in texts if amount_or_date(t)}
    assert found == {}, found


def _old_cards() -> dict[str, str]:
    names = [n for n in old_text("cards/").splitlines() if n.endswith(".yaml")]
    assert len(names) == 25, names
    return {n: old_text(f"cards/{n}") for n in names}


def _only_one_insert(old: str, new: str) -> list[str]:
    a, b = old.splitlines(keepends=True), new.splitlines(keepends=True)
    ops = [op for op in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op[0] != "equal"]
    assert len(ops) == 1 and ops[0][0] == "insert", f"not one inserted block of lines: {ops}"
    _, _, _, j1, j2 = ops[0]
    return b[j1:j2]


def test_I6_of_the_old_cards_only_issue_tree_and_goal_to_plan_change_each_by_one_when_no_item() -> None:
    changed = {"issue-tree.yaml", "goal-to-plan.yaml"}
    for name, old in _old_cards().items():
        new = (CARDS / name).read_text(encoding="utf-8")
        if name not in changed:
            assert new == old, f"cards/{name} changed"
            continue
        added = _only_one_insert(old, new)
        before: dict[str, Any] = yaml.safe_load(old)
        after: dict[str, Any] = yaml.safe_load(new)
        old_no, new_no = before["router"]["when_no"], after["router"]["when_no"]
        assert len(new_no) == len(old_no) + 1, f"cards/{name}: not exactly one new when_no item"
        extra = [item for item in new_no if item not in old_no]
        assert len(extra) == 1 and [i for i in new_no if i != extra[0]] == old_no, name
        assert "".join(added).strip(), name
        after["router"]["when_no"] = old_no
        assert after == before, f"cards/{name}: something besides one when_no item changed"
