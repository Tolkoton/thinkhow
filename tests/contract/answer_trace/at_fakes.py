"""Helpers for the answer-trace contract tests (slice tester; built from the contract, not the code).

The contract is `.engine/slices/answer-trace.md`. The module under test, `thinkhow.platform.trace`, is reached
through `tracing()`: until it is built, every test fails in its body on the assertion there.

- tracing / reset_tracing / configure: the module, its reset after every test, `configure` with tracing on.
- InMemory exporter helpers: `spans`, `named`, `one`, `parent_id`, `ancestors`, `attr_list`.
- RaisingExporter / HangingExporter: an export that raises, an export that waits until released.
- The scripted answer: `Plan` (router and card raw JSON by schema), `facilitate`, `answer`, `topic`,
  `files` (conversation.md, map.json, routing.json decisions with `trace_id` taken out).
- Gemini: a fake genai client for `VertexLlm` — `generate_content` answers `generate_raw`,
  `generate_content_stream` streams `stream_raw` (after `gate()`), `down=True` answers 503 each time.
- llm_calls: the `llm_call` lines of the captured stdout.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import sys
import threading
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
_FA = str(HERE.parent / "fact_answer")
if _FA not in sys.path:
    sys.path.insert(0, _FA)

fa: Any = importlib.import_module("fa_fakes")

from google.genai import errors, types  # noqa: E402
from opentelemetry.sdk.trace import ReadableSpan  # noqa: E402
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult  # noqa: E402
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from thinkhow.facilitation import respond  # noqa: E402
from thinkhow.facilitation.route import RouterAnswer  # noqa: E402
from thinkhow.facilitation.types import Facilitate  # noqa: E402
from thinkhow.platform import llm as pl  # noqa: E402
from thinkhow.platform.config import Settings  # noqa: E402
from thinkhow.platform.storage import LocalStorage  # noqa: E402
from thinkhow.workspace import TopicRef, create_topic, reply  # noqa: E402

TRACE_MODULE = "thinkhow.platform.trace"
PROJECT = "pocket-lawyer-431614"
ALICE = fa.ALICE
T0: datetime = fa.T0
HEX = set("0123456789abcdef")


# ------------------------------------------------------------------ the module under test


def tracing() -> Any:
    """`thinkhow.platform.trace`; the test fails here (an assertion, in its body) while it is not built."""
    found = importlib.util.find_spec(TRACE_MODULE)
    assert found is not None, f"{TRACE_MODULE} is not built yet (contract Seam: the new module)"
    return importlib.import_module(TRACE_MODULE)


def reset_tracing() -> None:
    if importlib.util.find_spec(TRACE_MODULE) is not None:
        importlib.import_module(TRACE_MODULE).reset()


def settings(trace: bool | None = True, local: bool = False, project: str = PROJECT) -> Settings:
    values: dict[str, Any] = {"local": local, "project": project}
    if trace is not None:
        values["trace"] = trace
    return Settings.model_validate(values)


def configure(exporter: SpanExporter, project: str = PROJECT) -> Any:
    """Tracing on (`trace=True`, not local) with the given exporter; returns the module."""
    tr = tracing()
    tr.configure(settings(True, False, project), exporter)
    return tr


def is_hex(value: object, length: int) -> bool:
    return isinstance(value, str) and len(value) == length and set(value) <= HEX


# ------------------------------------------------------------------ exporters and spans


class RaisingExporter(SpanExporter):
    def __init__(self) -> None:
        self.calls = 0

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        self.calls += 1
        raise RuntimeError("export is down (test double)")

    def shutdown(self) -> None:
        return None

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True


class HangingExporter(SpanExporter):
    """`export` waits until `release` is set (at most `limit_s`), then succeeds."""

    def __init__(self, limit_s: float = 30.0) -> None:
        self.release = threading.Event()
        self.entered = threading.Event()
        self.limit_s = limit_s

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        self.entered.set()
        self.release.wait(self.limit_s)
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        self.release.set()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True


def memory() -> InMemorySpanExporter:
    return InMemorySpanExporter()


def spans(exporter: InMemorySpanExporter) -> list[ReadableSpan]:
    return list(exporter.get_finished_spans())


def named(items: Sequence[ReadableSpan], name: str) -> list[ReadableSpan]:
    return [s for s in items if s.name == name]


def one(items: Sequence[ReadableSpan], name: str) -> ReadableSpan:
    got = named(items, name)
    assert len(got) == 1, f"exactly one span {name!r} expected, got {[s.name for s in items]}"
    return got[0]


def trace_of(s: ReadableSpan) -> int:
    assert s.context is not None
    value: int = s.context.trace_id
    return value


def span_id(s: ReadableSpan) -> int:
    assert s.context is not None
    value: int = s.context.span_id
    return value


def parent_id(s: ReadableSpan) -> int | None:
    return None if s.parent is None else s.parent.span_id


def ancestors(s: ReadableSpan, items: Sequence[ReadableSpan]) -> list[str]:
    """The names of the span's parents up to the root, nearest first (within `items`)."""
    by_id = {span_id(x): x for x in items}
    names: list[str] = []
    current = parent_id(s)
    while current is not None and current in by_id:
        names.append(by_id[current].name)
        current = parent_id(by_id[current])
    return names


