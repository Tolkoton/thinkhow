"""Contract tests of research-deep through `workspace`: deep research under the card, the whole way (Seam 1,
with `ScriptedLlm`), and on the router's path (Seam 2) (slice tester; from the contract).

Superseded by deep-research-confirm-first: the reply that decides on deep research writes a proposal
(`deep_pending.json`) and searches nothing.
Superseded by deep-research-agent: «yes» starts the agent's research (`deep_running.json`) and answers with
the started line; the report comes later through `deliver_research` as its own model turn and a `depth="deep"`
entry of `research.json` (`queries=[]`, `suggestions_html=None`); no facts go into the map. Seam 3 (every
search failed) is gone with the searches."""

import json
from collections.abc import Sequence
from datetime import timedelta
from functools import partial
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from rdp_fakes import (
    BROKEN_TEXT,
    DQ,
    EXPIRED_TEXT,
    PLAN,
    PLAN_ID,
    PROPOSAL,
    REPORT,
    REPORT_SOURCES,
    REPORT_SOURCES_JSON,
    RESEARCH_ID,
    STARTED,
    AgentDouble,
    card_answer,
    card_update,
    consent_raw,
    fa,
    full_deep,
    intro_raw,
    rq,
    with_deep_question,
)

from thinkhow.facilitation import respond
from thinkhow.facilitation.types import (
    DeepConsent,
    DeepIntro,
    DeepReady,
    FacilitatorUpdate,
    MapUpdate,
    ReplyDelta,
)
from thinkhow.platform import llm as pl
from thinkhow.platform.research import Planned
from thinkhow.platform.storage import LocalStorage
from thinkhow.workspace import Answered, Delivery, Delta, deliver_research, open_topic, reply
from thinkhow.workspace.conversation import normalize

FIRST = "Звучить як питання ринку. Досліджую глибше."
FOUND_1 = pl.Found(("Mittelstand Beratung",), (pl.Source("Перше джерело", "https://q.example/first"),), None)
LINE_1 = "\n\nДжерела: [Перше джерело](https://q.example/first)"
SEED = "Кому саме ви хочете продавати?"
GOAL = {"id": "d5-1", "type": "goal", "text": "продавати консалтинг Mittelstand", "turn": "t1"}
PENDING = "deep_pending.json"
RUNNING = "deep_running.json"
LATER = rq.T0 + timedelta(minutes=10)


def deep_entry(turn: int) -> dict[str, Any]:
    return {
        "turn": turn,
        "depth": "deep",
        "queries": [],
        "sources": REPORT_SOURCES_JSON,
        "suggestions_html": None,
        "question": DQ,
        "report": REPORT,
    }


def say(store: LocalStorage, fac: Any, ref: Any, text: str) -> tuple[list[Any], str]:
    got = list(reply(store, fac, rq.ALICE, ref, text, rq.T0))
    return got, "".join(e.text for e in got if isinstance(e, Delta))


def last(store: LocalStorage, ref: Any, at: Any = rq.T0) -> tuple[int, str, str]:
    turn = open_topic(store, rq.ALICE, ref, at).sessions[-1].turns[-1]
    return turn.no, turn.role, turn.text


def researching(store: LocalStorage, ref: Any) -> list[str] | None:
    data = store.read("users", rq.topic_path(ref, RUNNING))
    return None if data is None else [r["id"] for r in json.loads(data)["researches"]]


