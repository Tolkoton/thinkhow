"""Helpers for the deep-research-agent contract tests (slice tester; from the contract, not the code).

The sealed helpers of research-quick (`rq_fakes`: cards alpha/beta, knowledge, the topic, routing.json, the
journal capture), fact-answer (`fa_fakes`: router answers, fact answers) and skel-web (`skelweb_fakes`: IAP
double, the persons, the page parser) are reused as they are: their folders are put on `sys.path`.

- FakeInteractions / FakeClient: a double of `genai.Client(...).interactions`. `create(**kwargs)` records the
  call and returns an `Interaction` with a new id and `in_progress`; `get(id)` plays the script of that id (an
  `Interaction`, a status string or an exception), the last item repeating. A run-away loop hits `Runaway`, a
  `BaseException`, so no `except Exception` can swallow it.
- Clock: `sleep(s)` advances `clock()` by `s`.
- FakeResearcher: a `Researcher` double with planned answers; records every call (thread-safe).
- CollectDouble: a `Collect` double: per id a list of results (value, exception or a callable run first).
- DraLlm: a fake `platform.llm.Llm`: `generate_json` answers by the schema it was given (`RouterAnswer`,
  `DeepIntro`, `DeepConsent`, any other), `stream_json` yields planned deltas, then `Done`.
- Scripted: a `Facilitate` double: a `str` is a `ReplyDelta`, an exception is raised, a callable is called,
  anything else is yielded as it is.
- The workspace side: topics, files, turns, snapshots, written through the public workspace API or as the
  files the contract names.
"""

from __future__ import annotations

import importlib
import json
import sys
import threading
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from google.genai import errors as genai_errors
from google.genai._gaos.lib.compat_errors import BadRequestError, NotFoundError
from google.genai.interactions import Interaction
from pydantic import BaseModel

from thinkhow.access import CurrentUser
from thinkhow.facilitation.route import RouterAnswer
from thinkhow.facilitation.types import (
    FacilitationContext,
    FacilitatorUpdate,
    MapItem,
    PendingDeep,
    ProblemMap,
    ReplyDelta,
    Turn,
)
from thinkhow.platform import llm as pl
from thinkhow.platform.research import Planned
from thinkhow.platform.storage import Bucket, LocalStorage
from thinkhow.workspace import TopicRef, create_topic, open_topic, reply, retry
from thinkhow.workspace.model import ReplyEvent

HERE = Path(__file__).resolve().parent
for sibling in ("research_quick", "fact_answer", "skel_web"):
    _path = str(HERE.parent / sibling)
    if _path not in sys.path:
        sys.path.insert(0, _path)

fa: Any = importlib.import_module("fa_fakes")
rq: Any = importlib.import_module("rq_fakes")
sw: Any = importlib.import_module("skelweb_fakes")

REPO = Path(__file__).resolve().parents[3]
ALICE: CurrentUser = rq.ALICE
BOB = CurrentUser(id="bob_2", email="bob@example.com", is_owner=False)
OWNER = CurrentUser(id="owner-9", email="owner@example.com", is_owner=True)
T0: datetime = rq.T0
MINUTE = timedelta(minutes=1)
DAY = timedelta(hours=25)

REDIRECT = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/"
BROKEN_TEXT = "ДОСЛІДЖЕННЯ-НЕ-ВДАЛОСЯ: можна попросити ще раз."
EXPIRED_TEXT = "ДОСЛІДЖЕННЯ-ЗАСТАРІЛО: Google його вже не тримає."


def flat(text: str) -> str:
    return " ".join(text.split())


def cfg_get(config: Any, name: str) -> Any:
    if config is None:
        return None
    if isinstance(config, Mapping):
        return config.get(name)
    return getattr(config, name, None)


# --- the Interactions double ---


class Runaway(BaseException):
    """The code under test polled far longer than any scenario allows."""


GET_LIMIT = 500


def interaction(
    iid: str,
    status: str,
    steps: Sequence[Mapping[str, Any]] = (),
    output_text: str | None = None,
    agent: str | None = None,
) -> Interaction:
    doc: dict[str, Any] = {
        "id": iid,
        "status": status,
        "created": "2026-11-18T11:27:38Z",
        "updated": "2026-11-18T11:35:00Z",
        "usage": {"total_input_tokens": 177, "total_output_tokens": 308, "total_tokens": 2129},
    }
    if steps:
        doc["steps"] = [dict(s) for s in steps]
    if output_text is not None:
        doc["output_text"] = output_text
    if agent is not None:
        doc["agent"] = agent
    return Interaction.model_validate(doc)


