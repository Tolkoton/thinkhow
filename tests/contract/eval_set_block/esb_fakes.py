"""Helpers for the block tests of feature eval-tracing (slice tester, mode `block`): the one connection
between its two slices — the trace id that `eval_run`'s stand takes from `routing.json` and the
`llm_call` lines the answer-trace slice writes. Built from `.engine/slices/eval-set.md`,
`.engine/slices/answer-trace.md` and the public signatures (`eval_run.stand`,
`eval_run.run`, `Driven`, `Verdict`), not the bodies.

- `offline(monkeypatch)`: the real stand (`eval_run.stand()`) with no network — `google.genai.Client` is a
  fake Gemini (the router chooses `five-whys`, the card streams «Відповідь продукту N», N counting the card's
  calls), the OTLP exporter keeps the spans in a list instead of sending them, ADC is anonymous.
- `two_turns(cid, card, criteria, turns)`: a case built by hand, two person turns unless `turns` says.
  The router runs on the topic's first turn; on the second the chosen card goes on (no new decision).
- `Judge`: a fake judge that scores 1 and records every (criterion, context, response).
"""

from __future__ import annotations

import importlib.util
import json
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from google import genai
from google.auth import credentials as ga_credentials
from google.genai import types
from opentelemetry.exporter.otlp.proto.http import trace_exporter
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExportResult

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"
CARD = "five-whys"
PHASE = "phase_1_define_problem"  # the first phase of cards/five-whys.yaml
PERSON = ("Мене звільнили з роботи вчора, не розумію чому.", "А що мені робити далі?")
T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


def _script(name: str) -> Any:
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(f"esb_{name}", SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None, name
    module = importlib.util.module_from_spec(spec)
    sys.modules[f"esb_{name}"] = module
    spec.loader.exec_module(module)
    return module


er: Any = _script("eval_run")


def router_raw() -> str:
    return json.dumps(
        {
            "action": "choose",
            "profile": {
                "intent": "understand_situation",
                "structuredness": "well_structured",
                "reversibility": "unclear",
                "stakes": "low",
                "data": "data_rich",
                "options": "unclear",
                "emotion": "neutral_analytical",
                "social": "individual_personal",
            },
            "candidates": [],
            "card_id": CARD,
            "reply": None,
            "why": "людина описала, що сталося",
        },
        ensure_ascii=False,
    )


def card_raw(n: int) -> str:
    return json.dumps(
        {
            "reply": f"Відповідь продукту {n}",
            "current_phase_id": PHASE,
            "phase_exit_met": False,
            "map_updates": [],
        },
        ensure_ascii=False,
    )


def _response(text: str, usage: Any = None) -> types.GenerateContentResponse:
    part = types.Part(text=text)
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[part]))], usage_metadata=usage
    )


USAGE = types.GenerateContentResponseUsageMetadata(prompt_token_count=11, candidates_token_count=7)


@dataclass
class _Tokens:
    total_tokens: int = 5


@dataclass
class Model:
    """The fake `client.models` shared by every client the stand builds."""

    cards: int = 0
    routers: int = 0

    def generate_content(self, model: str, contents: Any, config: Any) -> types.GenerateContentResponse:
        self.routers += 1
        return _response(router_raw(), USAGE)

    def generate_content_stream(self, model: str, contents: Any, config: Any) -> Iterator[Any]:
        self.cards += 1
        raw = card_raw(self.cards)
        half = len(raw) // 2
        return iter([_response(raw[:half]), _response(raw[half:], USAGE)])

    def count_tokens(self, model: str, contents: Any, config: Any = None) -> _Tokens:
        return _Tokens()


@dataclass
class Offline:
    model: Model = field(default_factory=Model)
    spans: list[ReadableSpan] = field(default_factory=list)

    def replies(self) -> list[ReadableSpan]:
        """The `reply` root spans in the order they started."""
        return sorted((s for s in self.spans if s.name == "reply"), key=lambda s: s.start_time or 0)

    def in_trace(self, trace_hex: str, name: str) -> list[ReadableSpan]:
        return [s for s in self.spans if s.name == name and hex32(s) == trace_hex]


def hex32(s: ReadableSpan) -> str:
    assert s.context is not None
    return format(s.context.trace_id, "032x")


def offline(monkeypatch: pytest.MonkeyPatch) -> Offline:
    state = Offline()

    class FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.models = state.model

    def export(self: Any, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        state.spans.extend(spans)
        return SpanExportResult.SUCCESS

    def adc(*args: Any, **kwargs: Any) -> tuple[Any, str]:
        anonymous: Any = ga_credentials.AnonymousCredentials  # google-auth ships it untyped
        return anonymous(), "pocket-lawyer-431614"

    monkeypatch.setattr(genai, "Client", FakeClient)
    monkeypatch.setattr(trace_exporter.OTLPSpanExporter, "export", export)
    monkeypatch.setattr("google.auth.default", adc)
    return state


def two_turns(
    cid: str, card: str | None = CARD, criteria: Sequence[str] = ("c1",), turns: Sequence[str] = PERSON
) -> Any:
    return er.Case(
        id=cid,
        source=f"block test {cid}",
        draft=False,
        turns=[er.Turn(text=t, document=None) for t in turns],
        expect=er.Expect(card=card, also_ok=[]),
        criteria=[(c, f"TEXT {c}") for c in criteria],
        situation=f"SIT {cid}",
    )


class Judge:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str]] = []

    def score(self, criterion: str, context: str, response: str) -> Any:
        self.calls.append((criterion, context, response))
        return er.Verdict(score=1, explanation="виконано", status="ok")


class Repo:
    def head(self) -> str:
        return "c0ffee0"

    def dirty(self, paths: tuple[str, ...]) -> bool:
        return False

    def changed_since(self, commit: str, paths: tuple[str, ...]) -> list[str]:
        return []


class Clock:
    def __init__(self) -> None:
        self.n = 0

    def __call__(self) -> datetime:
        self.n += 1
        return T0 + timedelta(minutes=self.n)


def report(result: Any) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(Path(result.json_path).read_text(encoding="utf-8"))
    return data


def md(result: Any) -> str:
    return Path(result.md_path).read_text(encoding="utf-8")


def is_hex32(value: object) -> bool:
    return isinstance(value, str) and len(value) == 32 and set(value) <= set("0123456789abcdef")