class Collect:
    """A `Collect` double: the research of the scenario is ready with the report."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self, research_id: str) -> DeepReady:
        self.calls.append(research_id)
        assert research_id == RESEARCH_ID, research_id
        return DeepReady(REPORT, REPORT_SOURCES)


def deliver(store: LocalStorage, collect: Collect, ref: Any) -> Delivery:
    return deliver_research(store, collect, rq.ALICE, ref, LATER, BROKEN_TEXT, EXPIRED_TEXT)


def scripted() -> pl.ScriptedLlm:
    def script(system: str, contents: Sequence[pl.Turn], schema: type[BaseModel]) -> str:
        fields = schema.model_fields
        if issubclass(schema, DeepIntro):
            return intro_raw()
        if issubclass(schema, DeepConsent):
            return consent_raw("yes")
        if "reply" in fields:
            if "deep_question" in fields:
                return card_answer(FIRST, "b_two", True, [], deep_question=DQ)
            return card_answer(FIRST, "b_two", True, [])
        return card_update("b_two")

    def found_script(system: str, contents: Sequence[pl.Turn], schema: type[BaseModel]) -> pl.Found | None:
        return FOUND_1 if "reply" in schema.model_fields else None

    return pl.ScriptedLlm(script, found_script=found_script)


def the_agent() -> AgentDouble:
    return AgentDouble(plans=[Planned(PLAN_ID, PLAN)], starts=[RESEARCH_ID])


def test_seam1_deep_under_the_card_through_workspace_writes_the_shown_text_research_map_and_the_card_end(
    tmp_path: Path,
) -> None:
    store = LocalStorage(tmp_path)
    ref = rq.topic(store)
    rq.put_routing(store, ref, [rq.d_choose(1, "beta")])
    seed = FacilitatorUpdate(
        reply=SEED,
        current_phase_id="b_one",
        phase_exit_met=False,
        map_updates=[MapUpdate.model_validate({"op": "add", **GOAL})],
    )
    got, _ = say(store, rq.ScenarioFacilitate([[ReplyDelta(SEED), seed]]), ref, "Хочу продавати консалтинг.")
    assert isinstance(got[-1], Answered)
    agent = the_agent()
    fac = partial(respond, knowledge=rq.knowledge(), llm=scripted(), researcher=agent)

    # the reply that decides on deep research: the card's answer, its sources line, then the proposal
    got, shown = say(store, fac, ref, "Досліди це глибоко.")
    assert isinstance(got[-1], Answered), got[-1]
    assert shown.startswith(FIRST + LINE_1) and shown.endswith(PROPOSAL)
    assert shown[len(FIRST + LINE_1) : -len(PROPOSAL)].strip() == ""
    assert last(store, ref) == (4, "model", normalize(shown))
    assert store.read("users", rq.topic_path(ref, PENDING)) is not None
    entries = rq.read_research(store, ref)
    assert entries is not None and [(e["turn"], e["depth"]) for e in entries] == [(4, "quick")]
    quick = entries[0]
    routing = fa.read_routing(store, ref)
    assert routing is not None
    assert (routing[-1].kind, routing[-1].end, routing[-1].card_id) == ("end", "done", "beta")
    assert agent.of("start") == []

    # the person agrees: the agent's research starts over the shown plan, the answer is the started line
    got, shown = say(store, fac, ref, "Так, запускай.")
    assert isinstance(got[-1], Answered), got[-1]
    assert shown == STARTED
    assert last(store, ref) == (6, "model", STARTED)
    ((plan_id, plan, _brief, deepest),) = agent.of("start")
    assert (plan_id, plan, deepest) == (PLAN_ID, PLAN, False)
    assert researching(store, ref) == [RESEARCH_ID]
    assert store.read("users", rq.topic_path(ref, PENDING)) is None
    assert rq.read_research(store, ref) == [quick]

    # the report comes as the next model turn; research.json keeps the quick entry and gains the deep one
    collect = Collect()
    assert deliver(store, collect, ref) == Delivery(False, 1)
    assert collect.calls == [RESEARCH_ID]
    assert last(store, ref, LATER) == (7, "model", REPORT)
    assert rq.read_research(store, ref) == [quick, deep_entry(7)]
    assert quick["sources"] == [{"title": "Перше джерело", "url": "https://q.example/first"}]
    assert rq.read_map(store, ref)["items"] == [GOAL]
    assert researching(store, ref) is None


def test_seam2_deep_on_the_router_path_through_workspace_writes_routing_research_and_the_shown_text(
    tmp_path: Path,
) -> None:
    store = LocalStorage(tmp_path)
    ref = rq.topic(store)
    llm = full_deep(router=[with_deep_question(fa.answer_raw(), DQ)], consents=[consent_raw("yes")])
    agent = the_agent()
    fac = partial(respond, knowledge=fa.knowledge(), llm=llm, researcher=agent)
    got, shown = say(store, fac, ref, "Досліди глибоко.")
    assert isinstance(got[-1], Answered), got[-1]
    assert shown == PROPOSAL
    assert agent.of("start") == []
    assert rq.read_research(store, ref) is None

    got, shown = say(store, fac, ref, "Так.")
    assert isinstance(got[-1], Answered), got[-1]
    assert shown == STARTED
    assert last(store, ref) == (4, "model", STARTED)
    assert fa.ROUTER_REPLY not in shown
    assert llm.of("stream") == []
    routing = fa.read_routing(store, ref)
    assert routing is not None and [(d.kind, d.turn) for d in routing] == [("answer", 1)]
    assert rq.read_research(store, ref) is None
    assert researching(store, ref) == [RESEARCH_ID]

    collect = Collect()
    assert deliver(store, collect, ref) == Delivery(False, 1)
    assert last(store, ref, LATER) == (5, "model", REPORT)
    assert rq.read_research(store, ref) == [deep_entry(5)]