def user_step(text: str) -> dict[str, Any]:
    return {"type": "user_input", "content": [{"type": "text", "text": text}]}


def out_step(*texts: str, image: bool = False) -> dict[str, Any]:
    content: list[dict[str, Any]] = []
    if image:
        content.append({"type": "image", "mime_type": "image/png", "data": "aGk="})
    content += [{"type": "text", "text": t} for t in texts]
    return {"type": "model_output", "content": content}


def image_step() -> dict[str, Any]:
    return {"type": "model_output", "content": [{"type": "image", "mime_type": "image/png", "data": "aGk="}]}


def thought_step() -> dict[str, Any]:
    return {"type": "thought", "signature": "c2ln"}


def done_with(iid: str, *texts: str, agent: str | None = None) -> Interaction:
    """A completed interaction whose one model_output step holds `texts`; `output_text` is the last."""
    return interaction(iid, "completed", [out_step(*texts)], texts[-1] if texts else None, agent)


def not_found() -> NotFoundError:
    response = httpx.Response(404, request=httpx.Request("GET", "https://example.invalid/interactions/x"))
    return NotFoundError("Requested entity was not found.", response=response, body=None)


def bad_request(message: str = "Invalid interaction name") -> BadRequestError:
    response = httpx.Response(400, request=httpx.Request("POST", "https://example.invalid/interactions"))
    return BadRequestError(message, response=response, body=None)


def client_404() -> genai_errors.ClientError:
    return genai_errors.ClientError(
        404, {"error": {"code": 404, "message": "not found", "status": "NOT_FOUND"}}
    )


GetStep = Interaction | str | BaseException


class FakeInteractions:
    def __init__(
        self,
        scripts: Mapping[str, Sequence[GetStep]] | None = None,
        create_error: BaseException | None = None,
        on_create: Callable[[dict[str, Any], str], Sequence[GetStep] | None] | None = None,
    ) -> None:
        self.scripts: dict[str, list[GetStep]] = {k: list(v) for k, v in (scripts or {}).items()}
        self.create_error = create_error
        self.on_create = on_create
        self.creates: list[dict[str, Any]] = []
        self.gets: list[str] = []
        self.made: list[str] = []
        self.agent_of: dict[str, str] = {}
        self.lock = threading.Lock()

    def create(self, *args: Any, **kwargs: Any) -> Interaction:
        with self.lock:
            self.creates.append(dict(kwargs))
            n = len(self.creates)
        if self.create_error is not None:
            raise self.create_error
        iid = f"v1_made_{n}"
        if self.on_create is not None:
            planned = self.on_create(dict(kwargs), iid)
            if planned is not None:
                self.scripts[iid] = list(planned)
        self.made.append(iid)
        self.agent_of[iid] = str(kwargs.get("agent"))
        return interaction(iid, "in_progress", agent=str(kwargs.get("agent")))

    def get(self, id: str | None = None, *args: Any, **kwargs: Any) -> Interaction:
        iid = id if id is not None else (args[0] if args else kwargs.get("name"))
        assert isinstance(iid, str), (id, args, kwargs)
        with self.lock:
            self.gets.append(iid)
            if len(self.gets) > GET_LIMIT:
                raise Runaway(f"more than {GET_LIMIT} get calls")
        script = self.scripts.get(iid)
        if not script:
            raise AssertionError(f"get of an id the scenario did not plan: {iid!r}")
        step = script.pop(0) if len(script) > 1 else script[0]
        if isinstance(step, BaseException):
            raise step
        if isinstance(step, str):
            return interaction(iid, step)
        return step


@dataclass
class FakeClient:
    interactions: FakeInteractions


class Clock:
    def __init__(self, start: float = 1000.0) -> None:
        self.t = start
        self.start = start
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds

    @property
    def elapsed(self) -> float:
        return self.t - self.start


