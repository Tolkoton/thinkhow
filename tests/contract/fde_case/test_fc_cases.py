"""The router set's `fde-case` section (slice fde-case, Seam S5, Hardest seam 1: the set's shape only — no
offline test shows recognition; slice tester, from the contract, not the code)."""

from typing import Any

from fc_fakes import CARDS, CASE_DOC, FDE_IDS, ROUTING, yaml_cases

POSITIVES = ["fde-1", "fde-2", "fde-3", "fde-4", "fde-5", "fde-6"]
NEGATIVES = ["fde-n1", "fde-n2", "fde-n3"]
SAME_HISTORY = ["fde-1", "fde-2", "fde-4", "fde-6"]


def fde() -> dict[str, dict[str, Any]]:
    return {c["id"]: c for c in yaml_cases() if str(c["id"]).startswith("fde-")}


def card_ids() -> set[str]:
    return {p.stem for p in CARDS.glob("*.yaml")}


def test_the_set_has_128_cases_and_these_nine_fde_ones() -> None:
    cases = yaml_cases()
    assert len(cases) == 128
    assert sorted(fde()) == sorted(FDE_IDS)


def test_fde_positives_expect_the_card_and_negatives_keep_it_from_first() -> None:
    cases, ids = fde(), card_ids()
    for cid in POSITIVES:
        assert cases[cid]["kind"] == "positive" and cases[cid]["expect"] == "fde-case", cid
    for cid in NEGATIVES:
        case = cases[cid]
        assert case["kind"] == "negative", cid
        assert "fde-case" in case["not_first"], cid
        assert case["expect"] in ids and case["expect"] != "fde-case", cid
        assert set(case.get("also_ok", [])) <= ids, cid
    for cid, case in cases.items():
        assert isinstance(case["text"], str) and case["text"].strip(), cid


def _is_case_doc(turn: dict[str, Any]) -> bool:
    doc = turn.get("document")
    return doc is not None and (ROUTING / str(doc)).resolve() == CASE_DOC.resolve()


def test_the_case_document_is_a_file_turn_alone_in_fde_3_and_the_first_history_turn_of_four() -> None:
    assert CASE_DOC.is_file() and CASE_DOC.read_text(encoding="utf-8").strip()
    cases = fde()
    three = cases["fde-3"]
    assert _is_case_doc(three) and three["text"].strip().startswith("📎 "), three
    assert not three.get("history"), "fde-3 is the case document alone"
    first = cases[SAME_HISTORY[0]]["history"]
    assert [t["role"] for t in first] == ["user", "model"]
    assert _is_case_doc(first[0]) and first[0]["text"].strip().startswith("📎 ")
    assert "document" not in first[1] and first[1]["text"].strip()
    for cid in SAME_HISTORY[1:]:
        assert cases[cid]["history"] == first, cid


def test_a_document_path_lies_under_the_routing_fixtures() -> None:
    seen = 0
    for cid, case in fde().items():
        for turn in [case, *case.get("history", [])]:
            if "document" in turn:
                seen += 1
                path = (ROUTING / str(turn["document"])).resolve()
                assert path.is_relative_to(ROUTING.resolve()) and path.is_file(), (cid, turn["document"])
    assert seen >= 5, "fde-3's own turn and the first history turn of fde-1, fde-2, fde-4, fde-6"
