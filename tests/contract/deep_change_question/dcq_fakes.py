"""Helpers for the deep-change-question contract tests, rewritten to the deep-research-agent contract
(supersede; slice tester; from the contracts, not the code).

The sealed helpers of deep-research-agent (`dra_fakes`: the model double `DraLlm`, the `Researcher` double
`FakeResearcher`, contexts, the workspace side) are reused as they are: their folder is put on `sys.path`.

Written by hand here: the first research question DQ, a refined one DQ2 (it does not contain DQ as a
substring) and a third one DQ3, the intro answers with or without the `question` field, and the proposals'
texts (intro + blank line + question + line break + the agent's plan — written out, not computed).
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
_DRA = str(HERE.parent / "deep_research_agent")
if _DRA not in sys.path:
    sys.path.insert(0, _DRA)

dra: Any = importlib.import_module("dra_fakes")  # the sealed deep-research-agent helpers

CHANGE_PREFIX = "[Стан] Людина змінює попередній план"

DQ = "Як компанії Mittelstand купують консалтинг?"
DQ2 = "Хто конкурує з консультантами для Mittelstand у Саксонії і як там знайти перших клієнтів?"
DQ3 = "Які програми IHK оплачують консалтинг для Mittelstand і як швидко там платять?"

CHANGE = "Не треба про ціни, додай конкурентів у Саксонії."
CHANGE_AGAIN = "І додай, як швидко там платять за консалтинг."

INTRO = "Ось план, який склав агент дослідження. Запускати чи щось змінити?"
STARTED = "Дослідження запущено — можна писати далі; звіт з'явиться тут."
FAILED = "Не вдалося запустити дослідження; можна попросити пізніше."

PLAN_1 = "(1) Знайти, як Mittelstand обирає консультантів.\n(2) Знайти ціни."
PLAN_2 = "(1) Знайти конкурентів у Саксонії.\n(2) Знайти, де шукати перших клієнтів."
PLAN_3 = "(1) Знайти програми IHK.\n(2) Знайти строки оплати."

_ABSENT = object()
ABSENT: Any = _ABSENT


def intro_with(question: Any = _ABSENT, deepest: bool = False) -> str:
    """A raw «Вступ» answer; `question` left out of the JSON unless given (None is written as null)."""
    doc: dict[str, Any] = {"intro": INTRO, "started": STARTED, "failed": FAILED, "deepest": deepest}
    if question is not _ABSENT:
        doc["question"] = question
    return json.dumps(doc, ensure_ascii=False)


PROPOSAL_1_DQ = (
    "Ось план, який склав агент дослідження. Запускати чи щось змінити?\n\n"
    "Як компанії Mittelstand купують консалтинг?\n"
    "(1) Знайти, як Mittelstand обирає консультантів.\n(2) Знайти ціни."
)
PROPOSAL_2_DQ2 = (
    "Ось план, який склав агент дослідження. Запускати чи щось змінити?\n\n"
    "Хто конкурує з консультантами для Mittelstand у Саксонії і як там знайти перших клієнтів?\n"
    "(1) Знайти конкурентів у Саксонії.\n(2) Знайти, де шукати перших клієнтів."
)
PROPOSAL_2_DQ = (
    "Ось план, який склав агент дослідження. Запускати чи щось змінити?\n\n"
    "Як компанії Mittelstand купують консалтинг?\n"
    "(1) Знайти конкурентів у Саксонії.\n(2) Знайти, де шукати перших клієнтів."
)
PROPOSAL_3_DQ2 = (
    "Ось план, який склав агент дослідження. Запускати чи щось змінити?\n\n"
    "Хто конкурує з консультантами для Mittelstand у Саксонії і як там знайти перших клієнтів?\n"
    "(1) Знайти програми IHK.\n(2) Знайти строки оплати."
)


def pending_of(question: str, plan_id: str = "v1_plan_A", plan: str = PLAN_1) -> Any:
    return dra.pending(
        plan_id=plan_id, plan=plan, question=question, intro=INTRO, started=STARTED, failed=FAILED
    )