class Resolve:
    """`resolve`: a redirect link in `mapping` gives its address; any other address is given back."""

    def __init__(self, mapping: Mapping[str, str], delay_s: float = 0.0) -> None:
        self.mapping = dict(mapping)
        self.delay_s = delay_s
        self.calls: list[str] = []
        self.lock = threading.Lock()
        self.active = 0
        self.most = 0

    def __call__(self, url: str) -> str:
        with self.lock:
            self.calls.append(url)
            self.active += 1
            self.most = max(self.most, self.active)
        try:
            if self.delay_s:
                threading.Event().wait(self.delay_s)
            return self.mapping.get(url, url)
        finally:
            with self.lock:
                self.active -= 1


def gemini(
    scripts: Mapping[str, Sequence[GetStep]] | None = None,
    resolve: Callable[[str], str] | None = None,
    plan_timeout_s: float = 120.0,
    poll_s: float = 3.0,
    create_error: BaseException | None = None,
    on_create: Callable[[dict[str, Any], str], Sequence[GetStep] | None] | None = None,
) -> tuple[Any, FakeInteractions, Clock]:
    from thinkhow.platform.research import GeminiResearcher

    inter = FakeInteractions(scripts, create_error, on_create)
    clock = Clock()
    researcher = GeminiResearcher(
        FakeClient(inter),
        resolve if resolve is not None else Resolve({}),
        plan_timeout_s=plan_timeout_s,
        poll_s=poll_s,
        sleep=clock.sleep,
        clock=clock,
    )
    return researcher, inter, clock


def plan_answers(*steps: GetStep) -> Callable[[dict[str, Any], str], Sequence[GetStep]]:
    """`on_create`: every interaction created plays `steps` (the final one rebuilt with the new id)."""

    def answer(kwargs: dict[str, Any], iid: str) -> Sequence[GetStep]:
        out: list[GetStep] = []
        for s in steps:
            if isinstance(s, Interaction):
                out.append(s.model_copy(update={"id": iid}))
            else:
                out.append(s)
        return out

    return answer


# --- the Researcher and Collect doubles ---


class ResearchDown(Exception):
    """Raised as `ResearchUnavailable` would be — built in the test from the contract's class."""


def unavailable(message: str = "agent down") -> BaseException:
    from thinkhow.platform.research import ResearchUnavailable

    return ResearchUnavailable(message)


@dataclass
class FakeResearcher:
    plans: list[Planned | BaseException] = field(default_factory=list)
    starts: list[str | BaseException | Callable[[], str]] = field(default_factory=list)
    states: dict[str, Any] = field(default_factory=dict)
    calls: list[tuple[str, tuple[Any, ...]]] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def of(self, name: str) -> list[tuple[Any, ...]]:
        with self.lock:
            return [args for n, args in self.calls if n == name]

    def plan(self, brief: str, previous: str | None) -> Planned:
        with self.lock:
            self.calls.append(("plan", (brief, previous)))
            if not self.plans:
                raise AssertionError("plan was called and the scenario planned no plan")
            planned = self.plans.pop(0)
        if isinstance(planned, BaseException):
            raise planned
        return planned

    def start(self, plan_id: str, plan: str, brief: str, deepest: bool) -> str:
        with self.lock:
            self.calls.append(("start", (plan_id, plan, brief, deepest)))
            if not self.starts:
                raise AssertionError("start was called and the scenario planned no start")
            planned = self.starts.pop(0)
        if isinstance(planned, BaseException):
            raise planned
        if callable(planned):
            return planned()
        return planned

    def state(self, research_id: str) -> Any:
        with self.lock:
            self.calls.append(("state", (research_id,)))
            planned = self.states[research_id]
        if isinstance(planned, list):
            planned = planned.pop(0) if len(planned) > 1 else planned[0]
        if isinstance(planned, BaseException):
            raise planned
        return planned


class CollectDouble:
    """Per id a list of results; the last repeats. A callable is run (a side effect), then the next item."""

    def __init__(self, plan: Mapping[str, Sequence[Any]]) -> None:
        self.plan: dict[str, list[Any]] = {k: list(v) for k, v in plan.items()}
        self.calls: list[str] = []

    def __call__(self, research_id: str) -> Any:
        self.calls.append(research_id)
        items = self.plan.get(research_id)
        if not items:
            raise AssertionError(f"collect of an id the scenario did not plan: {research_id!r}")
        while items and callable(items[0]) and not isinstance(items[0], type):
            side = items.pop(0)
            side()
        result = items.pop(0) if len(items) > 1 else items[0]
        if isinstance(result, BaseException):
            raise result
        return result


