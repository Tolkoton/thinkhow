"""Contract tests of deep-change-question, rewritten to the deep-research-agent contract (supersede):
`propose` and `deep_changed` of `facilitation/deep.py` — the rewritten research question of a change, the
fallback, the first proposal untouched (slice tester; from the contract «Seam», not the code; by hand)."""

from pathlib import Path
from typing import Any

from dcq_fakes import (
    CHANGE,
    DQ,
    DQ2,
    PLAN_1,
    PLAN_2,
    PROPOSAL_1_DQ,
    PROPOSAL_2_DQ,
    PROPOSAL_2_DQ2,
    dra,
    intro_with,
    pending_of,
)

from thinkhow.facilitation import deep
from thinkhow.facilitation.types import DeepProposed, ReplyDelta
from thinkhow.platform.research import Planned
from thinkhow.workspace import Answered

NOW = dra.T0 + dra.MINUTE


def proposed(items: list[Any]) -> Any:
    found = [i.pending for i in items if isinstance(i, DeepProposed)]
    assert len(found) == 1, items
    return found[0]


def shown(items: list[Any]) -> str:
    return "".join(i.text for i in items if isinstance(i, ReplyDelta))


def changed_with(raw: str, previous: str = DQ) -> tuple[list[Any], Any, Any]:
    llm = dra.DraLlm(intros=[raw])
    researcher = dra.FakeResearcher(plans=[Planned("v1_plan_B", PLAN_2)])
    before = pending_of(previous)
    ctx = dra.context(text=CHANGE, pending_deep=before)
    items = list(deep.deep_changed(before, ctx, llm, researcher, dra.REV))
    return items, llm, researcher


def test_deep_changed_proposes_the_intros_rewritten_question_and_shows_it() -> None:
    items, llm, researcher = changed_with(intro_with(DQ2))
    got = proposed(items)
    assert (got.question, got.plan, got.plan_id) == (DQ2, PLAN_2, "v1_plan_B")
    assert shown(items) == PROPOSAL_2_DQ2
    assert len(llm.of("intro")) == 1
    assert researcher.of("plan") == [(CHANGE, "v1_plan_A")]


def test_on_a_change_a_missing_null_empty_or_blank_intro_question_keeps_the_previous_one() -> None:
    items, _, _ = changed_with(intro_with("  " + DQ2 + "  "))
    assert proposed(items).question == DQ2
    assert shown(items) == PROPOSAL_2_DQ2
    for raw in (intro_with(), intro_with(None), intro_with(""), intro_with("   ")):
        items, llm, _ = changed_with(raw)
        got = proposed(items)
        assert (got.question, got.plan, got.plan_id) == (DQ, PLAN_2, "v1_plan_B"), raw
        assert shown(items) == PROPOSAL_2_DQ, raw
        assert len(llm.of("intro")) == 1, raw


def test_propose_takes_the_intros_question_only_when_changed() -> None:
    before = pending_of(DQ)
    plain_llm = dra.DraLlm(intros=[intro_with(DQ2)])
    plain_researcher = dra.FakeResearcher(plans=[Planned("v1_plan_A", PLAN_1)])
    got = deep.propose(DQ, dra.context(), plain_llm, plain_researcher, dra.REV, False)
    assert (got.question, got.plan) == (DQ, PLAN_1)
    on_change = dra.DraLlm(intros=[intro_with(DQ2)])
    researcher = dra.FakeResearcher(plans=[Planned("v1_plan_B", PLAN_2)])
    ctx = dra.context(text=CHANGE, pending_deep=before)
    got = deep.propose(DQ, ctx, on_change, researcher, dra.REV, False, changed=True, previous=before)
    assert (got.question, got.plan) == (DQ2, PLAN_2)


def test_the_first_proposal_keeps_the_routers_or_facilitators_question_whatever_the_intro_says(
    tmp_path: Path,
) -> None:
    # the router asked for deep research (deep_offer)
    store = dra.new_store(tmp_path / "router")
    ref = dra.seed(store)
    llm = dra.DraLlm(router=[dra.router_deep(DQ)], intros=[intro_with(DQ2)])
    researcher = dra.FakeResearcher(plans=[Planned("v1_plan_A", PLAN_1)])
    got, text = dra.say(store, dra.fac(llm, researcher), ref, "Досліди глибоко, як купують консалтинг.", NOW)
    assert got[-1] == Answered(4), got[-1]
    assert dra.read_doc(store, ref, "deep_pending.json")["pending"]["question"] == DQ
    assert text.endswith(PROPOSAL_1_DQ)
    assert DQ2 not in text

    # the card asked for deep research (with_deep)
    store = dra.new_store(tmp_path / "card")
    ref = dra.seed(store)
    dra.rq.put_routing(store, ref, [dra.rq.d_choose(1, "alpha")])
    card_reply = "Звучить як питання ринку. Що для вас тут найважливіше?"
    llm = dra.DraLlm(
        streams=[dra.Stream([card_reply], dra.card_raw(card_reply, "a_one", DQ))], intros=[intro_with(DQ2)]
    )
    researcher = dra.FakeResearcher(plans=[Planned("v1_plan_A", PLAN_1)])
    got, text = dra.say(store, dra.fac(llm, researcher), ref, "Досліди ринок глибоко.", NOW)
    assert got[-1] == Answered(4), got[-1]
    assert dra.read_doc(store, ref, "deep_pending.json")["pending"]["question"] == DQ
    assert text.endswith(PROPOSAL_1_DQ)
    assert DQ2 not in text
