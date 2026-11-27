"""Helpers for the deep-research-confirm-first contract tests, rewritten to the deep-research-agent contract
(supersede; slice tester; from the contracts, not the code).

The consent cycle of deep-research-confirm-first stands (yes / change / no / other, «Згода»,
deep_pending.json between answers, S6); what a proposal is and what «yes» does follow deep-research-agent: the
plan is the agent's
text (`Researcher.plan`), the proposal's sentences come from the «Вступ» call (`DeepIntro`), and «yes» starts
the agent (`Researcher.start`) and answers with the `started` line.

The sealed helpers of research-quick (`rq_fakes`), fact-answer (`fa_fakes`) and deep-research-agent
(`dra_fakes`: the model double `DraLlm`, the `Researcher` double `FakeResearcher`, `intro_raw`, `consent_raw`,
`router_deep`, `card_raw`, `Stream`) are reused as they are: their folders are put on `sys.path`.
Scenario values are written by hand: the research question, three agent plans, the proposals' texts as the
contract builds them (written out, not computed).
"""

from __future__ import annotations

import importlib
import json
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
for sibling in ("research_quick", "fact_answer", "deep_research_agent"):
    _path = str(HERE.parent / sibling)
    if _path not in sys.path:
        sys.path.insert(0, _path)

from thinkhow.facilitation import respond  # noqa: E402
from thinkhow.facilitation import types as ft  # noqa: E402
from thinkhow.facilitation.types import (  # noqa: E402
    FacilitationContext,
    FacilitatorUpdate,
    MapItem,
    MapUpdate,
    PendingDeep,
    ProblemMap,
    ReplyDelta,
    Turn,
)
from thinkhow.platform import llm as pl  # noqa: E402
from thinkhow.platform.research import Planned  # noqa: E402
from thinkhow.platform.storage import LocalStorage  # noqa: E402
from thinkhow.workspace import Delta, TopicRef, open_topic, reply, retry  # noqa: E402
from thinkhow.workspace.model import ReplyEvent  # noqa: E402

fa: Any = importlib.import_module("fa_fakes")  # the sealed fact-answer helpers
rq: Any = importlib.import_module("rq_fakes")  # the sealed research-quick helpers
dra: Any = importlib.import_module("dra_fakes")  # the sealed deep-research-agent helpers

DcLlm: Any = dra.DraLlm
FakeResearcher: Any = dra.FakeResearcher
Stream: Any = dra.Stream
intro_raw: Any = dra.intro_raw
consent_raw: Any = dra.consent_raw
card_raw: Any = dra.card_raw

__all__ = ["Planned", "dra", "fa", "ft", "rq"]


def api(owner: Any, name: str) -> Any:
    """A name of the contract's Seam (of a module or a value), looked up when the test runs."""
    return getattr(owner, name)


def flat(text: str) -> str:
    return " ".join(text.split())


# --- texts fixed elsewhere, word for word ---------------------------------------------------------------

FIRST_REPLY_LINE = (
    "[Стан] Перша відповідь у темі: перед питанням одним реченням скажи, що будь-коли можна спитати "
    "твою думку («що б ти обрав?») або попросити інший спосіб."
)
QUESTION_HEAD = "\n\n[Питання дослідження]\n"

# --- a deep scenario, by hand ---------------------------------------------------------------------------

DQ = "Як компанії Mittelstand купують консалтинг і де швидше перші гроші?"
INTRO_A = "Ось план, який склав агент дослідження. Запускати чи щось змінити?"
INTRO_B = "Ось оновлений план агента: без цін, з конкурентами. Запускати?"
INTRO_C = "Ось план агента про чотири боки ринку. Запускати чи змінити?"
STARTED = "Дослідження запущено — можна писати далі; звіт з'явиться тут, щойно буде готовий."
FAILED = "Не вдалося запустити дослідження; можна попросити пізніше."

PLAN_A = (
    "(1) Знайти, як Mittelstand обирає консультантів.\n(2) Знайти ціни проєктів.\n"
    "(3) Знайти, де консультанти беруть перших клієнтів у Саксонії."
)
PLAN_B = "(1) Знайти головних конкурентів.\n(2) Знайти консалтингові фірми Саксонії."
PLAN_C = (
    "(1) Знайти програми IHK.\n(2) Знайти строки оплати.\n(3) Знайти, чим виграють перших клієнтів.\n"
    "(4) Знайти, скільки консультантів працюють самі."
)
ID_A, ID_B, ID_C = "v1_plan_A", "v1_plan_B", "v1_plan_C"
RESEARCH_1 = "v1_research_1"

