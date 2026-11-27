"""Contract tests of deep-change-question, rewritten to the deep-research-agent contract (supersede): the old
slice's three rules (question on a change, question of a first proposal, question of the launched research)
over many inputs, now in the new form (`DeepIntro.question`, the agent's plan, `DeepStarted`). Named without
`test_I<n>_`: the new contract's I1-I7 are other rules (slice tester; from the contracts, values by hand)."""

from pathlib import Path
from typing import Any

from dcq_fakes import (
    ABSENT,
    CHANGE,
    CHANGE_AGAIN,
    DQ,
    DQ2,
    DQ3,
    PLAN_1,
    PLAN_2,
    PLAN_3,
    dra,
    intro_with,
    pending_of,
)

from thinkhow.facilitation import deep
from thinkhow.facilitation.types import DeepProposed
from thinkhow.platform.research import Planned
from thinkhow.workspace import Answered

NOW = dra.T0 + dra.MINUTE
YES = "Так, запускай."


def the_question(items: list[Any]) -> str:
    (event,) = [i for i in items if isinstance(i, DeepProposed)]
    question: str = event.pending.question
    return question


def test_on_a_change_the_question_is_the_trimmed_intro_question_if_not_empty_else_the_previous_one() -> None:
    cases = [
        (DQ, ABSENT, DQ),
        (DQ, None, DQ),
        (DQ, "", DQ),
        (DQ, " \t\n ", DQ),
        (DQ, "  " + DQ2 + "  ", DQ2),
        (DQ, DQ, DQ),
        (DQ, DQ3, DQ3),
        (DQ2, ABSENT, DQ2),
        (DQ2, None, DQ2),
        (DQ2, "", DQ2),
        (DQ2, "   ", DQ2),
        (DQ2, "\n" + DQ3 + " ", DQ3),
        (DQ2, DQ2, DQ2),
        (DQ2, DQ, DQ),
    ]
    for previous, given, expected in cases:
        llm = dra.DraLlm(intros=[intro_with(given)])
        researcher = dra.FakeResearcher(plans=[Planned("v1_plan_B", PLAN_2)])
        before = pending_of(previous)
        ctx = dra.context(text=CHANGE, pending_deep=before)
        items = list(deep.deep_changed(before, ctx, llm, researcher, dra.REV))
        assert the_question(items) == expected, (previous, given)


def test_the_first_proposal_keeps_the_given_question_whatever_the_intro_returns_in_question() -> None:
    for asked in (DQ, DQ3):
        for given in (ABSENT, None, "", "   ", DQ2, "  " + DQ2 + "  ", DQ, DQ3):
            for first in (True, False):
                llm = dra.DraLlm(intros=[intro_with(given)])
                researcher = dra.FakeResearcher(plans=[Planned("v1_plan_A", PLAN_1)])
                ctx = dra.context(history=[], turn_no=1) if first else dra.context()
                got = deep.propose(asked, ctx, llm, researcher, dra.REV, first)
                assert got.question == asked, (asked, given, first)


def _chain(root: Path, changes: list[Any]) -> tuple[str, Any, Any]:
    """A proposal on the router with DQ, then the changes (each an intro `question` or ABSENT), then «так».
    Returns the last shown proposal, the researcher of «так» and the topic's deep_running.json."""
    store = dra.new_store(root)
    ref = dra.seed(store)
    llm = dra.DraLlm(router=[dra.router_deep(DQ)], intros=[intro_with()])
    researcher = dra.FakeResearcher(plans=[Planned("v1_plan_A", PLAN_1)])
    got, last = dra.say(store, dra.fac(llm, researcher), ref, "Досліди глибоко, як купують консалтинг.", NOW)
    assert got[-1] == Answered(4), got[-1]
    turn = 4
    plans = [Planned("v1_plan_B", PLAN_2), Planned("v1_plan_C", PLAN_3)]
    for n, given in enumerate(changes):
        llm = dra.DraLlm(consents=[dra.consent_raw("change")], intros=[intro_with(given)])
        researcher = dra.FakeResearcher(plans=[plans[n % 2]])
        got, last = dra.say(store, dra.fac(llm, researcher), ref, CHANGE if n % 2 == 0 else CHANGE_AGAIN, NOW)
        turn += 2
        assert got[-1] == Answered(turn), got[-1]
    yes = dra.FakeResearcher(starts=["v1_research_1"])
    got, _ = dra.say(store, dra.fac(dra.DraLlm(consents=[dra.consent_raw("yes")]), yes), ref, YES, NOW)
    assert got[-1] == Answered(turn + 2), got[-1]
    return last, yes, dra.read_doc(store, ref, "deep_running.json")


def test_after_yes_the_research_is_launched_on_the_question_of_the_last_shown_proposal(
    tmp_path: Path,
) -> None:
    chains: list[tuple[list[Any], str]] = [
        ([], DQ),
        ([DQ2], DQ2),
        ([None], DQ),
        (["   "], DQ),
        ([DQ2, ABSENT], DQ2),
        ([DQ2, "  " + DQ3 + "  "], DQ3),
        ([DQ2, DQ], DQ),
        ([ABSENT, DQ3, ""], DQ3),
    ]
    for i, (changes, expected) in enumerate(chains):
        last, yes, running = _chain(tmp_path / str(i), changes)
        assert "\n\n" + expected + "\n(1) " in last, (changes, last)
        ((_, _, brief, _),) = yes.of("start")
        asked = brief[brief.rindex("[Питання дослідження]") : brief.rindex("Write the research plan")]
        assert expected in asked, (changes, asked)
        assert [q for q in (DQ, DQ2, DQ3) if q in asked] == [expected], (changes, asked)
        assert [r["question"] for r in running["researches"]] == [expected], changes
