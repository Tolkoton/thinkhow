"""Helpers for the research-deep contract tests (slice tester; built from the contract, not the code).

Rewritten by the supersede of deep-research-agent: the deep cycle (plan of sub-questions → searches → report →
facts) is gone, so are its schemas (`DeepPlan`, `DeepReport`), its scenario and its texts («План», «Пошук»,
«Звіт» of `deep.md`). What research-deep still holds — the router's `deep_question`, the sentences of
`router.md`, `research.md` and `deep_field.md`, the proposal after the card's answer, `research.json` keeping
its earlier entries — now goes through the agent: the proposal is `intro + "\\n\\n" + question + "\\n" + plan`
of the agent's plan, «yes» starts the research, and the report comes through `deliver_research`.

The sealed helpers of research-quick (`rq_fakes`) and of fact-answer (`fa_fakes`) are reused as they are:
their folders are put on `sys.path`.

- DeepLlm: a fake `platform.llm.Llm`. `generate_json` answers by the schema it was given: `RouterAnswer`
  from `router`, `DeepIntro` from `intros`, `DeepConsent` from `consents`, any other (a retry of an
  update) from `updates`; each planned raw JSON is validated by that schema. `stream_json` yields the
  planned deltas, then `Done(raw, usage, found)`. `search_text` is kept (the contract keeps it) and answers
  by the prompt from `searches`. Every call is recorded (thread-safe).
- AgentDouble: a `Researcher` double: `plan` gives the planned `Planned` values in turn, `start` the planned
  ids in turn, `state` is not part of these scenarios; every call is recorded.
"""

from __future__ import annotations

import importlib
import json
import sys
import threading
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

__all__ = ["fa", "rq"]  # the sibling helpers, re-exported; every name defined here is exported as well

HERE = Path(__file__).resolve().parent
for sibling in ("research_quick", "fact_answer"):
    path = str(HERE.parent / sibling)
    if path not in sys.path:
        sys.path.insert(0, path)

fa: Any = importlib.import_module("fa_fakes")  # re-exported: the tests import the sibling helpers from here
rq: Any = importlib.import_module("rq_fakes")
from pydantic import BaseModel  # noqa: E402

from thinkhow.facilitation.route import RouterAnswer  # noqa: E402
from thinkhow.facilitation.types import DeepConsent, DeepIntro, PendingDeep, Source  # noqa: E402
from thinkhow.platform import llm as pl  # noqa: E402
from thinkhow.platform.research import Planned  # noqa: E402

# --- the texts of the contract, word for word (unchanged by deep-research-agent) ------------------------

RESEARCH_SENTENCE = (
    "Коли питання багатогранне (ринок, кілька шляхів, порівняння) і швидкого пошуку замало, скажи одним "
    "реченням, що це можна дослідити глибше, якщо людина захоче; згоди не питай — що саме шукати, "
    "покаже система."
)
DEEP_FIELD_HEAD = "# Глибоке дослідження"
DEEP_FIELD_BODY = (
    "Коли людина сама просить дослідити глибоко або погоджується на глибше дослідження, про яке щойно "
    "сказано, — постав питання дослідження в deep_question (одне речення: що саме з'ясувати), "
    "а в reply не кажи, що починаєш, і не питай згоди: система сама допише, що саме досліджуватиме, "
    "і спитає людину. Інакше deep_question — null."
)
ROUTER_DEEP_SENTENCE = (
    'Так само "answer" — коли людина погоджується на глибоке дослідження, яке щойно запропоновано, або сама '
    "просить дослідити глибоко, а картки не обрано: тоді deep_question — одне речення, що саме з'ясувати."
)
QUESTION_HEAD = "[Питання дослідження]"


def flat(text: str) -> str:
    """The text with every run of whitespace made one space (the line breaks of a wrapped paragraph)."""
    return " ".join(text.split())


# --- a deep scenario, by hand --------------------------------------------------------------------------

DQ = "Як компанії Mittelstand купують консалтинг і де швидше перші гроші?"
INTRO = "Ось план, який склав агент дослідження. Запускати чи щось змінити?"
STARTED = "Дослідження запущено — можна писати далі; звіт з'явиться тут, щойно буде готовий."
FAILED = "Не вдалося запустити дослідження; можна попросити пізніше."
PLAN_ID = "v1_plan_rdp"
PLAN = (
    "(1) Знайти, як Mittelstand обирає консультантів.\n"
    "(2) Знайти ціни проєктів консалтингу.\n"
    "(3) Знайти, де консультанти знаходять перших клієнтів у Саксонії."
)
RESEARCH_ID = "v1_research_rdp"

