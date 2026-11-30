"""Topics of a person in the users bucket: the only writer of users/ (M3 A3.3).

Paths are built here only, from the server's ids. Read rule: own or the owner; write rule: own (Q2).
"""

import json
import re
import secrets
from collections.abc import Callable, Generator, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from thinkhow.access import CurrentUser
from thinkhow.facilitation.types import (
    Collect,
    Decision,
    DeepBroken,
    DeepProposed,
    DeepReady,
    DeepStarted,
    Facilitate,
    FacilitationContext,
    FacilitatorUpdate,
    MapItem,
    MapUpdate,
    PendingDeep,
    ProblemMap,
    ReplyDelta,
    ResearchEvent,
    RoutingEvent,
    StepOutcome,
    current_card,
)
from thinkhow.facilitation.types import Turn as FacilitationTurn
from thinkhow.platform import documents as files
from thinkhow.platform import trace
from thinkhow.platform.log import log_event
from thinkhow.platform.storage import Storage
from thinkhow.workspace import conversation as conv_file
from thinkhow.workspace._paths import JSON, UID, _uid
from thinkhow.workspace.documents import (
    DocumentEntry,
    NewDocument,
    append_document,
    clean_name,
    model_text,
    read_documents,
    too_large,
    turn_text,
)
from thinkhow.workspace.model import (
    CARD_ID,
    SILENCE,
    Answered,
    Delivery,
    Delta,
    DocumentTooLarge,
    Failed,
    NothingToRetry,
    NumberedTurn,
    PendingAnswer,
    ReplyEvent,
    ResearchView,
    Saved,
    Session,
    StepResult,
    TopicId,
    TopicNotFound,
    TopicRef,
    TopicSummary,
    TopicView,
)
from thinkhow.workspace.profile import NoLanguage, language
from thinkhow.workspace.steps import (
    Question,
    Recognize,
    _write_steps,
    pending_step,
    read_steps,
)


class RoutingFile(BaseModel):
    """routing.json: the router's decisions of a topic, in order (written only here — M2 «вибір методу»)."""

    model_config = ConfigDict(extra="forbid")
    decisions: list[Decision]


