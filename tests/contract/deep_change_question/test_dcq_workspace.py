"""Contract tests of deep-change-question through `workspace.reply` on `LocalStorage`, rewritten to the
deep-research-agent contract (supersede): the rewritten question of a change reaches the launched research
through the saved proposal `deep_pending.json` (slice tester; from the contracts, not the code)."""

from pathlib import Path
from typing import Any

from dcq_fakes import (
    CHANGE,
    CHANGE_AGAIN,
    DQ,
    DQ2,
    PLAN_1,
    PLAN_2,
    PLAN_3,
    PROPOSAL_2_DQ2,
    PROPOSAL_3_DQ2,
    dra,
    intro_with,
)

from thinkhow.platform.research import Planned
from thinkhow.workspace import Answered, TopicRef

NOW = dra.T0 + dra.MINUTE
YES = "Так, запускай."


def proposed_on_router(root: Path) -> tuple[Any, TopicRef]:
    store = dra.new_store(root)
    ref = dra.seed(store)
    llm = dra.DraLlm(router=[dra.router_deep(DQ)], intros=[intro_with()])
    researcher = dra.FakeResearcher(plans=[Planned("v1_plan_A", PLAN_1)])
    got, _ = dra.say(store, dra.fac(llm, researcher), ref, "Досліди глибоко, як купують консалтинг.", NOW)
    assert got[-1] == Answered(4), got[-1]
    return store, ref


def change(store: Any, ref: TopicRef, text: str, raw: str, planned: Planned) -> tuple[Any, str]:
    llm = dra.DraLlm(consents=[dra.consent_raw("change")], intros=[raw])
    got, shown = dra.say(store, dra.fac(llm, dra.FakeResearcher(plans=[planned])), ref, text, NOW)
    return got, str(shown)


def saved(store: Any, ref: TopicRef) -> tuple[int, str, str, str]:
    doc = dra.read_doc(store, ref, "deep_pending.json")
    p = doc["pending"]
    return doc["turn"], p["question"], p["plan_id"], p["plan"]


def agree(store: Any, ref: TopicRef, turn: int) -> Any:
    yes = dra.FakeResearcher(starts=["v1_research_1"])
    got, _ = dra.say(store, dra.fac(dra.DraLlm(consents=[dra.consent_raw("yes")]), yes), ref, YES, NOW)
    assert got[-1] == Answered(turn), got[-1]
    return yes


def test_the_rewritten_question_is_shown_saved_and_researched_after_yes(tmp_path: Path) -> None:
    # chain A: proposal with DQ -> a change, the intro gives DQ2 -> «так»
    store, ref = proposed_on_router(tmp_path / "a")
    got, shown = change(store, ref, CHANGE, intro_with(DQ2), Planned("v1_plan_B", PLAN_2))
    assert got[-1] == Answered(6), got[-1]
    assert shown == PROPOSAL_2_DQ2
    assert DQ2 in shown and DQ not in shown
    assert saved(store, ref) == (6, DQ2, "v1_plan_B", PLAN_2)
    yes = agree(store, ref, 8)
    ((plan_id, plan, _, _),) = yes.of("start")
    assert (plan_id, plan) == ("v1_plan_B", PLAN_2)
    running = dra.read_doc(store, ref, "deep_running.json")
    assert [(r["id"], r["question"]) for r in running["researches"]] == [("v1_research_1", DQ2)]

    # chain B: the same, then one more change whose intro has no question -> DQ2 stays -> «так»
    store, ref = proposed_on_router(tmp_path / "b")
    got, _ = change(store, ref, CHANGE, intro_with(DQ2), Planned("v1_plan_B", PLAN_2))
    assert got[-1] == Answered(6), got[-1]
    got, shown = change(store, ref, CHANGE_AGAIN, intro_with(), Planned("v1_plan_C", PLAN_3))
    assert got[-1] == Answered(8), got[-1]
    assert shown == PROPOSAL_3_DQ2
    assert saved(store, ref) == (8, DQ2, "v1_plan_C", PLAN_3)
    agree(store, ref, 10)
    running = dra.read_doc(store, ref, "deep_running.json")
    assert [(r["id"], r["question"]) for r in running["researches"]] == [("v1_research_1", DQ2)]
