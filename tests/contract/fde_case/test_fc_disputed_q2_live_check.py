"""The live check `scripts/live_fde_case.py` on fakes (slice fde-case, Seam S8, Hardest seams 3, 6, 9; slice
tester, from the contract, not the code).

DISPUTED — question Q2: the contract gives S8 no signature. The tests read it so: `main()` takes no
arguments of its own (run with only the script's name in `sys.argv`), its exit is `sys.exit(<code>)` or its
return value; its record folder is a module-level `OUT` (as `router_eval` and `card_conversations` name
theirs), which the tests point at a temporary folder; both models come from `make_llm` (product
`search=True`, judge without); the S8 fixture's document text is the text of
`tests/fixtures/routing/fde/codecentric-case.txt` (both are the topic's documents.json entry verbatim).
"""

import sys
from pathlib import Path
from typing import Any

import pytest
from fc_fakes import (
    CASE_DOC,
    DOC_NAME,
    PassingJudge,
    Recorder,
    StandLlm,
    choose_raw,
    exit_code,
    patch_make_llm,
    plain_reply,
    router_raw,
    script,
)

from thinkhow.facilitation.types import document_turn


def live(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, product: StandLlm) -> tuple[int, Recorder]:
    module = script("live_fde_case")
    assert hasattr(module, "OUT"), "live_fde_case.py has no module-level OUT (question Q2)"
    monkeypatch.setattr(module, "OUT", tmp_path / "out")
    recorder = Recorder(product=product, judge=PassingJudge())
    patch_make_llm(monkeypatch, module, recorder)
    monkeypatch.setattr(sys, "argv", ["live_fde_case.py"])
    return exit_code(module.main), recorder


def says_fde(no: int, text: str) -> tuple[str, Any]:
    return "Це кейс FDE: rubric, міра демо. Скільки годин у вас є?", None


def test_an_ask_at_turn_1_with_a_reply_that_says_fde_is_a_miss(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ask = router_raw("ask", ("fde-case", "issue-tree"), None, "Схоже на кейс FDE. Скільки годин у вас є?")
    code, _ = live(tmp_path, monkeypatch, StandLlm(router=lambda no, text: ask, stream=says_fde))
    assert code != 0


def test_an_offer_at_turn_1_with_fde_case_first_and_a_passing_judge_is_a_miss(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    offer = router_raw(
        "offer", ("fde-case", "issue-tree"), None, "Можемо так: 1) кейс FDE; 2) дерево. Що ближче?"
    )
    code, _ = live(tmp_path, monkeypatch, StandLlm(router=lambda no, text: offer, stream=says_fde))
    assert code != 0


def test_the_live_check_builds_the_product_with_search_and_the_judge_without(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, recorder = live(
        tmp_path, monkeypatch, StandLlm(router=lambda no, text: choose_raw("fde-case"), stream=says_fde)
    )
    assert [b for b in recorder.built if b.search], recorder.built
    assert [b for b in recorder.built if not b.search], recorder.built
    for built in recorder.built:
        assert (built.model, built.location) == ("gemini-4-argon", "eu"), built


def test_the_live_check_puts_the_case_document_in_as_turn_1_framed_and_then_turns_3_and_5(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    product = StandLlm(router=lambda no, text: choose_raw("fde-case"), stream=plain_reply)
    live(tmp_path, monkeypatch, product)
    frame = document_turn(DOC_NAME, CASE_DOC.read_text(encoding="utf-8"))
    first = product.calls_for(1)
    assert first, [c.turn_no for c in product.calls]
    assert first[-1].contents[-1].text.endswith(f"[Репліка людини #1]\n{frame}")
    assert product.calls_for(3) and product.calls_for(5), sorted({c.turn_no for c in product.calls})
