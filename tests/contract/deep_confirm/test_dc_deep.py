"""Contract tests of deep-research-confirm-first: the functions of `facilitation/deep.py` — `propose`,
`proposal_text`, `consent`, `with_deep`, `deep_offer`, `deep_agreed`, `deep_changed` — rewritten to the
deep-research-agent contract (supersede; slice tester; from the contract «Seam», not the code; expected values
written by hand)."""

from typing import Any

import pytest
from dc_fakes import (
    CARD_REPLY,
    CHANGE,
    DQ,
    FIRST_REPLY_LINE,
    ID_A,
    ID_B,
    INTRO_A,
    INTRO_RAW_A,
    INTRO_RAW_B,
    PENDING_A,
    PENDING_B,
    PLAN_A,
    PLAN_B,
    PLAN_C,
    PROPOSAL_A,
    PROPOSAL_B,
    PROPOSAL_C,
    QUESTION_HEAD,
    RESEARCH_1,
    REV,
    STARTED,
    DcLlm,
    FakeResearcher,
    api,
    consent_raw,
    context,
    pending,
    planned,
    starting,
)

from thinkhow.facilitation import deep
from thinkhow.facilitation.types import (
    FacilitationError,
    FacilitatorUpdate,
    MapUpdate,
    ReplyDelta,
    ResearchEvent,
    Turn,
)

NO_HISTORY: list[Turn] = []


def shown(items: list[Any]) -> str:
    return "".join(i.text for i in items if isinstance(i, ReplyDelta))


def proposed(items: list[Any]) -> list[Any]:
    return [i for i in items if type(i).__name__ == "DeepProposed"]


def started(items: list[Any]) -> list[Any]:
    return [i for i in items if type(i).__name__ == "DeepStarted"]


def updates(items: list[Any]) -> list[FacilitatorUpdate]:
    return [i for i in items if isinstance(i, FacilitatorUpdate)]


# ------------------------------------------------------------------ propose


def test_propose_makes_one_intro_call_beside_one_agent_plan_and_returns_the_pending() -> None:
    llm = DcLlm(intros=[INTRO_RAW_A])
    researcher = planned((ID_A, PLAN_A))
    got = deep.propose(DQ, context(), llm, researcher, REV, False)
    assert got == PENDING_A
    assert len(researcher.of("plan")) == 1 and researcher.of("plan")[0][1] is None
    assert researcher.of("start") == []
    assert len(llm.of("intro")) == 1
    call = llm.of("intro")[0]
    assert call.system.startswith(deep.RULES["Вступ"])
    assert call.contents[-1].text.endswith(QUESTION_HEAD + DQ)


def test_propose_puts_the_first_reply_line_into_the_intro_frame_only_when_first() -> None:
    first = DcLlm(intros=[INTRO_RAW_A])
    deep.propose(DQ, context(history=NO_HISTORY, turn_no=1), first, planned((ID_A, PLAN_A)), REV, True)
    assert FIRST_REPLY_LINE + "\n\n" in first.of("intro")[0].text
    other = DcLlm(intros=[INTRO_RAW_A])
    deep.propose(DQ, context(history=NO_HISTORY, turn_no=1), other, planned((ID_A, PLAN_A)), REV, False)
    assert FIRST_REPLY_LINE not in other.of("intro")[0].text
    assert FIRST_REPLY_LINE not in other.of("intro")[0].system


# ------------------------------------------------------------------ proposal_text


def test_proposal_text_is_intro_blank_line_question_and_the_agents_plan() -> None:
    text = api(deep, "proposal_text")
    assert text(PENDING_A) == PROPOSAL_A
    assert text(PENDING_B) == PROPOSAL_B
    assert text(
        pending("v1_plan_C", PLAN_C, "Ось план агента про чотири боки ринку. Запускати чи змінити?")
    ) == (PROPOSAL_C)


# ------------------------------------------------------------------ consent


def test_consent_returns_the_answer_of_one_deep_consent_call() -> None:
    for word in ("yes", "change", "no", "other"):
        llm = DcLlm(consents=[consent_raw(word)])
        assert api(deep, "consent")(context(text="Так, давай."), llm, REV) == word
        assert len(llm.of("consent")) == 1
        assert llm.of("consent")[0].system.startswith(deep.RULES["Згода"])


def test_consent_retries_an_invalid_answer_once_then_raises_facilitation_error() -> None:
    once = DcLlm(consents=['{"answer": "maybe"}', consent_raw("no")])
    assert api(deep, "consent")(context(text="Ні."), once, REV) == "no"
    twice = DcLlm(consents=['{"answer": "maybe"}', "{}"])
    with pytest.raises(FacilitationError):
        api(deep, "consent")(context(text="Ні."), twice, REV)
    assert len(twice.of("consent")) == 2


# ------------------------------------------------------------------ with_deep


GOAL_UPDATE = MapUpdate(op="add", id="i2", type="goal", text="знайти перших клієнтів", turn="t3")