# --- the model double ---

USAGE = pl.Usage(prompt_tokens=10, output_tokens=5, thought_tokens=0)
REV = pl.KnowledgeRev(rev=3, n=7)


@dataclass
class Stream:
    deltas: list[str]
    raw: str
    found: pl.Found | None = None


@dataclass
class Call:
    kind: str
    system: str
    contents: list[pl.Turn]

    @property
    def text(self) -> str:
        return "\n".join(t.text for t in self.contents)


def _kind(schema: Any) -> str:
    if isinstance(schema, type) and issubclass(schema, RouterAnswer):
        return "router"
    names = {c.__name__ for c in getattr(schema, "__mro__", ())}
    if "DeepIntro" in names:
        return "intro"
    if "DeepConsent" in names:
        return "consent"
    return "update"


@dataclass
class DraLlm:
    router: list[str | BaseException] = field(default_factory=list)
    intros: list[str | BaseException] = field(default_factory=list)
    consents: list[str | BaseException] = field(default_factory=list)
    updates: list[str | BaseException] = field(default_factory=list)
    streams: list[Stream | BaseException] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def of(self, kind: str) -> list[Call]:
        with self.lock:
            return [c for c in self.calls if c.kind == kind]

    def stream_json(
        self, system: str, contents: Sequence[pl.Turn], schema: type[BaseModel], rev: pl.KnowledgeRev | None
    ) -> Iterator[pl.ReplyDelta | pl.Done]:
        with self.lock:
            self.calls.append(Call("stream", system, list(contents)))
            if not self.streams:
                raise AssertionError("stream_json was called more times than the scenario planned")
            plan = self.streams.pop(0)
        return self._stream(plan)

    def _stream(self, plan: Stream | BaseException) -> Iterator[pl.ReplyDelta | pl.Done]:
        if isinstance(plan, BaseException):
            raise plan
        for d in plan.deltas:
            yield pl.ReplyDelta(text=d)
        yield pl.Done(plan.raw, USAGE, plan.found)

    def generate_json(
        self, system: str, contents: Sequence[pl.Turn], schema: type[Any], rev: pl.KnowledgeRev | None
    ) -> Any:
        kind = _kind(schema)
        with self.lock:
            self.calls.append(Call(kind, system, list(contents)))
            queue = {
                "router": self.router,
                "intro": self.intros,
                "consent": self.consents,
                "update": self.updates,
            }[kind]
            if not queue:
                raise AssertionError(
                    f"generate_json ({kind}) was called and the scenario planned no such call"
                )
            planned = queue.pop(0)
        if isinstance(planned, BaseException):
            raise planned
        return schema.model_validate_json(planned)

    def search_text(self, *args: Any, **kwargs: Any) -> Any:
        raise AssertionError("search_text is not part of the deep-research-agent scenarios")


def intro_raw(
    intro: str,
    started: str,
    failed: str,
    deepest: bool = False,
    question: str | None = None,
) -> str:
    return json.dumps(
        {"intro": intro, "started": started, "failed": failed, "deepest": deepest, "question": question},
        ensure_ascii=False,
    )


def consent_raw(answer: str) -> str:
    return json.dumps({"answer": answer})


ROUTER_REPLY = "РОУТЕР-КАЖЕ: цей текст роутера людина не бачить."


def router_deep(question: str) -> str:
    doc = json.loads(fa.router_raw("answer", reply=ROUTER_REPLY))
    doc["deep_question"] = question
    return json.dumps(doc, ensure_ascii=False)


def card_raw(reply_text: str, phase: str = "a_one", deep_question: str | None = None) -> str:
    return json.dumps(
        {
            "reply": reply_text,
            "current_phase_id": phase,
            "phase_exit_met": False,
            "map_updates": [],
            "deep_question": deep_question,
        },
        ensure_ascii=False,
    )


def fac(llm: DraLlm, researcher: Any) -> Any:
    from functools import partial

    from thinkhow.facilitation import respond

    return partial(respond, knowledge=rq.knowledge(), llm=llm, researcher=researcher)


# --- facilitation contexts ---

HISTORY = [
    Turn(role="user", text="Хочу продавати консалтинг у Німеччині."),
    Turn(role="model", text="Кому саме ви хочете продавати?"),
]
GOAL = MapItem(id="i1", type="goal", text="продавати консалтинг", turn="t1")


