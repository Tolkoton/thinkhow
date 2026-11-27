"""Contract tests of research-deep, `facilitation/deep.py`: `with_deep` (slice tester; from the contract).

Superseded by deep-research-confirm-first: `deep_research` (plan + cycle in one reply) is gone; the plan is
`propose`, and `with_deep` appends a proposal instead of the cycle.
Superseded by deep-research-agent: the cycle (`run_deep`, its searches, its report, `DeepPlan`, `DeepReport`,
`DeepDone`, the rules «План», «Пошук», «Звіт») is gone and its tests with it; the proposal `with_deep`
appends is the agent's plan. `with_deep` takes the agent now («як тепер, з `researcher`»), and the contract
does not fix where the parameter goes, so it is driven through `respond`, whose signature it fixes."""

from typing import Any

from rdp_fakes import (
    DQ,
    PROPOSAL,
    Stream,
    agent,
    card_answer,
    fact_update,
    full_deep,
    pending,
    rq,
)

from thinkhow.facilitation import respond
from thinkhow.facilitation.types import DeepProposed, FacilitatorUpdate, ReplyDelta, ResearchEvent


def test_with_deep_reads_deep_question_when_the_update_came_and_appends_the_proposal_to_the_held_update() -> (
    None
):
    own = fact_update("d3-1", "Мета: перші гроші.", "t3")
    raw = card_answer("Звучить як ринок.", "a_two", True, [own], deep_question=DQ)
    llm = full_deep(streams=[Stream(["Звучить ", "як ринок."], raw, None)])
    researcher = agent()
    got: list[Any] = list(respond(rq.context(), rq.knowledge(), llm, researcher))
    assert got[:2] == [ReplyDelta("Звучить "), ReplyDelta("як ринок.")]
    rest = got[2:]
    assert isinstance(rest[-1], FacilitatorUpdate)
    assert [i for i in got if isinstance(i, FacilitatorUpdate)] == [rest[-1]]
    (offer,) = [i for i in rest if isinstance(i, DeepProposed)]
    assert rest.index(offer) < len(rest) - 1
    assert offer.pending == pending()
    shown = "".join(i.text for i in got if isinstance(i, ReplyDelta))
    assert shown.startswith("Звучить як ринок.") and shown.endswith(PROPOSAL)
    assert shown[len("Звучить як ринок.") : -len(PROPOSAL)].strip() == ""
    update = rest[-1]
    assert update.reply == shown
    assert (update.current_phase_id, update.phase_exit_met) == ("a_two", True)
    assert [u.model_dump() for u in update.map_updates] == [own]
    assert len(researcher.of("plan")) == 1 and len(llm.of("intro")) == 1
    assert researcher.of("start") == []
    assert not any(isinstance(i, ResearchEvent) and i.depth == "deep" for i in got)
