"""The values facilitation exchanges with workspace and web (M3 A1). Plain values only:
this module imports neither thinkhow.knowledge nor thinkhow.platform (skel-facilitation Q6)."""

import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

ItemType = Literal[
    "goal",
    "plan",
    "option_considered",
    "assumption",
    "missing",
    "blind_spot",
    "emotion",
    "change_mind",
    "threat",
    "mitigation",
    "tripwire",
    "chosen_step",
    "router_note",
    "fact",
]


@dataclass(frozen=True)
class Turn:
    role: Literal["user", "model"]
    text: str


@dataclass(frozen=True)
class ReplyDelta:
    text: str


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MapItem(_Frozen):
    id: str
    type: ItemType
    text: str
    turn: str


class ProblemMap(_Frozen):
    items: list[MapItem] = []
    phase_id: str | None = None
    last_turn: int = 0


class MapUpdate(_Frozen):
    op: Literal["add", "update", "remove"]
    id: str
    type: ItemType
    text: str
    turn: str


class FacilitatorUpdate(_Frozen):
    # streamed: the first chunk measured 3.3–93.7 s, a whole stream up to 119.3 s; a hung one waited 300 s
    llm_timeout_s: ClassVar[float] = 180.0  # task 752
    reply: str = Field(min_length=1)
    current_phase_id: str | None
    phase_exit_met: bool
    map_updates: list[MapUpdate]


class FactAnswer(_Frozen):
    """A fact answered at once (the router's «answer»): the reply first, the map's changes."""

    llm_timeout_s: ClassVar[float] = 180.0  # streamed like FacilitatorUpdate (task 752)

    reply: str = Field(min_length=1)
    map_updates: list[MapUpdate]


class FactUpdate(_Frozen):
    """The update-only retry of a fact answer: the map's changes alone."""

    map_updates: list[MapUpdate]


class DeepIntro(_Frozen):
    """Our own call beside the agent's plan (deep-research-agent Q4): the sentence to the person, the line
    shown once the research started, the sentence if it could not start, whether the person asked for the
    deepest research; on a change, the research question rewritten."""

    llm_timeout_s: ClassVar[float] = 60.0

    intro: str = Field(min_length=1)
    started: str = Field(min_length=1)
    failed: str = Field(min_length=1)
    deepest: bool
    question: str | None = None


class PendingDeep(_Frozen):
    """A deep research shown to the person and waiting for their consent: the research question, the sentence
    to them, the agent's plan and its interaction id, whether the deepest agent runs it, the line shown once
    it started and the sentence if it could not (deep-research-agent)."""

    question: str = Field(min_length=1)
    intro: str = Field(min_length=1)
    plan: str = Field(min_length=1)
    plan_id: str = Field(min_length=1)
    deepest: bool = False
    started: str = Field(min_length=1)
    failed: str = Field(min_length=1)


class DeepConsent(_Frozen):
    """What the person answered to a shown proposal of deep research."""

    llm_timeout_s: ClassVar[float] = 60.0  # measured 2.6–9.7 s (task 752)

    answer: Literal["yes", "change", "no", "other"]


@dataclass(frozen=True)
class DeepProposed:
    """This answer leaves a proposal of deep research waiting for the person's consent."""

    pending: PendingDeep


@dataclass(frozen=True)
class DeepStarted:
    """This answer started a deep research in Google: workspace records its id (deep-research-agent Q17)."""

    research_id: str
    question: str
    deepest: bool


class Profile(_Frozen):
    """The problem profile: the 8 dimensions of M1 (no «crisis» state — N3)."""

    intent: Literal[
        "understand_situation",
        "find_cause",
        "choose_between_options",
        "generate_ideas",
        "plan_execution",
        "stress_test",
        "predict_consequences",
        "reflect_on_experience",
        "overcome_block",
        "resolve_dilemma",
        "unclear",
    ]
    structuredness: Literal["well_structured", "moderately_structured", "ill_structured", "wicked", "unclear"]
    reversibility: Literal["one_way_door", "two_way_door", "unclear"]
    stakes: Literal["high", "medium", "low", "unclear"]
    data: Literal["data_rich", "qualitative_only", "data_poor_speculative", "unclear"]
    options: Literal[
        "none_exist", "single_ultimatum", "binary_dilemma", "multiple_clear", "too_many_unfiltered", "unclear"
    ]
    emotion: Literal[
        "neutral_analytical",
        "ambivalent",
        "anxious",
        "overwhelmed_fatigued",
        "overconfident_attached",
        "unclear",
    ]
    social: Literal["individual_personal", "interpersonal_dyad", "product_or_team", "unclear"]