# proposal_text = intro + "\n\n" + question + "\n" + plan — written out by hand
PROPOSAL_A = (
    "Ось план, який склав агент дослідження. Запускати чи щось змінити?\n\n"
    "Як компанії Mittelstand купують консалтинг і де швидше перші гроші?\n"
    "(1) Знайти, як Mittelstand обирає консультантів.\n(2) Знайти ціни проєктів.\n"
    "(3) Знайти, де консультанти беруть перших клієнтів у Саксонії."
)
PROPOSAL_B = (
    "Ось оновлений план агента: без цін, з конкурентами. Запускати?\n\n"
    "Як компанії Mittelstand купують консалтинг і де швидше перші гроші?\n"
    "(1) Знайти головних конкурентів.\n(2) Знайти консалтингові фірми Саксонії."
)
PROPOSAL_C = (
    "Ось план агента про чотири боки ринку. Запускати чи змінити?\n\n"
    "Як компанії Mittelstand купують консалтинг і де швидше перші гроші?\n"
    "(1) Знайти програми IHK.\n(2) Знайти строки оплати.\n(3) Знайти, чим виграють перших клієнтів.\n"
    "(4) Знайти, скільки консультантів працюють самі."
)

INTRO_RAW_A = intro_raw(INTRO_A, STARTED, FAILED)
INTRO_RAW_B = intro_raw(INTRO_B, STARTED, FAILED)
INTRO_RAW_C = intro_raw(INTRO_C, STARTED, FAILED)


def pending(
    plan_id: str = ID_A,
    plan: str = PLAN_A,
    intro: str = INTRO_A,
    question: str = DQ,
    deepest: bool = False,
) -> PendingDeep:
    return PendingDeep(
        question=question,
        intro=intro,
        plan=plan,
        plan_id=plan_id,
        deepest=deepest,
        started=STARTED,
        failed=FAILED,
    )


PENDING_A = pending()
PENDING_B = pending(ID_B, PLAN_B, INTRO_B)
PENDING_C = pending(ID_C, PLAN_C, INTRO_C)

CHANGE = "Не треба про ціни, додай, хто конкуренти."

CARD_REPLY = "Звучить як питання ринку — його можна дослідити глибше, якщо захочете."
CARD_PLAIN = "Добре, тоді далі без дослідження. Що для вас тут найважливіше?"
ASK_REPLY = "Про що саме ви хочете поговорити далі?"
REV = pl.KnowledgeRev(rev=3, n=7)


def router_deep(question: str = DQ) -> str:
    raw: str = dra.router_deep(question)
    return raw


def router_ask(text: str = ASK_REPLY) -> str:
    raw: str = fa.router_raw("ask", reply=text, why="людина говорить про інше")
    return raw


def planned(*plans: tuple[str, str]) -> Any:
    """A `Researcher` double whose `plan` gives these (id, text) in order; nothing else is planned."""
    return FakeResearcher(plans=[Planned(i, t) for i, t in plans])


def starting(*ids: str) -> Any:
    """A `Researcher` double whose `start` gives these ids in order; `plan` is not planned."""
    return FakeResearcher(starts=list(ids))


# --- contexts for the unit tests ----------------------------------------------------------------------

HISTORY = [
    Turn(role="user", text="Хочу продавати консалтинг у Німеччині."),
    Turn(role="model", text="Кому саме ви хочете продавати?"),
]
GOAL = MapItem(id="i1", type="goal", text="продавати консалтинг", turn="t1")


def context(
    text: str = "Досліди, будь ласка, глибоко.",
    history: Sequence[Turn] = HISTORY,
    phase: str | None = "a_two",
    turn_no: int = 3,
    **extra: Any,
) -> FacilitationContext:
    cls: Any = FacilitationContext
    made: FacilitationContext = cls(
        card_id="alpha",
        history=list(history),
        problem_map=ProblemMap(items=[GOAL], phase_id=phase, last_turn=turn_no - 1),
        turn_no=turn_no,
        text=text,
        language=None,
        routing=(),
        **extra,
    )
    return made


# --- the workspace side ------------------------------------------------------------------------------------

T0: datetime = rq.T0
DAY = timedelta(hours=25)


def store_at(tmp_path: Path) -> LocalStorage:
    """A new storage object on the same folder: what one answer left, the next reads from disk."""
    return LocalStorage(tmp_path)


def new_topic(tmp_path: Path, card: str | None = None) -> TopicRef:
    store = store_at(tmp_path)
    ref: TopicRef = rq.topic(store)
    if card is not None:
        rq.put_routing(store, ref, [rq.d_choose(1, card)])
    return ref


def fac(llm: Any, researcher: Any) -> Any:
    return partial(respond, knowledge=rq.knowledge(), llm=llm, researcher=researcher)


