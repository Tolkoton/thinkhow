"""Contract tests of deep-research-agent, `facilitation/deep.py`: brief, proposal_text, propose, deep_agreed,
deep_changed, collect, the paths without a researcher (Q10) (slice tester; from the contract)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from dra_fakes import (
    DraLlm,
    FakeResearcher,
    Stream,
    card_raw,
    context,
    install_logs,
    intro_raw,
    pending,
    rq,
    unavailable,
)

from thinkhow.facilitation import deep, respond
from thinkhow.facilitation.types import (
    DeepBroken,
    DeepProposed,
    DeepReady,
    DeepRunning,
    DeepStarted,
    FacilitatorUpdate,
    PendingDeep,
    ReplyDelta,
    Source,
    Turn,
)
from thinkhow.platform.research import Broken, Planned, Ready, Running

DQ = "Як компанії Mittelstand купують консалтинг?"
INTRO = "Ось план, який склав агент дослідження. Запускати чи щось змінити?"
STARTED = "Дослідження запущено — можна писати далі; звіт з'явиться тут."
FAILED = "Не вдалося запустити дослідження; можна попросити пізніше."
PLAN_1 = "(1) Знайти, як Mittelstand обирає консультантів.\n(2) Знайти ціни."
PLAN_2 = "(1) Знайти конкурентів.\n(2) Знайти ціни."
PLAN_3 = "(1) Знайти конкурентів у Саксонії."
CHANGE = "Не треба про ціни, додай конкурентів."


def check_brief(text: str, history: list[Turn], said: str, question: str, language_line: str) -> None:
    """The parts of a brief, in order: the conversation by roles, the turn, the question, the language."""
    at = 0
    for turn in history:
        head = "Людина:" if turn.role == "user" else "Фасилітатор:"
        found = text.find(head, at)
        assert found >= 0, (head, text)
        line_end = text.find("\n", found)
        line = text[found : line_end if line_end >= 0 else len(text)]
        assert turn.text in line, (turn.text, line)
        at = found + len(head) + len(turn.text)
    for part in (said, "[Питання дослідження]", question, language_line):
        found = text.find(part, at)
        assert found >= 0, (part, text[at:])
        at = found + len(part)


def test_brief_holds_the_conversation_the_turn_the_question_and_the_language_line() -> None:
    history = [
        Turn(role="user", text="Хочу продавати консалтинг у Німеччині."),
        Turn(role="model", text="Кому саме ви хочете продавати?"),
        Turn(role="user", text="Документ «план.pdf»: Бізнес-план на 2027 рік, ринок DACH."),
        Turn(role="model", text="Що в плані для вас найважливіше?"),
    ]
    ctx = context(text="Досліди ринок Mittelstand глибоко.", history=history, language="Українська (uk)")
    got = deep.brief(ctx, DQ)
    check_brief(
        got,
        history,
        "Досліди ринок Mittelstand глибоко.",
        DQ,
        "Write the research plan and the report in Українська (uk).",
    )


def test_brief_without_a_language_names_the_language_of_the_conversation() -> None:
    ctx = context(text="Досліди глибоко.", language=None)
    got = deep.brief(ctx, DQ)
    check_brief(
        got,
        list(ctx.history),
        "Досліди глибоко.",
        DQ,
        "Write the research plan and the report in the language of the conversation.",
    )


def test_proposal_text_is_the_intro_the_question_and_the_plan() -> None:
    p = pending(plan=PLAN_1, question=DQ, intro=INTRO)
    assert deep.proposal_text(p) == (
        "Ось план, який склав агент дослідження. Запускати чи щось змінити?\n\n"
        "Як компанії Mittelstand купують консалтинг?\n"
        "(1) Знайти, як Mittelstand обирає консультантів.\n(2) Знайти ціни."
    )


def test_propose_asks_the_agent_for_a_plan_of_the_brief_and_the_intro_call_beside_it() -> None:
    llm = DraLlm(intros=[intro_raw(INTRO, STARTED, FAILED, deepest=True)])
    researcher = FakeResearcher(plans=[Planned("v1_plan_A", PLAN_1)])
    ctx = context(text="Досліди якнайглибше ринок.")
    got = deep.propose(DQ, ctx, llm, researcher, rq.REV, first=False)
    assert got == PendingDeep(
        question=DQ,
        intro=INTRO,
        plan=PLAN_1,
        plan_id="v1_plan_A",
        deepest=True,
        started=STARTED,
        failed=FAILED,
    )
    plans = researcher.of("plan")
    assert len(plans) == 1
    brief, previous = plans[0]
    assert previous is None
    check_brief(
        brief,
        list(ctx.history),
        "Досліди якнайглибше ринок.",
        DQ,
        "Write the research plan and the report in the language of the conversation.",
    )
    assert len(llm.of("intro")) == 1


def test_propose_on_a_change_refines_the_previous_plan_with_the_change_and_rewrites_the_question() -> None:
    before = pending(plan_id="v1_plan_A", plan=PLAN_1, question=DQ)
    llm = DraLlm(intros=[intro_raw(INTRO, STARTED, FAILED, question="  Хто конкуренти в консалтингу?  ")])
    researcher = FakeResearcher(plans=[Planned("v1_plan_B", PLAN_2)])
    ctx = context(text=CHANGE, pending_deep=before)
    got = deep.propose(DQ, ctx, llm, researcher, rq.REV, first=False, changed=True, previous=before)
    assert researcher.of("plan") == [(CHANGE, "v1_plan_A")]
    assert got.question == "Хто конкуренти в консалтингу?"
    assert (got.plan, got.plan_id, got.deepest) == (PLAN_2, "v1_plan_B", False)
    llm = DraLlm(intros=[intro_raw(INTRO, STARTED, FAILED, question="   ")])
    researcher = FakeResearcher(plans=[Planned("v1_plan_C", PLAN_3)])
    got = deep.propose(DQ, ctx, llm, researcher, rq.REV, first=False, changed=True, previous=before)
    assert got.question == DQ


def test_deep_agreed_starts_the_research_and_answers_with_the_started_line() -> None:
    p = pending(plan_id="v1_plan_A", plan=PLAN_1, question=DQ, deepest=True, started=STARTED)
    researcher = FakeResearcher(starts=["v1_research_1"])
    ctx = context(text="Так, запускай.", phase="a_two", pending_deep=p)
    items = list(deep.deep_agreed(p, ctx, researcher))
    assert items == [
        ReplyDelta(STARTED),
        DeepStarted("v1_research_1", DQ, True),
        FacilitatorUpdate(reply=STARTED, current_phase_id="a_two", phase_exit_met=False, map_updates=[]),
    ]
    starts = researcher.of("start")
    assert len(starts) == 1
    plan_id, plan, brief, deepest = starts[0]
    assert (plan_id, plan, deepest) == ("v1_plan_A", PLAN_1, True)
    check_brief(
        brief,
        list(ctx.history),
        "Так, запускай.",
        DQ,
        "Write the research plan and the report in the language of the conversation.",
    )


def test_deep_agreed_when_start_is_unavailable_answers_failed_without_deep_started(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    logs = install_logs(monkeypatch, capsys)
    p = pending(failed=FAILED)
    researcher = FakeResearcher(starts=[unavailable()])
    items = list(deep.deep_agreed(p, context(text="Так.", pending_deep=p), researcher))
    assert not any(isinstance(i, DeepStarted) for i in items)
    assert "".join(i.text for i in items if isinstance(i, ReplyDelta)) == FAILED
    updates = [i for i in items if isinstance(i, FacilitatorUpdate)]
    assert len(updates) == 1 and updates[0].reply == FAILED
    assert len(logs.events("deep_unavailable")) >= 1


def proposed_of(items: list[Any]) -> PendingDeep:
    found = [i.pending for i in items if isinstance(i, DeepProposed)]
    assert len(found) == 1, items
    return found[0]


def test_I4_start_gets_the_agreed_proposal_and_a_change_always_refines_the_shown_plan() -> None:
    first = context(text="Досліди глибоко.")
    researcher = FakeResearcher(
        plans=[Planned("v1_plan_A", PLAN_1), Planned("v1_plan_B", PLAN_2), Planned("v1_plan_C", PLAN_3)],
        starts=["v1_research_1", "v1_research_2"],
    )
    # without a change: previous=None
    llm = DraLlm(intros=[intro_raw(INTRO, STARTED, FAILED)])
    a = deep.propose(DQ, first, llm, researcher, rq.REV, first=True)
    assert researcher.of("plan")[0][1] is None
    # agreeing to the first proposal at once: its own id, plan and deepest
    list(deep.deep_agreed(a, context(text="Так.", pending_deep=a), researcher))
    assert researcher.of("start")[0][0::3] == ("v1_plan_A", False)
    assert researcher.of("start")[0][1] == PLAN_1
    # a change asking for the deepest research, then a change with a blank question
    llm = DraLlm(intros=[intro_raw(INTRO, STARTED, FAILED, deepest=True, question="Хто конкуренти?")])
    b = proposed_of(list(deep.deep_changed(a, context(text=CHANGE, pending_deep=a), llm, researcher, rq.REV)))
    assert researcher.of("plan")[1] == (CHANGE, "v1_plan_A")
    llm = DraLlm(intros=[intro_raw(INTRO, STARTED, FAILED, deepest=False, question="")])
    c = proposed_of(
        list(deep.deep_changed(b, context(text="Лише Саксонія.", pending_deep=b), llm, researcher, rq.REV))
    )
    assert researcher.of("plan")[2] == ("Лише Саксонія.", "v1_plan_B")
    assert (c.plan_id, c.plan, c.deepest, c.question) == ("v1_plan_C", PLAN_3, False, "Хто конкуренти?")
    # agreeing after the changes: the last plan, never an older one
    list(deep.deep_agreed(c, context(text="Так.", pending_deep=c), researcher))
    plan_id, plan, _, deepest = researcher.of("start")[1]
    assert (plan_id, plan, deepest) == ("v1_plan_C", PLAN_3, False)
    # the deepest of a change is carried to its start
    researcher = FakeResearcher(starts=["v1_research_3"])
    list(deep.deep_agreed(b, context(text="Так.", pending_deep=b), researcher))
    plan_id, plan, _, deepest = researcher.of("start")[0]
    assert (plan_id, plan, deepest) == ("v1_plan_B", PLAN_2, True)


def test_deep_changed_shows_the_new_proposal_as_text_and_leaves_it_waiting() -> None:
    a = pending(plan_id="v1_plan_A", plan=PLAN_1, question=DQ)
    llm = DraLlm(intros=[intro_raw(INTRO, STARTED, FAILED)])
    researcher = FakeResearcher(plans=[Planned("v1_plan_B", PLAN_2)])
    items = list(deep.deep_changed(a, context(text=CHANGE, pending_deep=a), llm, researcher, rq.REV))
    b = proposed_of(items)
    assert (b.plan_id, b.plan, b.question) == ("v1_plan_B", PLAN_2, DQ)
    text = "".join(i.text for i in items if isinstance(i, ReplyDelta))
    assert text == INTRO + "\n\n" + DQ + "\n" + PLAN_2


class Fixed:
    def __init__(self, state: Any) -> None:
        self.value = state
        self.asked: list[str] = []

    def plan(self, brief: str, previous: str | None) -> Planned:
        raise AssertionError("collect only asks the state")

    def start(self, plan_id: str, plan: str, brief: str, deepest: bool) -> str:
        raise AssertionError("collect only asks the state")

    def state(self, research_id: str) -> Any:
        self.asked.append(research_id)
        if isinstance(self.value, BaseException):
            raise self.value
        return self.value


def test_collect_translates_the_state_and_takes_the_links_as_sources_each_address_once() -> None:
    text = (
        "# Звіт\n\nРинок росте [cite: 1].\n\n1. [niss.gov.ua](https://niss.gov.ua/a)\n"
        "2. [djinni.co](https://djinni.co/b?x=1&y=2)\n3. [niss.gov.ua](https://niss.gov.ua/a)\n"
        "Не посилання: [текст] (дужки) і ftp://x."
    )
    got = deep.collect(Fixed(Ready(text)), "r1")
    assert got == DeepReady(
        text,
        (Source("niss.gov.ua", "https://niss.gov.ua/a"), Source("djinni.co", "https://djinni.co/b?x=1&y=2")),
    )
    assert deep.collect(Fixed(Ready("Звіт без посилань.")), "r1") == DeepReady("Звіт без посилань.", ())
    assert deep.collect(Fixed(Running()), "r1") == DeepRunning()
    assert deep.collect(Fixed(Broken("budget_exceeded")), "r1") == DeepBroken("budget_exceeded")
    assert deep.collect(Fixed(Broken("not_found")), "r1") == DeepBroken("not_found")


def test_collect_lets_research_unavailable_through() -> None:
    from thinkhow.platform.research import ResearchUnavailable

    fixed = Fixed(unavailable())
    with pytest.raises(ResearchUnavailable):
        deep.collect(fixed, "r1")
    assert fixed.asked == ["r1"]


# --- Q10: no researcher ---


def test_without_a_researcher_the_cards_deep_question_is_ignored() -> None:
    reply_text = "Звучить як питання ринку. Що для вас тут найважливіше?"
    llm = DraLlm(streams=[Stream([reply_text], card_raw(reply_text, "a_one", DQ))])
    ctx = rq.context(routing=rq.ROUTED, text="Досліди глибоко ринок кав'ярень.")
    items = list(respond(ctx, rq.knowledge(), llm, None))
    assert not any(isinstance(i, DeepProposed) for i in items)
    assert "".join(i.text for i in items if isinstance(i, ReplyDelta)) == reply_text
    assert llm.of("intro") == []


def test_without_a_researcher_a_waiting_proposal_is_an_ordinary_conversation() -> None:
    reply_text = "Добре. Що для вас тут найважливіше?"
    p = pending()
    llm = DraLlm(
        consents=['{"answer": "yes"}'], streams=[Stream([reply_text], card_raw(reply_text, "a_one"))]
    )
    base = rq.context(routing=rq.ROUTED, text="Так, запускай.")
    ctx = replace(base, pending_deep=p)
    items = list(respond(ctx, rq.knowledge(), llm, None))
    assert not any(isinstance(i, (DeepStarted, DeepProposed)) for i in items)
    assert "".join(i.text for i in items if isinstance(i, ReplyDelta)) == reply_text
