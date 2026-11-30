"""Deep research by the Gemini Deep Research agent (deep-research-agent, ADR-0007), confirmed first: the
reply that decides on it shows the agent's plan and asks; the person's next turn agrees (the agent starts in
Google and the conversation goes on), changes it (the agent refines its plan) or declines. The report comes
later, through `collect`. Stores nothing: workspace keeps what waits and what runs.
"""

import contextvars
import functools
import re
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from thinkhow.facilitation.language import language_rule, listening_rule
from thinkhow.facilitation.settle import FIRST_REPLY_LINE, frame
from thinkhow.facilitation.types import (
    LINK,
    DeepBroken,
    DeepConsent,
    DeepIntro,
    DeepProposed,
    DeepReady,
    DeepRunning,
    DeepStarted,
    FacilitationContext,
    FacilitationError,
    FacilitatorUpdate,
    PendingDeep,
    ReplyDelta,
    ResearchEvent,
    Source,
    clean_question,
)
from thinkhow.platform import llm as model
from thinkhow.platform import trace
from thinkhow.platform.log import log_event
from thinkhow.platform.research import Broken, Researcher, ResearchUnavailable, Running

QUESTION_HEAD = "\n\n[Питання дослідження]\n"
CHANGE_LINE = (
    "[Стан] Людина змінює попередній план: заповни question — питання дослідження заново, з її правкою."
)
SECTION = re.compile(r"^## (.+)$", re.M)
ROLE = {"user": "Людина", "model": "Фасилітатор"}


def _rules() -> dict[str, str]:
    """The rules of `deep.md`, by their `## ` headings."""
    text = (Path(__file__).with_name("deep.md")).read_text(encoding="utf-8")
    parts = SECTION.split(text)[1:]
    return {name.strip(): body.strip() for name, body in zip(parts[::2], parts[1::2], strict=True)}


RULES = _rules()


def propose(
    question: str,
    ctx: FacilitationContext,
    llm: model.Llm,
    researcher: Researcher,
    rev: model.KnowledgeRev,
    first: bool,
    changed: bool = False,
    previous: PendingDeep | None = None,
) -> PendingDeep:
    """Flow: at once, each in the caller's context — our «Вступ» call (the first-reply line in its frame when
    `first`, the change line when `changed`) and the agent's plan (on a change the person's turn refines the
    shown plan, Q5) → the proposal; on a change its question is the one «Вступ» rewrote, if any.
    `ResearchUnavailable` of the plan goes to the caller."""
    state = f"{FIRST_REPLY_LINE}\n\n" if first else f"{CHANGE_LINE}\n\n" if changed else ""
    contents, system = _plan_contents(ctx, question, state), _system("Вступ", ctx)
    if changed and previous is not None:
        planning = functools.partial(researcher.plan, ctx.text, previous.plan_id)
    else:
        planning = functools.partial(researcher.plan, brief(ctx, question), None)
    with ThreadPoolExecutor(max_workers=2) as pool:
        intro_call = functools.partial(_twice, lambda: llm.generate_json(system, contents, DeepIntro, rev))
        intro_at = pool.submit(contextvars.copy_context().run, intro_call)
        plan_at = pool.submit(contextvars.copy_context().run, planning)
        intro, planned = intro_at.result(), plan_at.result()
    asked = (clean_question(intro.question) if changed else None) or question
    return PendingDeep(
        question=asked,
        intro=intro.intro,
        plan=planned.text,
        plan_id=planned.id,
        deepest=intro.deepest,
        started=intro.started,
        failed=intro.failed,
    )


def brief(ctx: FacilitationContext, question: str) -> str:
    """What the agent reads: the conversation as the model sees it (documents' text too), the person's turn,
    the research question and a language line in English (the agent reads it for any language, PR1)."""
    lines = [f"{ROLE[t.role]}: {t.text}" for t in ctx.history]
    lines.append(f"{ROLE['user']}: {ctx.text}")
    language = ctx.language or "the language of the conversation"
    tail = f"Write the research plan and the report in {language}."
    return "\n".join(lines) + QUESTION_HEAD + question + "\n\n" + tail


def proposal_text(pending: PendingDeep) -> str:
    """What the person sees: the sentence to them, the research question, the agent's plan."""
    return f"{pending.intro}\n\n{pending.question}\n{pending.plan}"


def consent(
    ctx: FacilitationContext, llm: model.Llm, rev: model.KnowledgeRev
) -> Literal["yes", "change", "no", "other"]:
    """What the person's turn says to the proposal shown before it."""
    answer = _twice(lambda: llm.generate_json(_system("Згода", ctx), frame(ctx), DeepConsent, rev))
    return answer.answer


def with_deep(
    items: Iterator[ReplyDelta | FacilitatorUpdate | ResearchEvent],
    deep_question: Callable[[], str | None],
    ctx: FacilitationContext,
    llm: model.Llm,
    rev: model.KnowledgeRev,
    researcher: Researcher | None = None,
) -> Iterator[ReplyDelta | FacilitatorUpdate | ResearchEvent | DeepProposed]:
    """Flow: pass the answer on; a deep question at its update (not after the person's «no», not without the
    agent — Q10) → the proposal after the answer, its event, the update grown; the agent unavailable → the
    answer as it is (Q16)."""
    for item in items:
        if not isinstance(item, FacilitatorUpdate):
            yield item
            continue
        question = None if ctx.deep_off or researcher is None else clean_question(deep_question())
        pending = None
        if question is not None and researcher is not None:
            make = functools.partial(propose, question, ctx, llm, researcher, rev, first=False)
            pending = _proposal(make, "with_deep")
        if pending is None:
            yield item
            return
        yield from _grown(item, pending)
        return