def say(
    tmp_path: Path, facilitate: Any, ref: TopicRef, text: str, at: datetime = T0, question: Any = None
) -> tuple[list[ReplyEvent], str]:
    got = list(reply(store_at(tmp_path), facilitate, rq.ALICE, ref, text, at, question=question))
    return got, "".join(e.text for e in got if isinstance(e, Delta))


def again(tmp_path: Path, facilitate: Any, ref: TopicRef, at: datetime = T0) -> tuple[list[ReplyEvent], str]:
    got = list(retry(store_at(tmp_path), facilitate, rq.ALICE, ref, at))
    return got, "".join(e.text for e in got if isinstance(e, Delta))


def recorded(tmp_path: Path, ref: TopicRef, at: datetime = T0) -> str:
    return open_topic(store_at(tmp_path), rq.ALICE, ref, at).sessions[-1].turns[-1].text


def raw_file(tmp_path: Path, ref: TopicRef, name: str) -> bytes | None:
    return store_at(tmp_path).read("users", rq.topic_path(ref, name))


def pending_file(tmp_path: Path, ref: TopicRef) -> tuple[int, PendingDeep] | None:
    """deep_pending.json as (turn, the PendingDeep it holds), or None when there is no file."""
    data = raw_file(tmp_path, ref, "deep_pending.json")
    if data is None:
        return None
    doc = json.loads(data)
    return doc["turn"], PendingDeep.model_validate(doc["pending"])


def running_ids(tmp_path: Path, ref: TopicRef) -> list[str] | None:
    data = raw_file(tmp_path, ref, "deep_running.json")
    if data is None:
        return None
    return [r["id"] for r in json.loads(data)["researches"]]


def put_pending_raw(tmp_path: Path, ref: TopicRef, data: bytes) -> None:
    store_at(tmp_path).write("users", rq.topic_path(ref, "deep_pending.json"), data, "application/json")


def routing_raw(tmp_path: Path, ref: TopicRef) -> bytes | None:
    return raw_file(tmp_path, ref, "routing.json")


def propose_on_router(
    tmp_path: Path,
    ref: TopicRef,
    intro: str = INTRO_RAW_A,
    plan: tuple[str, str] = (ID_A, PLAN_A),
    at: datetime = T0,
) -> tuple[Any, Any]:
    """One answer: the router decides to research deep, the system shows the agent's plan for consent."""
    llm = DcLlm(router=[router_deep()], intros=[intro])
    researcher = planned(plan)
    got, _ = say(tmp_path, fac(llm, researcher), ref, "Досліди глибоко, як Mittelstand купує консалтинг.", at)
    assert type(got[-1]).__name__ == "Answered", got[-1]
    return llm, researcher


def propose_under_card(tmp_path: Path, ref: TopicRef) -> tuple[Any, Any]:
    llm = DcLlm(streams=[Stream([CARD_REPLY], card_raw(CARD_REPLY, "a_one", DQ))], intros=[INTRO_RAW_A])
    researcher = planned((ID_A, PLAN_A))
    got, _ = say(tmp_path, fac(llm, researcher), ref, "Хочу продавати консалтинг. Досліди ринок глибоко.")
    assert type(got[-1]).__name__ == "Answered", got[-1]
    return llm, researcher


def agree_llm(**kwargs: Any) -> Any:
    """«так»: the consent call says yes; nothing else of the model is planned."""
    return DcLlm(consents=[consent_raw("yes")], **kwargs)


STEP = "Поговорити з трьома клієнтами"


def Q(arg: str) -> str:
    """The injected `Question` of step-results."""
    return "Минулого разу ви обрали крок «" + arg + "». Як він вийшов?"


@dataclass
class Scripted:
    """A `Facilitate` double: every call takes the next script; an exception in it is raised."""

    scripts: list[list[Any]]
    contexts: list[FacilitationContext] = field(default_factory=list)

    def __call__(self, ctx: FacilitationContext) -> Iterator[Any]:
        self.contexts.append(ctx)
        if not self.scripts:
            raise AssertionError("facilitate was called more times than the scenario planned")
        return self._run(self.scripts.pop(0))

    def _run(self, script: list[Any]) -> Iterator[Any]:
        for step in script:
            if isinstance(step, BaseException):
                raise step
            yield step


class Down(Exception):
    """The model failed inside the answer: workspace answers it with Failed."""


def plain(text: str, updates: Sequence[MapUpdate] = ()) -> list[Any]:
    return [
        ReplyDelta(text=text),
        FacilitatorUpdate(reply=text, current_phase_id=None, phase_exit_met=False, map_updates=list(updates)),
    ]


def chosen_step(turn: int) -> MapUpdate:
    return MapUpdate(op="add", id="s1", type="chosen_step", text=STEP, turn=f"t{turn}")