def attrs(s: ReadableSpan) -> dict[str, Any]:
    return dict(s.attributes or {})


def attr_list(value: Any) -> list[str]:
    """A list attribute as a list: a sequence attribute, or a JSON array written as a string."""
    if isinstance(value, str):
        loaded = json.loads(value)
        assert isinstance(loaded, list), value
        return [str(x) for x in loaded]
    return [str(x) for x in value]


def hex32(trace_id: int) -> str:
    return format(trace_id, "032x")


def hex16(sid: int) -> str:
    return format(sid, "016x")


# ------------------------------------------------------------------ the scripted answer


def card_raw(
    reply_text: str = "Що для вас у цьому найважливіше?", phase: str = "a_one", exit_met: bool = False
) -> str:
    return json.dumps(
        {"reply": reply_text, "current_phase_id": phase, "phase_exit_met": exit_met, "map_updates": []},
        ensure_ascii=False,
    )


def choose(card_id: str = "alpha") -> str:
    raw: str = fa.router_raw("choose", card_id=card_id, why="людина обрала")
    return raw


def ask() -> str:
    raw: str = fa.router_raw("ask", reply="Що саме вас турбує?", why="треба уточнити")
    return raw


def offer(*ids: str) -> str:
    raw: str = fa.router_raw("offer", ids, None, "Ось два шляхи. Котрий ближчий?", "пропоную за профілем")
    return raw


@dataclass
class Plan:
    """A `ScriptedLlm` script: the router's schema gets `router`, any other schema gets `card`.
    `gate` runs before the card's answer; `fail_card` makes the card's call raise `LlmUnavailable`."""

    router: str = field(default_factory=choose)
    card: str = field(default_factory=card_raw)
    gate: Callable[[], object] | None = None
    fail_card: bool = False
    schemas: list[str] = field(default_factory=list)

    def __call__(self, system: str, contents: Sequence[pl.Turn], schema: type[BaseModel]) -> str:
        self.schemas.append(schema.__name__)
        if issubclass(schema, RouterAnswer):
            return self.router
        if self.gate is not None:
            self.gate()
        if self.fail_card:
            raise pl.LlmUnavailable("the card's model is down (test double)")
        return self.card


def facilitate(llm: Any) -> Facilitate:
    return partial(respond, knowledge=fa.knowledge(), llm=llm, researcher=None)


def scripted(plan: Plan) -> Facilitate:
    return facilitate(pl.ScriptedLlm(plan))


