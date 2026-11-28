"""The new card, its notes, titles and detector entry, and the G7 rule of `rules.md` (slice fde-case, Seam S1,
S3, S9, Seam 5; slice tester, from the contract, not the code)."""

import json
from pathlib import Path
from typing import Any

import yaml
from fc_fakes import CARDS, CASES, OLD_CARD, ROOT, RULES, knowledge, old_text, yaml_cases

from thinkhow.facilitation.respond import system_instruction
from thinkhow.knowledge import Card, card_prompt

NEW = CARDS / "fde-case.yaml"
LOCALES = ROOT / "src" / "thinkhow" / "web" / "locales"
LIVE = ROOT / "tests" / "live" / "test_router_live.py"


def card_data() -> dict[str, Any]:
    assert NEW.is_file(), "cards/fde-case.yaml is missing"
    data: dict[str, Any] = yaml.safe_load(NEW.read_text(encoding="utf-8"))
    return data


def test_cards_has_26_files_and_the_new_card_validates_and_renders() -> None:
    assert len(list(CARDS.glob("*.yaml"))) == 26
    card = Card.model_validate(card_data())
    text = card_prompt(card)
    assert isinstance(text, str) and card.title in text


def test_the_new_card_has_its_id_and_method() -> None:
    data = card_data()
    assert data["id"] == "fde-case"
    assert data["method"] == (
        "Backcasting і Pre-mortem (кейс Forward Deployed Engineer: rubric, історія пітчу, міра демо, план)"
    )


def test_the_new_card_has_six_phases_from_the_rubric_to_the_rehearsal() -> None:
    phases = card_data()["facilitator"]["phases"]
    assert len(phases) == 6
    assert phases[0]["id"] == "phase_1_rubric"
    assert phases[-1]["id"] == "phase_6_rehearsal"


def test_the_top_comment_names_the_research_file() -> None:
    lines = NEW.read_text(encoding="utf-8").splitlines() if NEW.is_file() else []
    head = []
    for line in lines:
        if not line.lstrip().startswith("#"):
            break
        head.append(line)
    assert "2026-11-27-fde-case-deep-research.md" in "\n".join(head), head


def _old_and_new_rules() -> tuple[list[str], list[str]]:
    return old_text("src/thinkhow/facilitation/rules.md").splitlines(), RULES.read_text("utf-8").splitlines()


def new_bullet() -> list[str]:
    """The lines inserted into rules.md since 40eb35c: one bullet right after «Спершу своє, потім питання»."""
    old, new = _old_and_new_rules()
    first = next(i for i, line in enumerate(old) if line.startswith("- Спершу своє, потім питання."))
    after = next(i for i in range(first + 1, len(old)) if old[i].startswith("- "))
    assert new[:after] == old[:after], "rules.md changed before the new bullet"
    assert len(new) > len(old), "rules.md has no new lines"
    added = new[after : after + len(new) - len(old)]
    assert new[after + len(added) :] == old[after:], "rules.md changed besides one inserted bullet"
    return added


def test_rules_md_gets_one_new_bullet_right_after_spershu_svoie_and_nothing_else_changes() -> None:
    added = new_bullet()
    assert added[0].startswith("- ") and added[0][2:].strip(), added
    assert all(line.startswith("  ") and line.strip() for line in added[1:]), added


def test_the_new_rule_reaches_the_system_instruction_of_the_new_card_and_of_an_old_one(
    tmp_path: Path,
) -> None:
    bullet = "\n".join(new_bullet())
    k = knowledge(tmp_path / "k")
    for cid in ("fde-case", OLD_CARD):
        assert cid in k.cards, cid
        for routed in (False, True):
            text = system_instruction(k.cards[cid], [], "Українська (uk-UA)", routed)
            assert bullet in text, (cid, routed)


def test_the_new_card_has_one_router_and_one_facilitator_note() -> None:
    path = ROOT / "notes" / "fde-case.yaml"
    assert path.is_file(), "notes/fde-case.yaml is missing"
    items = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert sorted(i["audience"] for i in items) == ["facilitator", "router"]
    for item in items:
        assert item["cards"] == ["fde-case"]
        for key in ("title", "noticed", "do", "basis"):
            assert str(item[key]).strip(), (item.get("id"), key)


def test_every_locale_with_card_titles_has_the_new_title_keeping_fde() -> None:
    files = []
    for path in sorted(LOCALES.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if f"card.{OLD_CARD}" in data:
            files.append(path.name)
            title = data.get("card.fde-case")
            assert isinstance(title, str) and "FDE" in title, (path.name, title)
    assert len(files) >= 75, files


def test_the_detector_knows_fde_case_and_matches_no_text_of_an_fde_positive() -> None:
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location("fc_router_live", LIVE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    assert "fde-case" in {**module.OWN_NAMES, **module.NO_OWN_NAME}
    assert module.names_a_method("Ведемо за карткою fde-case.")
    positives = [c for c in yaml_cases(CASES) if c["id"].startswith("fde-") and c["kind"] == "positive"]
    assert len(positives) == 6
    for case in positives:
        assert not module.names_a_method(case["text"]), case["id"]