def context(
    text: str = "Досліди, будь ласка, ринок глибоко.",
    history: Sequence[Turn] = HISTORY,
    phase: str | None = "a_two",
    turn_no: int = 3,
    language: str | None = None,
    pending_deep: PendingDeep | None = None,
) -> FacilitationContext:
    return FacilitationContext(
        card_id="alpha",
        history=list(history),
        problem_map=ProblemMap(items=[GOAL], phase_id=phase, last_turn=turn_no - 1),
        turn_no=turn_no,
        text=text,
        language=language,
        routing=(),
        pending_deep=pending_deep,
    )


def pending(
    plan_id: str = "v1_plan_A",
    plan: str = "(1) Знайти, як Mittelstand купує консалтинг.\n(2) Знайти ціни.",
    question: str = "Як Mittelstand купує консалтинг?",
    deepest: bool = False,
    intro: str = "Ось план дослідження агента.",
    started: str = "Дослідження запущено — пишіть далі, звіт прийде сюди.",
    failed: str = "Не вдалося запустити дослідження; можна попросити пізніше.",
) -> PendingDeep:
    return PendingDeep(
        question=question,
        intro=intro,
        plan=plan,
        plan_id=plan_id,
        deepest=deepest,
        started=started,
        failed=failed,
    )


# --- the facilitate double ---


@dataclass
class Scripted:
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
            if isinstance(step, str):
                yield ReplyDelta(text=step)
            elif callable(step) and not isinstance(step, BaseModel):
                step()
            else:
                yield step


class Down(Exception):
    """The model failed inside the answer: workspace answers it with Failed."""


def upd(reply_text: str, phase: str | None = None) -> FacilitatorUpdate:
    return FacilitatorUpdate(reply=reply_text, current_phase_id=phase, phase_exit_met=False, map_updates=[])


def plain(text: str) -> list[Any]:
    return [text, upd(text)]


# --- the workspace side ---


class StorageBroke(Exception):
    """A failure of the storage while writing the conversation."""


class ArmedStorage(LocalStorage):
    """A `LocalStorage` whose writes of `conversation.md` raise once `armed` is set."""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.armed = False

    def write(self, bucket: Bucket, path: str, data: bytes, content_type: str) -> None:
        if self.armed and path.endswith("/conversation.md"):
            raise StorageBroke("disk gone")
        super().write(bucket, path, data, content_type)

    def create_if_absent(self, bucket: Bucket, path: str, data: bytes, content_type: str) -> bool:
        if self.armed and path.endswith("/conversation.md"):
            raise StorageBroke("disk gone")
        return super().create_if_absent(bucket, path, data, content_type)


def new_store(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path / "data")


def path_of(ref: TopicRef, name: str) -> str:
    return f"{ref.uid}/{ref.topic_id}/{name}"


def seed(
    store: LocalStorage,
    exchanges: Sequence[tuple[str, str]] = (("Хочу продавати консалтинг.", "Кому саме?"),),
    user: CurrentUser = ALICE,
    at: datetime = T0,
) -> TopicRef:
    ref = TopicRef(user.id, create_topic(store, user, "Тема", at))
    for ask, answer in exchanges:
        got = list(reply(store, Scripted([plain(answer)]), user, ref, ask, at))
        assert type(got[-1]).__name__ == "Answered", got[-1]
    return ref


def make_awaiting(
    store: LocalStorage, ref: TopicRef, ask: str, at: datetime = T0, user: CurrentUser = ALICE
) -> None:
    """The person's turn saved, the answer failed: the topic awaits an answer."""
    got = list(reply(store, Scripted([[Down("down")]]), user, ref, ask, at))
    assert type(got[-1]).__name__ == "Failed", got[-1]


def say(
    store: LocalStorage, facilitate: Any, ref: TopicRef, text: str, at: datetime = T0
) -> tuple[list[ReplyEvent], str]:
    got = list(reply(store, facilitate, ALICE, ref, text, at))
    return got, "".join(getattr(e, "text", "") for e in got if type(e).__name__ == "Delta")


def again(store: LocalStorage, facilitate: Any, ref: TopicRef, at: datetime = T0) -> list[ReplyEvent]:
    return list(retry(store, facilitate, ALICE, ref, at))


def read_raw(store: LocalStorage, ref: TopicRef, name: str) -> bytes | None:
    return store.read("users", path_of(ref, name))