def store_at(path: Path) -> LocalStorage:
    return LocalStorage(path)


def topic(store: LocalStorage) -> TopicRef:
    return TopicRef(ALICE.id, create_topic(store, ALICE, "Тема", T0))


def answer(store: LocalStorage, fac: Facilitate, ref: TopicRef, text: str, now: datetime = T0) -> list[Any]:
    return list(reply(store, fac, ALICE, ref, text, now))


def path(ref: TopicRef, name: str) -> str:
    return f"{ref.uid}/{ref.topic_id}/{name}"


def routing_path(ref: TopicRef) -> str:
    return f"users/{ref.uid}/{ref.topic_id}/routing.json"


def raw_routing(store: LocalStorage, ref: TopicRef) -> bytes:
    data = store.read("users", path(ref, "routing.json"))
    assert data is not None, "routing.json was not written"
    return data


def decisions(store: LocalStorage, ref: TopicRef) -> list[dict[str, Any]]:
    doc = json.loads(raw_routing(store, ref))
    got: list[dict[str, Any]] = doc["decisions"]
    return got


def put_routing_bytes(store: LocalStorage, ref: TopicRef, data: bytes) -> None:
    store.write("users", path(ref, "routing.json"), data, "application/json")


def files(store: LocalStorage, ref: TopicRef) -> dict[str, Any]:
    """What an answer leaves in the topic, with routing's `trace_id` taken out (I1: «крім поля trace_id»)."""
    routing = store.read("users", path(ref, "routing.json"))
    plain = None
    if routing is not None:
        plain = [{k: v for k, v in d.items() if k != "trace_id"} for d in json.loads(routing)["decisions"]]
    return {
        "conversation.md": store.read("users", path(ref, "conversation.md")),
        "map.json": store.read("users", path(ref, "map.json")),
        "routing": plain,
    }


def roots(items: Sequence[ReadableSpan]) -> list[ReadableSpan]:
    return sorted(named(items, "reply"), key=lambda s: s.start_time or 0)


# ------------------------------------------------------------------ VertexLlm with a fake client

GENAI_USAGE = types.GenerateContentResponseUsageMetadata(
    prompt_token_count=11, candidates_token_count=7, thoughts_token_count=5
)


def _response(text: str, usage: Any = None) -> types.GenerateContentResponse:
    part = types.Part(text=text)
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[part]))], usage_metadata=usage
    )


def _down() -> errors.ServerError:
    return errors.ServerError(503, {"error": {"code": 503, "message": "fake 503", "status": "UNAVAILABLE"}})


@dataclass
class Gemini:
    generate_raw: str = ""
    stream_raw: str = ""
    down: bool = False
    gate: Callable[[], object] | None = None

    @property
    def models(self) -> Gemini:
        return self

    def generate_content(self, model: str, contents: Any, config: Any) -> types.GenerateContentResponse:
        if self.down:
            raise _down()
        return _response(self.generate_raw, GENAI_USAGE)

    def generate_content_stream(
        self, model: str, contents: Any, config: Any
    ) -> Iterator[types.GenerateContentResponse]:
        return self._chunks()

    def _chunks(self) -> Iterator[types.GenerateContentResponse]:
        if self.gate is not None:
            self.gate()
        if self.down:
            raise _down()
        half = len(self.stream_raw) // 2
        yield _response(self.stream_raw[:half])
        yield _response(self.stream_raw[half:], GENAI_USAGE)


def vertex(client: Gemini) -> pl.VertexLlm:
    return pl.VertexLlm(client, "gemini-4-argon", 300.0, 2, sleep=lambda s: None, clock=lambda: 0.0)


def llm_calls(out: str) -> list[dict[str, Any]]:
    return events(out, "llm_call")


def events(out: str, event: str) -> list[dict[str, Any]]:
    found = []
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if isinstance(obj, dict) and obj.get("event") == event:
                found.append(obj)
    return found
