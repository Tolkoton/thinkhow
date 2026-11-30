"""Contract tests of product-cards: the 7 new cards in the real `cards/` (Goal 1, Seam «Content», Hardest
seams 3 and 6, the router seeing every card). Slice tester; written from the contract, not the code.

Superseded by slice fde-case (task 315): «`cards/` — 26 files» (its Goal M1) — the 25 of this slice and
`fde-case`; «`cards/issue-tree.yaml`, `cards/goal-to-plan.yaml` — one new `when_no` item each … Nothing else
in these files changes.» (its Seam S2).
"""

import difflib
from pathlib import Path
from typing import Any

import yaml
from pc_helpers import (
    ALL_IDS,
    CARDS,
    NEW_IDS,
    OLD_IDS,
    card_file,
    leading_comment,
    load,
    normalise,
    old_text,
    strings,
)

from thinkhow.facilitation.route import router_instruction
from thinkhow.knowledge import Card, card_prompt, current, seed
from thinkhow.platform.storage import LocalStorage

# Slice fde-case, Goal M1: the 26th card; Seam S2: the two old cards that gain one `when_no` item each.
FDE = "fde-case"
ALL_26 = ALL_IDS + [FDE]
ONE_WHEN_NO_MORE = ("issue-tree", "goal-to-plan")

# Seam 6: one row per new card, written by hand from the slice «Seam (contract)».
TABLE = {
    "customer-interviews": ("The Mom Test (Fitzpatrick)", "§3.1", "практик"),
    "demand-test": ("Pretotyping і гіпотеза XYZ (Savoia)", "§3.2", "рандомізован"),
    "positioning": ("Positioning (Dunford)", "§3.3", "практик"),
    "offer-design": ("Value Equation (Hormozi)", "§3.4", "без досліджень"),
    "value-pricing": ("Economic Value to the Customer (EVC)", "§3.5", "практик"),
    "traction-channels": ("Bullseye (Traction)", "§3.6", "практик"),
    "unit-economics": ("Unit economics (LTV і CAC)", "§3.7", "арифметик"),
}

# Seam 3: the phrase that names each neighbour, and the pairs (both sides of each).
PHRASE = {
    "jobs-to-be-done": "наймають",
    "opportunity-tree": "дерево можливостей",
    "customer-interviews": "розмови з клієнтами",
    "demand-test": "перевірка попиту",
    "offer-design": "офер",
    "value-pricing": "ціна від цінності",
    "positioning": "позиціонування",
    "traction-channels": "канали",
}
PAIRS = [
    ("customer-interviews", "jobs-to-be-done"),
    ("demand-test", "opportunity-tree"),
    ("offer-design", "value-pricing"),
    ("offer-design", "positioning"),
    ("value-pricing", "positioning"),
    ("traction-channels", "demand-test"),
]


def test_cards_holds_exactly_26_files_the_18_ids_of_task_302_the_7_new_and_fde_case() -> None:
    assert len(ALL_26) == 26
    assert sorted(p.name for p in CARDS.iterdir() if p.is_file()) == sorted(f"{c}.yaml" for c in ALL_26)


def test_every_new_card_is_valid_its_id_is_its_file_name_and_card_prompt_renders_it() -> None:
    for cid in NEW_IDS:
        card = Card.model_validate(load(cid))
        assert card.id == cid
        assert card_prompt(card).strip(), cid


def test_seam6_method_of_each_new_card_is_the_seam_line_word_for_word() -> None:
    for cid, (method, _, _) in TABLE.items():
        assert load(cid)["method"] == method, cid


def test_seam6_the_top_comment_of_each_new_card_names_its_section_of_research_04() -> None:
    for cid, (_, section, _) in TABLE.items():
        comment = leading_comment(cid)
        assert comment, f"{cid}: no comment at the top"
        assert section in comment, (cid, section, comment)