def read_doc(store: LocalStorage, ref: TopicRef, name: str) -> Any:
    data = read_raw(store, ref, name)
    return None if data is None else json.loads(data)


def put_raw(store: LocalStorage, ref: TopicRef, name: str, data: bytes) -> None:
    store.write("users", path_of(ref, name), data, "application/json")


def record(
    rid: str, turn: int, question: str = "Як Mittelstand купує консалтинг?", deepest: bool = False
) -> dict[str, Any]:
    return {"id": rid, "turn": turn, "question": question, "deepest": deepest, "started_at": T0.isoformat()}


def put_running(store: LocalStorage, ref: TopicRef, records: Sequence[Mapping[str, Any]]) -> None:
    doc = {"researches": [dict(r) for r in records]}
    put_raw(store, ref, "deep_running.json", json.dumps(doc, ensure_ascii=False).encode())


def running_ids(store: LocalStorage, ref: TopicRef) -> list[str] | None:
    doc = read_doc(store, ref, "deep_running.json")
    if doc is None:
        return None
    return [r["id"] for r in doc["researches"]]


def add_running(store: LocalStorage, ref: TopicRef, rec: Mapping[str, Any]) -> None:
    """Another request (a «так») adds a record to deep_running.json."""
    doc = read_doc(store, ref, "deep_running.json") or {"researches": []}
    doc["researches"].append(dict(rec))
    put_raw(store, ref, "deep_running.json", json.dumps(doc, ensure_ascii=False).encode())


def put_pending(store: LocalStorage, ref: TopicRef, turn: int, p: PendingDeep) -> None:
    doc = {"turn": turn, "pending": p.model_dump(mode="json")}
    put_raw(store, ref, "deep_pending.json", json.dumps(doc, ensure_ascii=False).encode())


def turns(
    store: LocalStorage, ref: TopicRef, at: datetime = T0, user: CurrentUser = ALICE
) -> list[tuple[int, str, str]]:
    view = open_topic(store, user, ref, at)
    return [(t.no, t.role, t.text) for s in view.sessions for t in s.turns]


def sessions(store: LocalStorage, ref: TopicRef, at: datetime = T0) -> list[list[int]]:
    view = open_topic(store, ALICE, ref, at)
    return [[t.no for t in s.turns] for s in view.sessions]


def snapshot(store: LocalStorage, ref: TopicRef) -> dict[str, bytes]:
    """Every file of the topic, by path, with its bytes."""
    out: dict[str, bytes] = {}
    for p in store.list("users", f"{ref.uid}/{ref.topic_id}/"):
        data = store.read("users", p)
        if data is not None:
            out[p] = data
    return out


def research_entries(store: LocalStorage, ref: TopicRef) -> list[dict[str, Any]]:
    doc = read_doc(store, ref, "research.json")
    if doc is None:
        return []
    entries: list[dict[str, Any]] = doc["entries"]
    return entries


def put_research(store: LocalStorage, ref: TopicRef, entries: Sequence[Mapping[str, Any]]) -> None:
    doc = {"entries": [dict(e) for e in entries]}
    put_raw(store, ref, "research.json", json.dumps(doc, ensure_ascii=False).encode())


def install_logs(monkeypatch: Any, capsys: Any) -> Any:
    return rq.install_log_capture(monkeypatch, capsys)


def deliver(
    store: LocalStorage,
    collect: Any,
    ref: TopicRef,
    now: datetime,
    user: CurrentUser = ALICE,
) -> Any:
    from thinkhow.workspace import deliver_research

    return deliver_research(store, collect, user, ref, now, BROKEN_TEXT, EXPIRED_TEXT)


def ready(text: str, sources: Sequence[tuple[str, str]] = ()) -> Any:
    from thinkhow.facilitation.types import DeepReady, Source

    return DeepReady(text, tuple(Source(t, u) for t, u in sources))


def report(n: str) -> str:
    """A report text, unique per research, with one link."""
    return f"# Звіт {n}\n\nMittelstand бере консультантів за рекомендацією [cite: 1].\n\n1. [a.example](https://a.example/{n})"


def report_sources(n: str) -> list[dict[str, str]]:
    return [{"title": "a.example", "url": f"https://a.example/{n}"}]


def report_ready(n: str) -> Any:
    return ready(report(n), [("a.example", f"https://a.example/{n}")])
