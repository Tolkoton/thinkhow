"""Block test of research-in-conversation held apart: it depends on question Q1 of the hand-in.

The «Inter-slice contracts» line for S3 puts `deep_question` on `FacilitatorUpdate`; the appendix amendment
from planning S3 puts it in the facilitator's schema under the router and in `RouterAnswer`. The test takes
the amendment. Slice tester, mode `block`; from the feature artifact and the public signatures.

Superseded in part by deep-research-confirm-first (task 747): on both paths the reply that decides shows a
proposal and searches nothing; the one cycle runs on the person's «yes».

Superseded in part by deep-research-agent: the proposal is the agent's plan («`propose` … виклик «Вступ» …
і план агента»), «yes» starts the agent (`deep_agreed` → `researcher.start(…)` → `ReplyDelta(started)`),
and the deep entry of `research.json` comes with the report's own model turn through `deliver_research`.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ric_fakes import LATER, deliver, fa, facilitate, last_model_text, rdp, ready_agent, rq, say

from thinkhow.facilitation import respond
from thinkhow.facilitation.route import router_schema
from thinkhow.platform.storage import LocalStorage
from thinkhow.workspace import Answered, Delivery
from thinkhow.workspace.conversation import normalize

PLAIN_REPLY = "Що для вас у цьому найважливіше?"
SOURCES = [
    {"title": "Mittelstand Studie", "url": "https://a.example/mittelstand"},
    {"title": "Beratermarkt", "url": "https://b.example/markt"},
]


def deep_entry(turn: int) -> dict[str, Any]:
    return {
        "turn": turn,
        "depth": "deep",
        "queries": [],
        "sources": SOURCES,
        "suggestions_html": None,
        "question": rdp.DQ,
        "report": rdp.REPORT,
    }


def card_raw(reply: str, updates: Sequence[dict[str, Any]] = (), deep_question: Any = None) -> str:
    if deep_question is None:
        raw: str = rdp.card_answer(reply, "a_one", False, list(updates))
    else:
        raw = rdp.card_answer(reply, "a_one", False, list(updates), deep_question=deep_question)
    return raw


def research(store: LocalStorage, ref: Any) -> list[dict[str, Any]] | None:
    entries: list[dict[str, Any]] | None = rq.read_research(store, ref)
    return entries


# S3 (amended in planning S3: «поле `deep_question` — … в схемі фасилітатора під роутером і в
# `RouterAnswer`»):
# without the router the card's schema has no such field; under it — the field, and the deep research
# follows. deep-research-agent: «`deep_agreed(pending, ctx, researcher)` → `researcher.start(…)` →
# `ReplyDelta(started)`, `DeepStarted(…)`»; «`deliver_research(...)` … `DeepReady` → репліка `model` з номером
# `last_no()+1` … запис у `research.json` (… `depth="deep"`, `queries=[]`, `sources`, `suggestions_html=None`,
# `question`, `report=text`)» — a proposal on both paths, the agent started after «yes», the report
# delivered as the next model turn
def test_deep_question_only_under_the_router_and_the_one_cycle_runs_from_the_card_and_from_answer(
    tmp_path: Path,
) -> None:
    plain = rdp.deep_llm(streams=[rdp.Stream([PLAIN_REPLY], card_raw(PLAIN_REPLY))])
    list(respond(rq.context(routing=None), rq.knowledge(), plain))
    assert "deep_question" not in plain.of("stream")[0].schema.model_fields
    assert "deep_question" in router_schema(fa.knowledge()).model_fields

    # from the card (lead) under the router
    store = LocalStorage(tmp_path / "card")
    ref = rq.topic(store)
    rq.put_routing(store, ref, [rq.d_choose(1, "alpha")])
    llm = rdp.full_deep(
        streams=[rdp.Stream(["Варто дослідити."], card_raw("Варто дослідити.", deep_question=rdp.DQ))],
        consents=[rdp.consent_raw("yes")],
    )
    agent = ready_agent()
    fac = facilitate(llm, researcher=agent)
    got, shown = say(store, fac, ref, "Так, досліди.")
    assert isinstance(got[-1], Answered), got[-1]
    assert "deep_question" in llm.of("stream")[0].schema.model_fields
    assert [c.kind for c in llm.calls] == ["stream", "intro"]
    assert len(agent.of("plan")) == 1 and agent.of("start") == []
    assert shown.endswith(rdp.PROPOSAL)
    assert rq.raw_research(store, ref) is None
    got, shown = say(store, fac, ref, "Так, запускай.")
    assert isinstance(got[-1], Answered) and got[-1].turn_no == 4, got[-1]
    assert [c.kind for c in llm.calls] == ["stream", "intro", "consent"]
    assert shown == rdp.STARTED
    assert [(a[0], a[3]) for a in agent.of("start")] == [(rdp.PLAN_ID, False)]
    assert rq.raw_research(store, ref) is None
    assert deliver(store, agent, ref) == Delivery(False, 1)
    assert last_model_text(store, ref, LATER) == normalize(rdp.REPORT)
    assert research(store, ref) == [deep_entry(5)]
    assert [i for i in rq.read_map(store, ref)["items"] if i["type"] == "fact"] == []

    # from the router's «answer»
    store = LocalStorage(tmp_path / "answer")
    ref = rq.topic(store)
    llm = rdp.full_deep(
        router=[rdp.with_deep_question(fa.answer_raw(), rdp.DQ)], consents=[rdp.consent_raw("yes")]
    )
    agent = ready_agent()
    fac = facilitate(llm, fa.knowledge(), agent)
    got, shown = say(store, fac, ref, "Так, досліди глибоко.")
    assert isinstance(got[-1], Answered), got[-1]
    assert [c.kind for c in llm.calls] == ["router", "intro"]
    assert shown == rdp.PROPOSAL
    assert rq.raw_research(store, ref) is None
    got, shown = say(store, fac, ref, "Так, запускай.")
    assert isinstance(got[-1], Answered) and got[-1].turn_no == 4, got[-1]
    assert [c.kind for c in llm.calls] == ["router", "intro", "consent"]
    assert shown == rdp.STARTED
    assert rq.raw_research(store, ref) is None
    assert deliver(store, agent, ref) == Delivery(False, 1)
    assert last_model_text(store, ref, LATER) == normalize(rdp.REPORT)
    assert research(store, ref) == [deep_entry(5)]
    assert [i for i in rq.read_map(store, ref)["items"] if i["type"] == "fact"] == []