class ResearchSource(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    url: str


class ResearchEntry(BaseModel):
    """One answer's research in research.json; `turn` is the number of the model's answer."""

    model_config = ConfigDict(extra="forbid")
    turn: int
    depth: Literal["quick", "deep"]
    queries: list[str]
    sources: list[ResearchSource]
    suggestions_html: str | None
    question: str | None
    report: str | None


class ResearchFile(BaseModel):
    """research.json: the searches behind a topic's answers, in order (written only here — A7)."""

    model_config = ConfigDict(extra="forbid")
    entries: list[ResearchEntry]


class PendingFile(BaseModel):
    """deep_pending.json: the deep research the topic's answer `turn` showed, waiting for consent."""

    model_config = ConfigDict(extra="forbid")
    turn: int
    pending: PendingDeep


class RunningResearch(BaseModel):
    """One deep research running in Google: its id, the answer `turn` that started it."""

    model_config = ConfigDict(extra="forbid")
    id: str
    turn: int
    question: str
    deepest: bool
    started_at: datetime


class RunningFile(BaseModel):
    """deep_running.json: the topic's deep researches started and not delivered yet (written only here)."""

    model_config = ConfigDict(extra="forbid")
    researches: list[RunningResearch]


TOPIC_ID = re.compile(r"^t-[0-9a-f]{12}$")
CONVERSATION = re.compile(r"^([A-Za-z0-9_-]{1,128})/(t-[0-9a-f]{12})/conversation\.md$")
MARKDOWN = "text/markdown; charset=utf-8"


def ensure_profile(storage: Storage, user: CurrentUser) -> None:
    data = json.dumps({"email": user.email}, ensure_ascii=False).encode()
    storage.create_if_absent("users", f"{_uid(user.id)}/profile.json", data, JSON)


def create_topic(storage: Storage, user: CurrentUser, title: str, now: datetime) -> TopicId:
    _check_now(now)
    clean = conv_file.normalize_title(title)
    if not clean:
        raise ValueError("a topic needs a title")
    ref = TopicRef(_uid(user.id), "t-" + secrets.token_hex(6))
    _write_conversation(storage, ref, conv_file.Conversation(clean, [conv_file.SessionDoc(no=1)]))
    _write_map(storage, ref, ProblemMap())
    return ref.topic_id


def list_topics(storage: Storage, user: CurrentUser) -> list[TopicSummary]:
    refs = [ref for ref in _refs(storage, f"{_uid(user.id)}/") if ref.uid == user.id]
    return [TopicSummary(ref, _read_conversation(storage, ref).title) for ref in refs]


def all_topics_for_learning(storage: Storage) -> Iterator[TopicRef]:
    """The one reader of all people's topics (M3 A3.3): web gives it to the owner only; learning reads it."""
    yield from _refs(storage, "")


def open_topic(
    storage: Storage, user: CurrentUser, ref: TopicRef, now: datetime, question: Question | None = None
) -> TopicView:
    _check_now(now)
    _can_read(user, ref)
    conv = _read_conversation(storage, ref)
    sessions = [_session(s, now) for s in conv.sessions]
    problem_map, routing = _read_map(storage, ref), _read_routing(storage, ref)
    research = tuple(ResearchView(e.turn, e.suggestions_html) for e in _read_research(storage, ref))
    steps = tuple(read_steps(storage, ref))
    asked = _question_due(conv, problem_map, steps, now) if question and user.id == ref.uid else None
    return TopicView(
        ref,
        conv.title,
        sessions,
        problem_map,
        _awaiting(conv, now),
        routing,
        research,
        steps,
        question(asked.text) if question and asked else None,
        bool(_peek_running(storage, ref)),
    )


def reply(
    storage: Storage,
    facilitate: Facilitate,
    user: CurrentUser,
    ref: TopicRef,
    text: str,
    now: datetime,
    spoken: bool = False,
    recognize: Recognize | None = None,
    question: Question | None = None,
) -> Iterator[ReplyEvent]:
    """Checks now (Q4, eager); the returned iterator saves the turn, then streams and writes the answer."""
    _check_now(now)
    _can_write(user, ref)
    clean = conv_file.normalize(text)
    if not clean:
        raise ValueError("an empty turn is not saved")
    conv = _read_conversation(storage, ref)
    if _awaiting(conv, now):
        raise PendingAnswer("the last turn has no answer yet: retry it first")
    lang = _language_of(storage, user)
    return _reply_flow(storage, facilitate, ref, conv, clean, now, lang, spoken, recognize, question)


def retry(
    storage: Storage,
    facilitate: Facilitate,
    user: CurrentUser,
    ref: TopicRef,
    now: datetime,
    spoken: bool = False,
    recognize: Recognize | None = None,
) -> Iterator[ReplyEvent]:
    _check_now(now)
    _can_write(user, ref)
    conv = _read_conversation(storage, ref)
    if not _awaiting(conv, now):
        raise NothingToRetry("no unanswered turn in an open session")
    last = conv.sessions[-1].turns[-1]
    lang = _language_of(storage, user)
    return _answer(storage, facilitate, ref, conv, last.no, last.text, now, lang, spoken, recognize)


def add_document(
    storage: Storage,
    facilitate: Facilitate,
    user: CurrentUser,
    ref: TopicRef,
    name: str,
    data: bytes,
    now: datetime,
    recognize: Recognize | None = None,
    question: Question | None = None,
) -> Iterator[ReplyEvent]:
    """Checks now (as `reply`, then the file: its name, its text, the topic's limit); nothing is written
    before all passed. The iterator is `reply`'s flow with the turn `📎 <name>` and its entry."""
    _check_now(now)
    _can_write(user, ref)
    conv = _read_conversation(storage, ref)
    if _awaiting(conv, now):
        raise PendingAnswer("the last turn has no answer yet: retry it first")
    clean = clean_name(name)
    kind = files.file_format(clean)
    try:
        text = files.extract(clean, data)
    except files.Unreadable as exc:
        log_event("document_unreadable", severity="WARNING", format=kind, reason=exc.reason, bytes=len(data))
        raise
    if too_large(read_documents(storage, ref), text):
        raise DocumentTooLarge(ref.topic_id)
    doc = NewDocument(clean, text, kind, len(data))
    lang = _language_of(storage, user)
    return _reply_flow(
        storage,
        facilitate,
        ref,
        conv,
        turn_text(clean),
        now,
        lang,
        recognize=recognize,
        question=question,
        document=doc,
    )


def deliver_research(
    storage: Storage,
    collect: Collect,
    user: CurrentUser,
    ref: TopicRef,
    now: datetime,
    broken_text: str,
    expired_text: str,
) -> Delivery:
    """Flow (deep-research-agent): checks → someone else's topic the owner reads: only read (Q9, I3) →
    deep_running.json (none; one that fails its check is deleted) → the topic busy (a turn awaiting its
    answer, a proposal awaiting consent, Q6/Q15): nothing asked → each research collected → the topic read
    again and the same checks → the reports and failure lines as turns, research.json, the running list
    merged (I1)."""
    _check_now(now)
    _can_read(user, ref)
    if ref.uid != user.id:
        return Delivery(bool(_peek_running(storage, ref)), 0)
    running = _read_running(storage, ref)
    if not running:
        return Delivery(False, 0)
    if _busy(storage, ref, _read_conversation(storage, ref), now):
        return Delivery(True, 0)
    outcomes = _collected(collect, ref, running)
    if not outcomes:
        return Delivery(True, 0)
    return _write_delivery(storage, ref, now, outcomes, broken_text, expired_text)


def _collected(
    collect: Collect, ref: TopicRef, running: Sequence["RunningResearch"]
) -> list[tuple["RunningResearch", DeepReady | DeepBroken]]:
    """The researches that ended, in the file's order; a running one and a failed request stay (Q8)."""
    ended: list[tuple[RunningResearch, DeepReady | DeepBroken]] = []
    for research in running:
        try:
            state = collect(research.id)
        except Exception as exc:  # the record stays: the next request tries again
            log_event(
                "deep_collect_failed",
                severity="WARNING",
                uid=ref.uid,
                topic_id=ref.topic_id,
                research_id=research.id,
                error=type(exc).__name__,
            )
            continue
        if isinstance(state, DeepReady | DeepBroken):
            ended.append((research, state))
    return ended


def _write_delivery(
    storage: Storage,
    ref: TopicRef,
    now: datetime,
    ended: Sequence[tuple["RunningResearch", DeepReady | DeepBroken]],
    broken_text: str,
    expired_text: str,
) -> Delivery:
    """Flow: the topic read again — busy now → nothing written (Seam 13) → a turn for each research still in
    deep_running.json (one gone was delivered by another request) → conversation.md, research.json → the
    running list read again, the written ids taken off it (a record added meanwhile stays)."""
    conv = _read_conversation(storage, ref)
    if _busy(storage, ref, conv, now):
        _skipped(ref, "busy")
        return Delivery(True, 0)
    still = {r.id for r in _read_running(storage, ref) or []}
    if _closed_at(conv.sessions[-1], now) is not None:
        conv.sessions.append(conv_file.SessionDoc(no=conv.sessions[-1].no + 1))
    entries: list[ResearchEntry] = []
    written: list[tuple[RunningResearch, DeepReady | DeepBroken, int]] = []
    for research, state in ended:
        if research.id not in still:
            _skipped(ref, "gone", research.id)
            continue
        no = conv.last_no() + 1
        text = _delivered_text(state, broken_text, expired_text)
        conv.sessions[-1].turns.append(conv_file.Turn(no, "model", conv_file.second(now), text))
        if isinstance(state, DeepReady):
            entries.append(_deep_entry(research, state, no))
        written.append((research, state, no))
    if not written:
        return Delivery(bool(still), 0)
    _write_conversation(storage, ref, conv)
    if entries:
        _append_research(storage, ref, entries)
    left = _take_off(storage, ref, {r.id for r, _, _ in written})
    for research, state, no in written:
        _log_delivered(ref, research, state, no)
    return Delivery(left > 0, len(written))


def _delivered_text(state: DeepReady | DeepBroken, broken_text: str, expired_text: str) -> str:
    if isinstance(state, DeepReady):
        return conv_file.normalize(state.text) or broken_text
    return expired_text if state.reason == "not_found" else broken_text


def _deep_entry(research: "RunningResearch", state: DeepReady, turn: int) -> ResearchEntry:
    return ResearchEntry(
        turn=turn,
        depth="deep",
        queries=[],
        sources=[ResearchSource(title=s.title, url=s.url) for s in state.sources],
        suggestions_html=None,
        question=research.question,
        report=state.text,
    )


def _take_off(storage: Storage, ref: TopicRef, done: set[str]) -> int:
    """deep_running.json as it is now without `done`; empty → deleted. How many records are left."""
    left = [r for r in _read_running(storage, ref) or [] if r.id not in done]
    _write_running(storage, ref, left)
    return len(left)


def _log_delivered(
    ref: TopicRef, research: "RunningResearch", state: DeepReady | DeepBroken, no: int
) -> None:
    if isinstance(state, DeepReady):
        log_event("deep_delivered", uid=ref.uid, topic_id=ref.topic_id, turn=no, research_id=research.id)
        return
    log_event(
        "deep_broken",
        severity="WARNING",
        uid=ref.uid,
        topic_id=ref.topic_id,
        turn=no,
        research_id=research.id,
        reason=state.reason,
    )


def _skipped(ref: TopicRef, why: str, research_id: str | None = None) -> None:
    log_event("deep_delivery_skipped", uid=ref.uid, topic_id=ref.topic_id, why=why, research_id=research_id)


def _busy(storage: Storage, ref: TopicRef, conv: conv_file.Conversation, now: datetime) -> bool:
    """A turn of the person awaits its answer, or the last turn is a proposal awaiting consent (Q6, Q15)."""
    if _awaiting(conv, now):
        return True
    data = storage.read("users", f"{ref.uid}/{ref.topic_id}/deep_pending.json")
    if data is None:
        return False
    try:
        waiting = PendingFile.model_validate_json(data)
    except ValueError:
        return False
    return waiting.turn == conv.last_no()


def delete_topic(storage: Storage, user: CurrentUser, ref: TopicRef) -> None:
    """Own topics only, the owner's too (task 204); conversation.md goes last, so a broken delete leaves
    the topic listed and the person can delete it again."""
    _can_write(user, ref)
    conversation = f"{ref.uid}/{ref.topic_id}/conversation.md"
    if storage.read("users", conversation) is None:
        raise TopicNotFound(ref.topic_id)
    for path in storage.list("users", f"{ref.uid}/{ref.topic_id}/"):
        if path != conversation:
            storage.delete("users", path)
    storage.delete("users", conversation)


def rename_topic(storage: Storage, user: CurrentUser, ref: TopicRef, title: str) -> None:
    """Own topics only, as delete (task 209); the title is checked as a new topic's, and only the title
    line of conversation.md changes."""
    _can_write(user, ref)
    clean = conv_file.normalize_title(title)
    if not clean:
        raise ValueError("a topic needs a title")
    conv = _read_conversation(storage, ref)
    conv.title = clean
    _write_conversation(storage, ref, conv)


def _language_of(storage: Storage, user: CurrentUser) -> str | None:
    """The person's language as the model reads it, «name (code)», or None before the first choice (F13)."""
    try:
        chosen = language(storage, user)
    except NoLanguage:
        return None
    return f"{chosen.name} ({chosen.code})"


def topic_sessions(storage: Storage, ref: TopicRef, now: datetime) -> list[Session]:
    """Read only, no access rule: for learning, with refs from all_topics_for_learning."""
    _check_now(now)
    _check_ref(ref)
    return [_session(s, now) for s in _read_conversation(storage, ref).sessions]


def _question_due(
    conv: conv_file.Conversation, problem_map: ProblemMap, steps: Sequence[StepResult], now: datetime
) -> MapItem | None:
    """The step to ask about: a pending one, when the next turn opens a new session (the return, S6)."""
    if not conv.sessions or not conv.sessions[-1].turns or _closed_at(conv.sessions[-1], now) is None:
        return None
    return pending_step(problem_map, steps)


def _recognize(
    storage: Storage,
    ref: TopicRef,
    conv: conv_file.Conversation,
    turn_no: int,
    text: str,
    recognize: Recognize,
) -> None:
    """The answer right after the question about a step: recognize it into the record (before Answered)."""
    steps = read_steps(storage, ref)
    record = _open_record(steps, turn_no)
    if record is None:
        return
    found = _recognized(recognize, record, _asked_text(conv, record.asked_turn), text)
    if found is None:
        return
    done = record.model_copy(update={"outcome": found.outcome, "clearer": found.clearer, "said": found.said})
    _write_steps(storage, ref, [done if s is record else s for s in steps])


def _open_record(steps: Sequence[StepResult], turn_no: int) -> StepResult | None:
    """The step asked about in the turn before this answer and not yet recognized, if any."""
    return next((s for s in steps if s.asked_turn == turn_no - 1 and s.outcome is None), None)


def _asked_text(conv: conv_file.Conversation, asked_turn: int) -> str:
    """The text of the question turn; empty when the conversation has no such turn."""
    return next((t.text for s in conv.sessions for t in s.turns if t.no == asked_turn), "")


def _recognized(recognize: Recognize, record: StepResult, asked: str, text: str) -> StepOutcome | None:
    """The outcome when the answer answers the step; None when it does not or recognition failed."""
    try:
        found = recognize(record.step, asked, text)
    except Exception as exc:  # the answer is given already; the record stays as asked
        log_event("step_recognize_failed", severity="WARNING", error=type(exc).__name__)
        return None
    if found is None or not found.answered:
        return None
    return found


def topic_routing(storage: Storage, ref: TopicRef) -> tuple[Decision, ...]:
    """Read only, no access rule: the router's decisions of the topic for learning (refs from
    all_topics_for_learning); none without routing.json."""
    _check_ref(ref)
    return _read_routing(storage, ref)


def _reply_flow(
    storage: Storage,
    facilitate: Facilitate,
    ref: TopicRef,
    conv: conv_file.Conversation,
    text: str,
    now: datetime,
    lang: str | None,
    spoken: bool = False,
    recognize: Recognize | None = None,
    question: Question | None = None,
    document: NewDocument | None = None,
) -> Iterator[ReplyEvent]:
    """Flow (M2): (a document's entry into documents.json — before its turn, Q7a) the person's turn into
    conversation.md → Saved → the answer (I4). On a return after a break with a chosen step not asked about
    yet, the question about it goes first, as ThinkHow's turn (S6)."""
    steps = read_steps(storage, ref)
    due = _question_due(conv, _read_map(storage, ref), steps, now) if question else None
    if _closed_at(conv.sessions[-1], now) is not None:
        conv.sessions.append(conv_file.SessionDoc(no=conv.sessions[-1].no + 1))
    if due is not None and question is not None:
        asked = conv.last_no() + 1
        conv.sessions[-1].turns.append(
            conv_file.Turn(asked, "model", conv_file.second(now), question(due.text))
        )
        record = StepResult(
            step_id=due.id, step=due.text, asked_turn=asked, outcome=None, clearer=None, said="", at=now
        )
        _write_steps(storage, ref, [*steps, record])
    turn_no = conv.last_no() + 1
    if document is not None:
        append_document(storage, ref, DocumentEntry(turn=turn_no, name=document.name, text=document.text))
    conv.sessions[-1].turns.append(conv_file.Turn(turn_no, "user", conv_file.second(now), text))
    _write_conversation(storage, ref, conv)
    if document is not None:
        log_event(
            "document_added",
            uid=ref.uid,
            topic_id=ref.topic_id,
            turn=turn_no,
            format=document.format,
            bytes=document.size,
            chars=len(document.text),
        )
    yield Saved(turn_no)
    yield from _answer(storage, facilitate, ref, conv, turn_no, text, now, lang, spoken, recognize)


def _answer(
    storage: Storage,
    facilitate: Facilitate,
    ref: TopicRef,
    conv: conv_file.Conversation,
    turn_no: int,
    text: str,
    now: datetime,
    lang: str | None,
    spoken: bool = False,
    recognize: Recognize | None = None,
) -> Iterator[ReplyEvent]:
    """The answer inside its own trace, the root `reply` (answer-trace); whatever way the answer ends —
    Answered, Failed, the generator closed — the root is closed and the spans are sent while the request
    is still open (Cloud Run gives CPU only then)."""
    attributes: dict[str, trace.Attribute] = {
        "thinkhow.topic_id": ref.topic_id,
        "thinkhow.turn": turn_no,
        "thinkhow.routing": f"users/{ref.uid}/{ref.topic_id}/routing.json",
    }
    try:
        with trace.root("reply", **attributes):
            yield from _answer_traced(
                storage, facilitate, ref, conv, turn_no, text, now, lang, spoken, recognize
            )
    finally:
        trace.flush()


def _answer_traced(
    storage: Storage,
    facilitate: Facilitate,
    ref: TopicRef,
    conv: conv_file.Conversation,
    turn_no: int,
    text: str,
    now: datetime,
    lang: str | None,
    spoken: bool = False,
    recognize: Recognize | None = None,
) -> Iterator[ReplyEvent]:
    """Flow: facilitate → deltas → answer into conversation.md → map, routing, research.json → the result of a
    step from the answer to its question (S6) → Answered."""
    entries = read_documents(storage, ref)
    history = _history(entries, conv, turn_no)
    framed = model_text(entries, turn_no, "user", text)
    if framed is not None:
        text, recognize = framed, None  # a document is not the person's answer to a step question (Q8)
    problem_map, routing = _read_map(storage, ref), _read_routing(storage, ref)
    waiting = _read_pending(storage, ref)
    card_id = current_card(routing) or CARD_ID
    ctx = FacilitationContext(
        card_id, history, problem_map, turn_no, text, lang, routing, spoken, _answered(waiting, turn_no)
    )

    def started(research: DeepStarted) -> None:
        _record_started(storage, ref, turn_no + 1, research, now)

    try:
        facilitated = yield from _stream(facilitate(ctx), started)
    except Exception as exc:
        yield _failed(ref, turn_no, type(exc).__name__, len(history))
        return
    update = facilitated.update
    if update is None:
        yield _failed(ref, turn_no, "NoUpdate", len(history))
        return
    answer = conv_file.normalize(update.reply)
    if not answer:
        yield _failed(ref, turn_no, "EmptyReply", len(history))
        return
    fresh = _still_awaiting(storage, ref, turn_no)
    if fresh is None:
        log_event("reply_superseded", uid=ref.uid, topic_id=ref.topic_id, turn=turn_no)
        yield Failed("Superseded")
        return
    fresh.sessions[-1].turns.append(conv_file.Turn(turn_no + 1, "model", conv_file.second(now), answer))
    _write_conversation(storage, ref, fresh)
    _write_after_answer(storage, ref, turn_no + 1, problem_map, routing, update, facilitated)
    _write_pending(storage, ref, turn_no + 1, waiting, facilitated.proposed)
    if recognize is not None:
        _recognize(storage, ref, fresh, turn_no, text, recognize)
    yield Answered(turn_no + 1)


def _history(
    entries: list[DocumentEntry], conv: conv_file.Conversation, turn_no: int
) -> list[FacilitationTurn]:
    """The turns before `turn_no` as the model sees them: a document's turn with its text (Q7a)."""
    return [
        FacilitationTurn(t.role, model_text(entries, t.no, t.role, t.text) or t.text)
        for s in conv.sessions
        for t in s.turns
        if t.no < turn_no
    ]


@dataclass(frozen=True)
class _Facilitated:
    """What the facilitator gave besides the text: its update (none if it never came), the router's decisions
    and the searches behind the answer."""

    update: FacilitatorUpdate | None
    decisions: tuple[Decision, ...]
    research: tuple[ResearchEvent, ...]
    proposed: PendingDeep | None = None


def _stream(
    items: Iterator[
        ReplyDelta | FacilitatorUpdate | RoutingEvent | ResearchEvent | DeepProposed | DeepStarted
    ],
    started: Callable[[DeepStarted], None],
) -> Generator[Delta, None, _Facilitated]:
    """Yields the text as deltas and collects the rest, up to the update (what follows it is not read); a
    research started in Google is recorded the moment it comes, before any end of the answer (Q17)."""
    decisions: list[Decision] = []
    research: list[ResearchEvent] = []
    proposed: PendingDeep | None = None
    for item in items:
        if isinstance(item, FacilitatorUpdate):
            return _Facilitated(item, tuple(decisions), tuple(research), proposed)
        if isinstance(item, RoutingEvent):
            decisions.append(item.decision)
            continue
        if isinstance(item, ResearchEvent):
            research.append(item)
            continue
        if isinstance(item, DeepProposed):
            proposed = item.pending
            continue
        if isinstance(item, DeepStarted):
            started(item)
            continue
        yield Delta(item.text)
    return _Facilitated(None, tuple(decisions), tuple(research), proposed)


def _write_after_answer(
    storage: Storage,
    ref: TopicRef,
    answer_no: int,
    problem_map: ProblemMap,
    routing: tuple[Decision, ...],
    update: FacilitatorUpdate,
    facilitated: _Facilitated,
) -> None:
    """After the answer is in conversation.md: the map, the router's new decisions — each with this answer's
    trace (answer-trace I3) — the searches (A7)."""
    _write_map(storage, ref, apply_updates(problem_map, update, answer_no))
    if facilitated.decisions:
        tid = trace.trace_id()
        new = tuple(d.model_copy(update={"trace_id": tid}) for d in facilitated.decisions)
        _write_routing(storage, ref, (*routing, *new))
    if facilitated.research:
        _append_research(storage, ref, [_entry(event, answer_no) for event in facilitated.research])


def apply_updates(problem_map: ProblemMap, update: FacilitatorUpdate, last_turn: int) -> ProblemMap:
    items = list(problem_map.items)
    for change in update.map_updates:
        items = _apply_one(items, change)
    return ProblemMap(items=items, phase_id=update.current_phase_id, last_turn=last_turn)


def _apply_one(items: list[MapItem], change: MapUpdate) -> list[MapItem]:
    at = next((i for i, item in enumerate(items) if item.id == change.id), None)
    if change.op == "remove":
        return items if at is None else items[:at] + items[at + 1 :]
    new = MapItem(id=change.id, type=change.type, text=change.text, turn=change.turn)
    if at is not None:
        return items[:at] + [new] + items[at + 1 :]
    return items + [new] if change.op == "add" else items


def _still_awaiting(storage: Storage, ref: TopicRef, turn_no: int) -> conv_file.Conversation | None:
    """The conversation as it is now, if its last turn is still the person's `turn_no` without an answer; else
    None: an answer that finished late never overwrites what was written meanwhile (finish-answer Q5)."""
    try:
        conv = _read_conversation(storage, ref)
    except TopicNotFound:
        return None
    turns = conv.sessions[-1].turns
    if turns and turns[-1].no == turn_no and turns[-1].role == "user":
        return conv
    return None


def _failed(ref: TopicRef, turn_no: int, reason: str, history_turns: int) -> Failed:
    """The failure the person sees, and a log line the owner can tie to the topic (one-conversation Q7)."""
    log_event(
        "reply_failed",
        severity="WARNING",
        uid=ref.uid,
        topic_id=ref.topic_id,
        turn=turn_no,
        reason=reason,
        history_turns=history_turns,
    )
    return Failed(reason)


def _session(doc: conv_file.SessionDoc, now: datetime) -> Session:
    turns = [NumberedTurn(t.no, t.role, t.text, t.at) for t in doc.turns]
    return Session(doc.no, turns, _closed_at(doc, now))


def _closed_at(doc: conv_file.SessionDoc, now: datetime) -> datetime | None:
    """Closed by the marker of an old file (task 202: only read), or by 24 h of silence; never if empty."""
    if doc.closed_at is not None:
        return doc.closed_at
    if doc.turns and now >= doc.turns[-1].at + SILENCE:
        return doc.turns[-1].at + SILENCE
    return None


def _awaiting(conv: conv_file.Conversation, now: datetime) -> bool:
    """The person's turn is the last one and its session is still open on `now` (Q7)."""
    last = conv.sessions[-1]
    return bool(last.turns) and last.turns[-1].role == "user" and _closed_at(last, now) is None


def _refs(storage: Storage, prefix: str) -> Iterator[TopicRef]:
    for path in storage.list("users", prefix):
        if m := CONVERSATION.match(path):
            yield TopicRef(m.group(1), m.group(2))


def _can_read(user: CurrentUser, ref: TopicRef) -> None:
    _check_ref(ref)
    if ref.uid != user.id and not user.is_owner:
        raise TopicNotFound(ref.topic_id)


def _can_write(user: CurrentUser, ref: TopicRef) -> None:
    _check_ref(ref)
    if ref.uid != user.id:
        raise TopicNotFound(ref.topic_id)


def _check_ref(ref: TopicRef) -> None:
    if not UID.match(ref.uid) or not TOPIC_ID.match(ref.topic_id):
        raise TopicNotFound(ref.topic_id)


def _check_now(now: datetime) -> None:
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must carry a time zone")


def _read_conversation(storage: Storage, ref: TopicRef) -> conv_file.Conversation:
    data = storage.read("users", f"{ref.uid}/{ref.topic_id}/conversation.md")
    if data is None:
        raise TopicNotFound(ref.topic_id)
    return conv_file.parse(data.decode("utf-8"))


def _write_conversation(storage: Storage, ref: TopicRef, conv: conv_file.Conversation) -> None:
    path = f"{ref.uid}/{ref.topic_id}/conversation.md"
    storage.write("users", path, conv_file.render(conv).encode("utf-8"), MARKDOWN)


def _read_map(storage: Storage, ref: TopicRef) -> ProblemMap:
    data = storage.read("users", f"{ref.uid}/{ref.topic_id}/map.json")
    return ProblemMap() if data is None else ProblemMap.model_validate_json(data)


def _read_routing(storage: Storage, ref: TopicRef) -> tuple[Decision, ...]:
    """The router's decisions of the topic; none without routing.json (a parse error is not recovered)."""
    data = storage.read("users", f"{ref.uid}/{ref.topic_id}/routing.json")
    return () if data is None else tuple(RoutingFile.model_validate_json(data).decisions)


def _write_routing(storage: Storage, ref: TopicRef, routing: tuple[Decision, ...]) -> None:
    path = f"{ref.uid}/{ref.topic_id}/routing.json"
    storage.write("users", path, RoutingFile(decisions=list(routing)).model_dump_json().encode("utf-8"), JSON)


def _entry(event: ResearchEvent, turn: int) -> ResearchEntry:
    sources = [ResearchSource(title=s.title, url=s.url) for s in event.sources]
    return ResearchEntry(
        turn=turn,
        depth=event.depth,
        queries=list(event.queries),
        sources=sources,
        suggestions_html=event.suggestions_html,
        question=event.question,
        report=event.report,
    )


def _read_research(storage: Storage, ref: TopicRef) -> list[ResearchEntry]:
    """The research entries of the topic; none without research.json (a parse error is not recovered)."""
    data = storage.read("users", f"{ref.uid}/{ref.topic_id}/research.json")
    return [] if data is None else ResearchFile.model_validate_json(data).entries


def _append_research(storage: Storage, ref: TopicRef, entries: list[ResearchEntry]) -> None:
    """research.json keeps every earlier entry; the new ones go after them (I5)."""
    path = f"{ref.uid}/{ref.topic_id}/research.json"
    old = _read_research(storage, ref)
    body = ResearchFile(entries=[*old, *entries]).model_dump_json().encode("utf-8")
    storage.write("users", path, body, JSON)


def _write_map(storage: Storage, ref: TopicRef, problem_map: ProblemMap) -> None:
    path = f"{ref.uid}/{ref.topic_id}/map.json"
    storage.write("users", path, problem_map.model_dump_json().encode("utf-8"), JSON)


def _read_pending(storage: Storage, ref: TopicRef) -> PendingFile | None:
    """The deep research waiting for consent; none without deep_pending.json. A file that fails its check
    (the form before deep-research-agent) is no proposal: logged and deleted, the turn answered as usual
    (Q13) — it is read outside the answer's `try`, so raising would jam the topic."""
    path = f"{ref.uid}/{ref.topic_id}/deep_pending.json"
    data = storage.read("users", path)
    if data is None:
        return None
    try:
        return PendingFile.model_validate_json(data)
    except ValueError as exc:
        log_event(
            "deep_pending_stale",
            severity="WARNING",
            uid=ref.uid,
            topic_id=ref.topic_id,
            error=type(exc).__name__,
        )
        storage.delete("users", path)
        return None


def _record_started(
    storage: Storage, ref: TopicRef, answer_no: int, research: DeepStarted, now: datetime
) -> None:
    """The research Google runs now into deep_running.json, and its proposal gone in the same step (Q17)."""
    record = RunningResearch(
        id=research.research_id,
        turn=answer_no,
        question=research.question,
        deepest=research.deepest,
        started_at=now,
    )
    _write_running(storage, ref, [*(_read_running(storage, ref) or []), record])
    storage.delete("users", f"{ref.uid}/{ref.topic_id}/deep_pending.json")


def _read_running(storage: Storage, ref: TopicRef) -> list[RunningResearch] | None:
    """The researches running; none without deep_running.json. A file that fails its check is logged and
    deleted (Seam 7)."""
    path = f"{ref.uid}/{ref.topic_id}/deep_running.json"
    data = storage.read("users", path)
    if data is None:
        return None
    try:
        return RunningFile.model_validate_json(data).researches
    except ValueError as exc:
        log_event(
            "deep_running_stale",
            severity="WARNING",
            uid=ref.uid,
            topic_id=ref.topic_id,
            error=type(exc).__name__,
        )
        storage.delete("users", path)
        return None


def _peek_running(storage: Storage, ref: TopicRef) -> list[RunningResearch]:
    """Only read: the researches running; a missing or unreadable file is none (nothing deleted, I3)."""
    data = storage.read("users", f"{ref.uid}/{ref.topic_id}/deep_running.json")
    if data is None:
        return []
    try:
        return RunningFile.model_validate_json(data).researches
    except ValueError:
        return []


def _write_running(storage: Storage, ref: TopicRef, researches: list[RunningResearch]) -> None:
    path = f"{ref.uid}/{ref.topic_id}/deep_running.json"
    if not researches:
        storage.delete("users", path)
        return
    body = RunningFile(researches=researches).model_dump_json().encode("utf-8")
    storage.write("users", path, body, JSON)


def _answered(waiting: PendingFile | None, turn_no: int) -> PendingDeep | None:
    """The proposal the person's turn answers: only the turn right after the answer that showed it — not one
    after another turn of the model (a step question after a break, S6)."""
    if waiting is None or turn_no != waiting.turn + 1:
        return None
    return waiting.pending


def _write_pending(
    storage: Storage, ref: TopicRef, answer_no: int, waiting: PendingFile | None, proposed: PendingDeep | None
) -> None:
    """After the answer: the proposal it showed waits in deep_pending.json; otherwise an older one is gone."""
    path = f"{ref.uid}/{ref.topic_id}/deep_pending.json"
    if proposed is not None:
        body = PendingFile(turn=answer_no, pending=proposed).model_dump_json().encode("utf-8")
        storage.write("users", path, body, JSON)
    elif waiting is not None:
        storage.delete("users", path)