def card_items() -> list[Any]:
    return [
        ReplyDelta(text=CARD_REPLY),
        FacilitatorUpdate(
            reply=CARD_REPLY, current_phase_id="a_one", phase_exit_met=True, map_updates=[GOAL_UPDATE]
        ),
    ]


def test_with_deep_appends_the_proposal_and_keeps_the_rest_of_the_update() -> None:
    llm = DcLlm(intros=[INTRO_RAW_A])
    researcher = planned((ID_A, PLAN_A))
    items = list(deep.with_deep(iter(card_items()), lambda: DQ, context(), llm, REV, researcher=researcher))
    text = shown(items)
    assert text.startswith(CARD_REPLY) and text.endswith(PROPOSAL_A)
    assert text[len(CARD_REPLY) : -len(PROPOSAL_A)].strip() == ""
    assert len(proposed(items)) == 1 and proposed(items)[0].pending == PENDING_A
    (update,) = updates(items)
    assert items.index(proposed(items)[0]) < items.index(update)
    assert update.reply == text
    assert (update.current_phase_id, update.phase_exit_met, update.map_updates) == (
        "a_one",
        True,
        [GOAL_UPDATE],
    )
    assert researcher.of("start") == [] and started(items) == []
    assert FIRST_REPLY_LINE not in llm.of("intro")[0].text


def test_with_deep_under_deep_off_ignores_the_question() -> None:
    llm = DcLlm()
    researcher = FakeResearcher()
    items = list(
        deep.with_deep(
            iter(card_items()), lambda: DQ, context(deep_off=True), llm, REV, researcher=researcher
        )
    )
    assert shown(items) == CARD_REPLY
    assert proposed(items) == []
    (update,) = updates(items)
    assert update == card_items()[1]
    assert llm.calls == [] and researcher.calls == []


# ------------------------------------------------------------------ deep_offer, deep_agreed, deep_changed


def test_deep_offer_shows_the_proposal_and_yields_the_event_and_an_update_without_phase_or_map() -> None:
    llm = DcLlm(intros=[INTRO_RAW_A])
    researcher = planned((ID_A, PLAN_A))
    items = list(deep.deep_offer(DQ, context(history=NO_HISTORY, turn_no=1), llm, REV, researcher=researcher))
    assert shown(items) == PROPOSAL_A
    assert len(proposed(items)) == 1 and proposed(items)[0].pending == PENDING_A
    (update,) = updates(items)
    assert items.index(proposed(items)[0]) < items.index(update)
    assert update == FacilitatorUpdate(
        reply=PROPOSAL_A, current_phase_id=None, phase_exit_met=False, map_updates=[]
    )
    assert researcher.of("start") == []
    assert FIRST_REPLY_LINE in llm.of("intro")[0].text
    later = DcLlm(intros=[INTRO_RAW_A])
    list(deep.deep_offer(DQ, context(), later, REV, researcher=planned((ID_A, PLAN_A))))
    assert FIRST_REPLY_LINE not in later.of("intro")[0].text


def test_deep_agreed_starts_the_shown_plan_and_answers_the_started_line_keeping_the_phase() -> None:
    researcher = starting(RESEARCH_1)
    ctx = context(text="Так, запускай.", phase="a_two", pending_deep=PENDING_A)
    items = list(deep.deep_agreed(PENDING_A, ctx, researcher))
    assert shown(items) == STARTED
    assert researcher.of("plan") == []
    (start,) = researcher.of("start")
    assert (start[0], start[1], start[3]) == (ID_A, PLAN_A, False)
    (event,) = started(items)
    assert (event.research_id, event.question, event.deepest) == (RESEARCH_1, DQ, False)
    assert [i for i in items if isinstance(i, ResearchEvent)] == []
    (update,) = updates(items)
    assert update == FacilitatorUpdate(
        reply=STARTED, current_phase_id="a_two", phase_exit_met=False, map_updates=[]
    )
    assert proposed(items) == []


def test_deep_changed_proposes_again_for_the_same_question_refining_the_shown_plan() -> None:
    llm = DcLlm(intros=[INTRO_RAW_B])
    researcher = planned((ID_B, PLAN_B))
    ctx = context(text=CHANGE, phase="a_two", history=NO_HISTORY, turn_no=1, pending_deep=PENDING_A)
    items = list(deep.deep_changed(PENDING_A, ctx, llm, researcher, REV))
    assert shown(items) == PROPOSAL_B
    assert len(proposed(items)) == 1 and proposed(items)[0].pending == PENDING_B
    (update,) = updates(items)
    assert update == FacilitatorUpdate(
        reply=PROPOSAL_B, current_phase_id="a_two", phase_exit_met=False, map_updates=[]
    )
    assert researcher.of("plan") == [(CHANGE, ID_A)]
    frame = llm.of("intro")[0]
    assert CHANGE in frame.text
    assert FIRST_REPLY_LINE not in frame.text
    assert researcher.of("start") == []
    assert INTRO_A not in shown(items)


def test_deep_research_and_deep_answer_are_gone_from_deep() -> None:
    assert not hasattr(deep, "deep_research")
    assert not hasattr(deep, "deep_answer")