def deep_offer(
    question: str,
    ctx: FacilitationContext,
    llm: model.Llm,
    rev: model.KnowledgeRev,
    researcher: Researcher,
) -> Iterator[ReplyDelta | FacilitatorUpdate | DeepProposed]:
    """The router's «answer» with a deep question: the proposal is the whole answer, an update that leads no
    card; on the topic's first reply «Вступ» gets the first-reply line. The agent unavailable → nothing (the
    caller answers the fact, Q16)."""
    first = not any(t.role == "model" for t in ctx.history)
    pending = _proposal(lambda: propose(question, ctx, llm, researcher, rev, first), "deep_offer")
    if pending is not None:
        yield from _proposed(pending, None)


def deep_agreed(
    pending: PendingDeep, ctx: FacilitationContext, researcher: Researcher
) -> Iterator[ReplyDelta | FacilitatorUpdate | DeepStarted]:
    """«Yes» to the proposal: the agreed plan started in Google, the line that says so, the start's event, an
    update that keeps the card's phase. The agent unavailable → the proposal's `failed` sentence (Q16)."""
    try:
        with trace.span("research.start"):
            research_id = researcher.start(
                pending.plan_id, pending.plan, brief(ctx, pending.question), pending.deepest
            )
    except ResearchUnavailable as exc:
        _unavailable("start", exc)
        yield from _said(pending.failed, ctx)
        return
    yield ReplyDelta(pending.started)
    yield DeepStarted(research_id, pending.question, pending.deepest)
    yield FacilitatorUpdate(
        reply=pending.started, current_phase_id=ctx.problem_map.phase_id, phase_exit_met=False, map_updates=[]
    )


def deep_changed(
    pending: PendingDeep,
    ctx: FacilitationContext,
    llm: model.Llm,
    researcher: Researcher,
    rev: model.KnowledgeRev,
) -> Iterator[ReplyDelta | FacilitatorUpdate | DeepProposed]:
    """A change to the proposal: the agent refines its plan by the person's turn, with the question «Вступ»
    rewrote. The agent unavailable → nothing (the caller goes on talking, Q16)."""
    changed = _proposal(
        lambda: propose(
            pending.question, ctx, llm, researcher, rev, first=False, changed=True, previous=pending
        ),
        "change",
    )
    if changed is not None:
        yield from _proposed(changed, ctx.problem_map.phase_id)


def collect(researcher: Researcher, research_id: str) -> DeepRunning | DeepReady | DeepBroken:
    """The research's state for workspace: a ready report with its links as sources (each address once, the
    first link's title, in order — the links the person sees). `ResearchUnavailable` goes to the caller."""
    state = researcher.state(research_id)
    if isinstance(state, Running):
        return DeepRunning()
    if isinstance(state, Broken):
        return DeepBroken(state.reason)
    unique: dict[str, Source] = {}
    for title, url in LINK.findall(state.text):
        unique.setdefault(url, Source(title, url))
    return DeepReady(state.text, tuple(unique.values()))


def _proposal(make: Callable[[], PendingDeep], stage: str) -> PendingDeep | None:
    """The proposal, or none when the agent is unavailable (logged; the conversation goes on, Q16)."""
    try:
        return make()
    except ResearchUnavailable as exc:
        _unavailable(stage, exc)
        return None


def _unavailable(stage: str, exc: Exception) -> None:
    log_event("deep_unavailable", severity="WARNING", stage=stage, error=type(exc).__name__)


def _said(text: str, ctx: FacilitationContext) -> Iterator[ReplyDelta | FacilitatorUpdate]:
    yield ReplyDelta(text)
    yield FacilitatorUpdate(
        reply=text, current_phase_id=ctx.problem_map.phase_id, phase_exit_met=False, map_updates=[]
    )


def _proposed(
    pending: PendingDeep, phase: str | None
) -> Iterator[ReplyDelta | FacilitatorUpdate | DeepProposed]:
    text = proposal_text(pending)
    yield ReplyDelta(text)
    yield DeepProposed(pending)
    yield FacilitatorUpdate(reply=text, current_phase_id=phase, phase_exit_met=False, map_updates=[])


def _grown(
    update: FacilitatorUpdate, pending: PendingDeep
) -> Iterator[ReplyDelta | FacilitatorUpdate | DeepProposed]:
    """The proposal after an answer: one delta after a separator, its event, the update grown."""
    separator = "\n\n" if update.reply else ""
    text = separator + proposal_text(pending)
    yield ReplyDelta(text)
    yield DeepProposed(pending)
    yield update.model_copy(update={"reply": update.reply + text})


def _system(rule: str, ctx: FacilitationContext) -> str:
    return f"{RULES[rule]}\n\n# Мова відповіді\n{language_rule(ctx.language)}\n{listening_rule(ctx.spoken)}"


def _plan_contents(ctx: FacilitationContext, question: str, state: str) -> list[model.Turn]:
    """The frame of the «Вступ» call: the conversation, the state line, the research question last."""
    contents = frame(ctx, state)
    last = contents[-1]
    return [*contents[:-1], model.Turn("user", last.text + QUESTION_HEAD + question)]


def _twice[M: BaseModel](call: Callable[[], M]) -> M:
    """One retry of an invalid answer; invalid twice → FacilitationError."""
    for attempt in (1, 2):
        try:
            return call()
        except ValidationError as exc:
            if attempt == 2:
                raise FacilitationError("the deep research's answer stayed invalid after one retry") from exc
    raise AssertionError("unreachable")