# the proposal shown for it: intro, a blank line, the question, a line break, the agent's plan
PROPOSAL = (
    "Ось план, який склав агент дослідження. Запускати чи щось змінити?\n\n"
    "Як компанії Mittelstand купують консалтинг і де швидше перші гроші?\n"
    "(1) Знайти, як Mittelstand обирає консультантів.\n"
    "(2) Знайти ціни проєктів консалтингу.\n"
    "(3) Знайти, де консультанти знаходять перших клієнтів у Саксонії."
)

REPORT = (
    "# Як Mittelstand купує консалтинг\n\n"
    "62% фірм беруть консультанта за рекомендацією [Mittelstand Studie](https://a.example/mittelstand); "
    "проєкт коштує 8–25 тис. євро [Beratermarkt](https://b.example/markt)."
)
REPORT_SOURCES = (
    Source("Mittelstand Studie", "https://a.example/mittelstand"),
    Source("Beratermarkt", "https://b.example/markt"),
)
REPORT_SOURCES_JSON = [
    {"title": "Mittelstand Studie", "url": "https://a.example/mittelstand"},
    {"title": "Beratermarkt", "url": "https://b.example/markt"},
]
BROKEN_TEXT = "ДОСЛІДЖЕННЯ-НЕ-ВДАЛОСЯ: можна попросити ще раз."
EXPIRED_TEXT = "ДОСЛІДЖЕННЯ-ЗАСТАРІЛО: Google його вже не тримає."


def intro_raw(
    intro: str = INTRO,
    started: str = STARTED,
    failed: str = FAILED,
    deepest: bool = False,
    question: str | None = None,
) -> str:
    return json.dumps(
        {"intro": intro, "started": started, "failed": failed, "deepest": deepest, "question": question},
        ensure_ascii=False,
    )


def pending(question: str = DQ) -> PendingDeep:
    """The proposal of the scenario, as `propose` gives it from `intro_raw()` and the agent's plan."""
    return PendingDeep(
        question=question,
        intro=INTRO,
        plan=PLAN,
        plan_id=PLAN_ID,
        deepest=False,
        started=STARTED,
        failed=FAILED,
    )


def consent_raw(answer: str = "yes") -> str:
    return json.dumps({"answer": answer})


def fact_update(fid: str, text: str, turn: str) -> dict[str, Any]:
    return {"op": "add", "id": fid, "type": "fact", "text": text, "turn": turn}


# --- facilitator answers under the router (raw JSON) -------------------------------------------------

_OMIT = object()


def card_answer(
    reply: str,
    phase: str | None = "a_one",
    exit_met: bool = False,
    updates: Sequence[dict[str, Any]] = (),
    deep_question: Any = _OMIT,
) -> str:
    doc: dict[str, Any] = {
        "reply": reply,
        "current_phase_id": phase,
        "phase_exit_met": exit_met,
        "map_updates": list(updates),
    }
    if deep_question is not _OMIT:
        doc["deep_question"] = deep_question
    return json.dumps(doc, ensure_ascii=False)


def card_update(phase: str | None = "a_one", deep_question: Any = _OMIT) -> str:
    doc: dict[str, Any] = {"current_phase_id": phase, "phase_exit_met": False, "map_updates": []}
    if deep_question is not _OMIT:
        doc["deep_question"] = deep_question
    return json.dumps(doc, ensure_ascii=False)


def with_deep_question(raw: str, deep_question: Any) -> str:
    doc = json.loads(raw)
    doc["deep_question"] = deep_question
    return json.dumps(doc, ensure_ascii=False)


# --- the agent double -----------------------------------------------------------------------------------


@dataclass
class AgentDouble:
    plans: list[Planned] = field(default_factory=list)
    starts: list[str] = field(default_factory=list)
    calls: list[tuple[str, tuple[Any, ...]]] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def of(self, name: str) -> list[tuple[Any, ...]]:
        with self.lock:
            return [args for n, args in self.calls if n == name]

    def plan(self, brief: str, previous: str | None) -> Planned:
        with self.lock:
            self.calls.append(("plan", (brief, previous)))
            if not self.plans:
                raise AssertionError("plan was called more times than the scenario planned")
            return self.plans.pop(0)

    def start(self, plan_id: str, plan: str, brief: str, deepest: bool) -> str:
        with self.lock:
            self.calls.append(("start", (plan_id, plan, brief, deepest)))
            if not self.starts:
                raise AssertionError("start was called more times than the scenario planned")
            return self.starts.pop(0)

    def state(self, research_id: str) -> Any:
        raise AssertionError("state is not part of the research-deep scenarios")