def test_seam6_purpose_names_the_strength_of_the_evidence() -> None:
    for cid, (_, _, mark) in TABLE.items():
        purpose = load(cid)["facilitator"]["purpose"]
        assert mark in purpose.lower(), (cid, mark, purpose)


def test_seam6_interviews_pricing_and_demand_test_say_hypothetical_buy_or_pay_is_inflated() -> None:
    for cid in ("customer-interviews", "value-pricing", "demand-test"):
        text = " ".join(strings(load(cid)["facilitator"])).lower()
        assert "гіпотетичн" in text or "купив би" in text or "заплатив би" in text, cid


def test_seam6_offer_design_has_the_guards_of_research_04_s3_4() -> None:
    data = load("offer-design")
    end = " ".join(strings(data["facilitator"]["phases"][-1]) + [data["facilitator"]["ending"]]).lower()
    assert "гіпотез" in end, "offer-design: «гіпотез» not in the last phase or ending"
    assert "перевір" in end, "offer-design: «перевір» not in the last phase or ending"
    text = " ".join(strings(data)).lower()
    assert "дефіцит" in text
    assert "гаранті" in text


def _names_neighbour(when_no: list[str], phrase: str) -> bool:
    norm = normalise()
    return any(norm(phrase) in norm(item) for item in when_no)


def test_seam3_when_no_of_both_sides_of_each_pair_names_the_neighbour() -> None:
    # the rule itself: a when_no without the neighbour's phrase fails it, one with it passes
    assert not _names_neighbour(["Людина вже знає клієнтів і хоче інше."], PHRASE["value-pricing"])
    assert _names_neighbour(["Треба порахувати «Ціна від цінності» для клієнта."], PHRASE["value-pricing"])
    for a, b in PAIRS:
        for side, neighbour in ((a, b), (b, a)):
            when_no = load(side)["router"]["when_no"]
            assert _names_neighbour(when_no, PHRASE[neighbour]), (side, neighbour, PHRASE[neighbour])


def _without_when_no(data: dict[str, Any]) -> dict[str, Any]:
    router = {k: v for k, v in data["router"].items() if k != "when_no"}
    return {**data, "router": router}


def test_other_old_cards_are_byte_for_byte_the_files_of_6091f88() -> None:
    for cid in OLD_IDS:
        if cid in ("jobs-to-be-done", "opportunity-tree") or cid in ONE_WHEN_NO_MORE:
            continue
        assert card_file(cid).read_text(encoding="utf-8") == old_text(f"cards/{cid}.yaml"), cid
    # fde-case S2: issue-tree and goal-to-plan — the 6091f88 file with one `when_no` item added, nothing else.
    for cid in ONE_WHEN_NO_MORE:
        old_raw = old_text(f"cards/{cid}.yaml")
        new_raw = card_file(cid).read_text(encoding="utf-8")
        matcher = difflib.SequenceMatcher(a=old_raw.splitlines(), b=new_raw.splitlines(), autojunk=False)
        ops = matcher.get_opcodes()
        assert {op for op, *_ in ops} <= {"equal", "insert"}, (cid, [o for o in ops if o[0] != "equal"])
        old, new = yaml.safe_load(old_raw), yaml.safe_load(new_raw)
        old_no, new_no = old["router"]["when_no"], new["router"]["when_no"]
        assert len(new_no) == len(old_no) + 1, (cid, new_no)
        assert [item for item in new_no if item in old_no] == old_no, cid
        assert _without_when_no(new) == _without_when_no(old), cid


def test_the_router_sees_all_26_cards_seeded_from_cards_dir(tmp_path: Path) -> None:
    store = LocalStorage(tmp_path)
    seed(store, CARDS)
    knowledge = current(store)
    assert sorted(knowledge.cards) == sorted(ALL_26)
    text = router_instruction(knowledge, "uk")
    for cid in ALL_26:
        assert f"### {cid} — " in text, cid