class Candidate(_Frozen):
    card_id: str
    why: str = Field(min_length=1)


class Rev(_Frozen):
    rev: int
    n: int


class Decision(_Frozen):
    """One decision of the router in routing.json; `turn` is the person's turn it answered."""

    turn: int
    rev: Rev
    kind: Literal["offer", "ask", "choose", "end", "answer"]
    profile: Profile | None
    candidates: list[Candidate]
    card_id: str | None
    end: Literal["done", "not_fit"] | None
    why: str
    # The answer's trace (answer-trace Goal 3); written only when set: an older decision stays byte for byte.
    trace_id: str | None = Field(default=None, exclude_if=lambda value: value is None)


@dataclass(frozen=True)
class RoutingEvent:
    decision: Decision


@dataclass(frozen=True)
class Source:
    title: str
    url: str


@dataclass(frozen=True)
class ResearchEvent:
    """What a search behind one answer found; workspace writes it into research.json (A7)."""

    depth: Literal["quick", "deep"]
    queries: tuple[str, ...]
    sources: tuple[Source, ...]
    suggestions_html: str | None
    question: str | None = None
    report: str | None = None


@dataclass(frozen=True)
class DeepRunning:
    pass


@dataclass(frozen=True)
class DeepReady:
    text: str
    sources: tuple[Source, ...]


@dataclass(frozen=True)
class DeepBroken:
    reason: str


Collect = Callable[[str], DeepRunning | DeepReady | DeepBroken]

# A Markdown link `[title](http…)`: what the page shows as a link and what a deep report's sources are.
LINK = re.compile(r"\[([^\[\]]+)\]\((https?://[^\s()\"<>]+)\)")


def clean_question(question: str | None) -> str | None:
    """A deep question trimmed; an empty or blank one is none (research-deep)."""
    text = (question or "").strip()
    return text or None


def current_card(routing: Sequence[Decision]) -> str | None:
    """The card of the last decision when it is a `choose`; otherwise none (the router is next)."""
    if routing and routing[-1].kind == "choose":
        return routing[-1].card_id
    return None


@dataclass(frozen=True)
class FacilitationContext:
    card_id: str
    history: list[Turn]
    problem_map: ProblemMap
    turn_no: int
    text: str
    language: str | None = None
    routing: tuple[Decision, ...] | None = field(default=None, compare=False)
    spoken: bool = False
    pending_deep: PendingDeep | None = None
    deep_off: bool = False


Facilitate = Callable[
    [FacilitationContext],
    Iterator[ReplyDelta | FacilitatorUpdate | RoutingEvent | ResearchEvent | DeepProposed | DeepStarted],
]


class FacilitationError(Exception):
    """The model answered, but its update stayed invalid after the one retry of the update."""


class StepOutcome(_Frozen):
    """What `recognize` found in the person's answer."""

    llm_timeout_s: ClassVar[float] = 60.0  # measured 2.6–4.5 s (task 752)

    answered: bool
    outcome: Literal["worked", "not_worked", "unexpected"] | None
    clearer: Literal["yes", "partly", "no"] | None
    said: str


def document_turn(name: str, text: str) -> str:
    """A document the person gave the topic, as the model reads that turn (task 311): its name, its text
    between a begin and an end line, then the ask — first what it shows for the topic, then one question."""
    return (
        f"[Людина дала темі документ «{name}»]\n"
        f"--- початок документа «{name}» ---\n{text}\n--- кінець документа «{name}» ---\n"
        "Спершу скажи, що конкретно з цього документа бачиш щодо цієї теми (з нього, не загальні слова), "
        "потім одне питання. Вирішує людина."
    )
