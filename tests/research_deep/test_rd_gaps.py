"""The builder's tests of research-deep: the test gaps the overseer named at its PASS (2026-10-25), kept for
what still holds after deep-research-agent (the third, the queries of the removed search cycle, went with it).

They reuse the sealed helpers of fact-answer (`fa_fakes`) and deep-research-agent (`dra_fakes`) without
changing them.
"""

import importlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

CONTRACT = Path(__file__).resolve().parents[1] / "contract"
for folder in ("fact_answer", "deep_research_agent"):
    if str(CONTRACT / folder) not in sys.path:
        sys.path.insert(0, str(CONTRACT / folder))

fa: Any = importlib.import_module("fa_fakes")
dra: Any = importlib.import_module("dra_fakes")

from thinkhow.facilitation.deep import with_deep  # noqa: E402
from thinkhow.facilitation.route import RouterAnswer  # noqa: E402
from thinkhow.facilitation.types import FacilitatorUpdate, ReplyDelta  # noqa: E402
from thinkhow.platform.research import Planned  # noqa: E402

DQ = "Як Mittelstand купує консалтинг?"


def _with_deep_question(raw: str, deep_question: Any) -> str:
    doc = json.loads(raw)
    doc["deep_question"] = deep_question
    return json.dumps(doc, ensure_ascii=False)


def test_a_blank_deep_question_beside_an_offer_or_an_ask_is_none_and_valid() -> None:
    offer = fa.router_raw("offer", ("alpha", "beta"), None, fa.OFFER_REPLY, "пропоную")
    ask = fa.router_raw("ask", (), None, "Що для вас важливо?")
    for raw in (offer, ask):
        for blank in ("", "   ", "\n"):
            answer = RouterAnswer.model_validate_json(_with_deep_question(raw, blank))
            assert answer.deep_question is None


def test_with_deep_cannot_meet_an_empty_reply_so_its_separator_always_follows_text() -> None:
    """The overseer's case «no text before the deep part» cannot arise: an update never has an empty reply;
    the proposal follows the answer after its separator."""
    with pytest.raises(ValidationError):
        FacilitatorUpdate(reply="", current_phase_id="a_one", phase_exit_met=False, map_updates=[])
    llm = dra.DraLlm(intros=[dra.intro_raw("Ось план агента.", "Запущено.", "Не вдалося.")])
    researcher = dra.FakeResearcher(plans=[Planned("v1_plan_A", "(1) Знайти ринок.")])
    update = FacilitatorUpdate(reply="Почну.", current_phase_id="a_one", phase_exit_met=False, map_updates=[])
    items = list(
        with_deep(iter([update]), lambda: DQ, dra.context(text="Досліди."), llm, dra.REV, researcher)
    )
    shown = "".join(i.text for i in items if isinstance(i, ReplyDelta))
    (last,) = [i for i in items if isinstance(i, FacilitatorUpdate)]
    assert shown.startswith("\n\n") and last.reply == "Почну." + shown
