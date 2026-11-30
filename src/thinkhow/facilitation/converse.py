"""The router before the facilitator (F5 without the experience path): who leads the reply, when a card ends.

Does NOT read steps.json, plan a route ahead or store anything (workspace does); the notes are read by
`route` and `respond`.
"""

from collections.abc import Callable, Iterator
from dataclasses import replace

from thinkhow.facilitation.answer import answer_fact
from thinkhow.facilitation.deep import consent, deep_agreed, deep_changed, deep_offer
from thinkhow.facilitation.route import RouterAnswer, route
from thinkhow.facilitation.types import (
    Decision,
    DeepProposed,
    DeepStarted,
    FacilitationContext,
    FacilitatorUpdate,
    ReplyDelta,
    ResearchEvent,
    Rev,
    RoutingEvent,
    current_card,
)
from thinkhow.knowledge import Card, CurrentKnowledge
from thinkhow.platform import llm as model
from thinkhow.platform import trace
from thinkhow.platform.research import Researcher

LeadItem = ReplyDelta | FacilitatorUpdate | ResearchEvent | DeepProposed
Item = ReplyDelta | FacilitatorUpdate | RoutingEvent | ResearchEvent | DeepProposed | DeepStarted
Lead = Callable[[FacilitationContext, CurrentKnowledge, model.Llm], Iterator[LeadItem]]
DONE_WHY = "картку пройдено"
NOT_FIT_WHY = "картка не підходить"


def converse(
    ctx: FacilitationContext,
    knowledge: CurrentKnowledge,
    llm: model.Llm,
    lead: Lead,
    researcher: Researcher | None = None,
) -> Iterator[Item]:
    """Flow: a deep research waiting for consent → its answer; otherwise the conversation
    (deep-research-confirm-first, deep-research-agent): «yes» starts the shown plan in Google, a change has
    the agent refine it, «no» and anything else go on talking."""
    pending = ctx.pending_deep
    if pending is None or researcher is None:  # no agent: a proposal left waiting is plain talk (Q10)
        yield from _converse(replace(ctx, pending_deep=None), knowledge, llm, lead, researcher)
        return
    rev = knowledge.rev_pair()
    choice = consent(ctx, llm, rev)
    if choice == "yes":
        yield from deep_agreed(pending, ctx, researcher)
    elif choice == "change":
        changed = list(deep_changed(pending, ctx, llm, researcher, rev))
        yield from changed
        if not changed:  # the agent unavailable: the proposal goes, the conversation goes on (Q16)
            yield from _converse(replace(ctx, pending_deep=None), knowledge, llm, lead, researcher)
    else:
        off = replace(ctx, pending_deep=None, deep_off=choice == "no")
        yield from _converse(off, knowledge, llm, lead, researcher)


def _converse(
    ctx: FacilitationContext,
    knowledge: CurrentKnowledge,
    llm: model.Llm,
    lead: Lead,
    researcher: Researcher | None = None,
) -> Iterator[Item]:
    """Flow: route when no card is chosen → the chosen card's lead → the end of the card before the update."""
    routing = ctx.routing or ()
    card_id = current_card(routing)
    if card_id is None or card_id not in knowledge.cards:
        with trace.span("route"):
            answer = route(ctx, knowledge, llm)
            decision = _decision(answer, ctx.turn_no, knowledge)
            trace.annotate(**_decision_attributes(decision))
        yield RoutingEvent(decision)
        question = None if ctx.deep_off else answer.deep_question
        if answer.action == "answer" and question is not None and researcher is not None:
            offered = list(deep_offer(question, ctx, llm, knowledge.rev_pair(), researcher))
            if offered:  # the agent unavailable → the fact answered at once (Q16)
                yield from offered
                return
        if answer.action == "answer":
            yield from answer_fact(ctx, knowledge, llm)
            return
        if answer.action != "choose":
            yield from _router_reply(answer)
            return
        routing = (*routing, decision)
        card_id = str(answer.card_id)
        ctx = replace(ctx, problem_map=ctx.problem_map.model_copy(update={"phase_id": None}))
    yield from _lead_card(replace(ctx, card_id=card_id, routing=routing), knowledge, llm, lead)


def _lead_card(
    ctx: FacilitationContext, knowledge: CurrentKnowledge, llm: model.Llm, lead: Lead
) -> Iterator[Item]:
    """The card's stream with its update held back, so the end of the card comes before it."""
    update: FacilitatorUpdate | None = None
    for item in lead(ctx, knowledge, llm):
        if isinstance(item, FacilitatorUpdate):
            update = item
            break
        yield item
    if update is None:
        return
    end = _end(knowledge.cards[ctx.card_id], update)
    if end is not None:
        why = DONE_WHY if end == "done" else NOT_FIT_WHY
        yield RoutingEvent(_end_decision(ctx, knowledge, end, why))
    yield update


def _end(card: Card, update: FacilitatorUpdate) -> str | None:
    if update.current_phase_id is None:
        return "not_fit"
    if update.current_phase_id == card.facilitator.phases[-1].id and update.phase_exit_met:
        return "done"
    return None


def _router_reply(answer: RouterAnswer) -> Iterator[ReplyDelta | FacilitatorUpdate]:
    text = str(answer.reply)
    yield ReplyDelta(text)
    yield FacilitatorUpdate(reply=text, current_phase_id=None, phase_exit_met=False, map_updates=[])


def _decision(answer: RouterAnswer, turn: int, knowledge: CurrentKnowledge) -> Decision:
    return Decision(
        turn=turn,
        rev=_rev(knowledge),
        kind=answer.action,
        profile=answer.profile,
        candidates=list(answer.candidates),
        card_id=answer.card_id if answer.action == "choose" else None,
        end=None,
        why=answer.why,
    )


def _end_decision(ctx: FacilitationContext, knowledge: CurrentKnowledge, end: str, why: str) -> Decision:
    return Decision.model_validate(
        {
            "turn": ctx.turn_no,
            "rev": _rev(knowledge).model_dump(),
            "kind": "end",
            "profile": None,
            "candidates": [],
            "card_id": ctx.card_id,
            "end": end,
            "why": why,
        }
    )


def _decision_attributes(decision: Decision) -> dict[str, trace.Attribute]:
    """The decision on the span `route` (answer-trace Goal 2); a null card or no candidates leave no label."""
    return {
        "thinkhow.decision.kind": decision.kind,
        "thinkhow.decision.card_id": decision.card_id,
        "thinkhow.decision.candidates": [c.card_id for c in decision.candidates],
    }


def _rev(knowledge: CurrentKnowledge) -> Rev:
    return Rev(rev=knowledge.rev, n=knowledge.n)