def agent() -> AgentDouble:
    """The agent of the scenario: one plan (`PLAN_ID`, `PLAN`), one research (`RESEARCH_ID`)."""
    return AgentDouble(plans=[Planned(PLAN_ID, PLAN)], starts=[RESEARCH_ID])


# --- the model double -------------------------------------------------------------------------------------

USAGE = pl.Usage(prompt_tokens=10, output_tokens=5, thought_tokens=0)
SearchPlan = tuple[str, pl.Found | None] | BaseException


@dataclass
class Stream:
    deltas: list[str]
    raw: str
    found: pl.Found | None = None


@dataclass
class Call:
    kind: str  # "stream", "router", "intro", "consent", "update", "search"
    system: str
    contents: list[pl.Turn]
    schema: Any
    rev: pl.KnowledgeRev | None
    prompt: str | None = None


@dataclass
class DeepLlm:
    streams: list[Stream | BaseException] = field(default_factory=list)
    router: list[str] = field(default_factory=list)
    intros: list[str] = field(default_factory=list)
    updates: list[str] = field(default_factory=list)
    consents: list[str] = field(default_factory=list)
    searches: Mapping[str, SearchPlan] = field(default_factory=dict)
    calls: list[Call] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def of(self, kind: str) -> list[Call]:
        with self.lock:
            return [c for c in self.calls if c.kind == kind]

    def _record(self, call: Call) -> None:
        with self.lock:
            self.calls.append(call)

    def stream_json(
        self, system: str, contents: Sequence[pl.Turn], schema: type[BaseModel], rev: pl.KnowledgeRev | None
    ) -> Iterator[pl.ReplyDelta | pl.Done]:
        self._record(Call("stream", system, list(contents), schema, rev))
        if not self.streams:
            raise AssertionError("stream_json was called more times than the scenario planned")
        return self._stream(self.streams.pop(0))

    def _stream(self, plan: Stream | BaseException) -> Iterator[pl.ReplyDelta | pl.Done]:
        if isinstance(plan, BaseException):
            raise plan
        for d in plan.deltas:
            yield pl.ReplyDelta(text=d)
        yield pl.Done(plan.raw, USAGE, plan.found)

    def generate_json(
        self, system: str, contents: Sequence[pl.Turn], schema: type[Any], rev: pl.KnowledgeRev | None
    ) -> Any:
        if isinstance(schema, type) and issubclass(schema, RouterAnswer):
            kind, queue = "router", self.router
        elif isinstance(schema, type) and issubclass(schema, DeepIntro):
            kind, queue = "intro", self.intros
        elif isinstance(schema, type) and issubclass(schema, DeepConsent):
            kind, queue = "consent", self.consents
        else:
            kind, queue = "update", self.updates
        self._record(Call(kind, system, list(contents), schema, rev))
        if not queue:
            raise AssertionError(f"generate_json ({kind}) was called more times than the scenario planned")
        return schema.model_validate_json(queue.pop(0))

    def search_text(
        self, system: str, prompt: str, rev: pl.KnowledgeRev | None
    ) -> tuple[str, pl.Found | None]:
        self._record(Call("search", system, [], None, rev, prompt))
        if prompt not in self.searches:
            raise AssertionError(
                f"search_text was called with a prompt the scenario did not plan: {prompt!r}"
            )
        plan = self.searches[prompt]
        if isinstance(plan, BaseException):
            raise plan
        return plan


def deep_llm(
    streams: Sequence[Stream | BaseException] = (),
    router: Sequence[str] = (),
    intros: Sequence[str] = (),
    updates: Sequence[str] = (),
    consents: Sequence[str] = (),
) -> DeepLlm:
    return DeepLlm(
        streams=list(streams),
        router=list(router),
        intros=list(intros),
        updates=list(updates),
        consents=list(consents),
    )


def full_deep(**kwargs: Any) -> DeepLlm:
    """The model of the scenario with its «Вступ» answer planned (`intro_raw()`)."""
    return deep_llm(intros=[intro_raw()], **kwargs)
