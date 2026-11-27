"""Helpers for the research-in-conversation block (integration) tests. Slice tester, mode `block`; written
from `.engine/architecture/feature/research-in-conversation.md` and the public signatures, not the bodies.

The sealed helpers of the block's slices are reused as they are (their folders are put on `sys.path`):
`rdp_fakes` (research-deep: `DeepLlm`, the deep scenario, the agent double; it re-exports `rq` and `fa`) and
`skelweb_fakes` (the web app's identity, settings, SSE reader and page parser).

Superseded in part by deep-research-agent: «yes» starts the agent's research and the report comes later
through `deliver_research`, as its own model turn, collected with `deep.collect` over the researcher.

- facilitate: the product's composition of `Facilitate` — `respond` with knowledge, a model, a researcher.
- ReadyAgent / ready_agent: the research-deep agent double whose `state` is `Ready(rdp.REPORT)`.
- deliver: `deliver_research` over `deep.collect` of that researcher.
- say: one turn of the person through `workspace.reply`; the events and the text shown live.
- web_app: the real `create_app(Deps(...))` over a local folder, with the given facilitate.
- TwoArgLlm: an `Llm` written the way the sealed fakes are — `Done(raw, usage)` with two arguments and no
  `search_text` method at all.
"""

from __future__ import annotations

import importlib
import sys
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
for sibling in ("research_deep", "research_quick", "fact_answer", "skel_web"):
    path = str(HERE.parent / sibling)
    if path not in sys.path:
        sys.path.insert(0, path)

rdp: Any = importlib.import_module("rdp_fakes")
sw: Any = importlib.import_module("skelweb_fakes")
from fastapi.testclient import TestClient  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from thinkhow.facilitation import deep, respond  # noqa: E402
from thinkhow.facilitation.types import Facilitate  # noqa: E402
from thinkhow.knowledge import CurrentKnowledge  # noqa: E402
from thinkhow.platform import llm as pl  # noqa: E402
from thinkhow.platform.identity import IapIdentity  # noqa: E402
from thinkhow.platform.research import Planned, Ready, Researcher  # noqa: E402
from thinkhow.platform.speech import ScriptedSpeech  # noqa: E402
from thinkhow.platform.storage import LocalStorage  # noqa: E402
from thinkhow.web.server import Deps, create_app  # noqa: E402
from thinkhow.workspace import Delivery, Delta, TopicRef, deliver_research, open_topic, reply  # noqa: E402

__all__ = [
    "rdp",
    "sw",
    "rq",
    "fa",
    "ALICE",
    "T0",
    "LATER",
    "ReadyAgent",
    "TwoArgLlm",
    "WebApp",
    "deliver",
    "facilitate",
    "ready_agent",
    "last_model_text",
    "say",
    "web_app",
]

rq = rdp.rq
fa = rdp.fa
ALICE = rq.ALICE  # the same person id as skelweb_fakes.ALICE ("alice-1"), so H_ALICE logs her in
T0 = rq.T0
LATER = T0 + timedelta(minutes=10)


def facilitate(
    llm: Any, knowledge: CurrentKnowledge | None = None, researcher: Researcher | None = None
) -> Facilitate:
    return partial(
        respond,
        knowledge=knowledge if knowledge is not None else rq.knowledge(),
        llm=llm,
        researcher=researcher,
    )


@dataclass
class ReadyAgent:
    """The agent of the research-deep scenario (`rdp.AgentDouble` answers `plan` and `start`); its research is
    ready with `rdp.REPORT`."""

    inner: Any = field(
        default_factory=lambda: rdp.AgentDouble(
            plans=[Planned(rdp.PLAN_ID, rdp.PLAN)], starts=[rdp.RESEARCH_ID]
        )
    )
    states: list[str] = field(default_factory=list)

    def of(self, name: str) -> list[tuple[Any, ...]]:
        if name == "state":
            return [(i,) for i in self.states]
        got: list[tuple[Any, ...]] = self.inner.of(name)
        return got

    def plan(self, brief: str, previous: str | None) -> Planned:
        got: Planned = self.inner.plan(brief, previous)
        return got

    def start(self, plan_id: str, plan: str, brief: str, deepest: bool) -> str:
        got: str = self.inner.start(plan_id, plan, brief, deepest)
        return got

    def state(self, research_id: str) -> Ready:
        self.states.append(research_id)
        return Ready(rdp.REPORT)


def ready_agent() -> ReadyAgent:
    return ReadyAgent()


def deliver(store: LocalStorage, researcher: Researcher, ref: TopicRef, now: datetime = LATER) -> Delivery:
    return deliver_research(
        store,
        partial(deep.collect, researcher),
        ALICE,
        ref,
        now,
        "ДОСЛІДЖЕННЯ-НЕ-ВДАЛОСЯ",
        "ДОСЛІДЖЕННЯ-ЗАСТАРІЛО",
    )


def say(
    store: LocalStorage, fac: Facilitate, ref: TopicRef, text: str, now: datetime = T0
) -> tuple[list[Any], str]:
    got = list(reply(store, fac, ALICE, ref, text, now))
    return got, "".join(e.text for e in got if isinstance(e, Delta))


def last_model_text(store: LocalStorage, ref: TopicRef, now: datetime = T0) -> str:
    turns = [t for s in open_topic(store, ALICE, ref, now).sessions for t in s.turns]
    assert turns and turns[-1].role == "model", turns
    return turns[-1].text


@dataclass
class WebApp:
    client: TestClient
    storage: LocalStorage


def web_app(tmp_path: Path, fac: Facilitate, now: Callable[[], datetime] = lambda: T0) -> WebApp:
    store = LocalStorage(tmp_path / "data")
    deps = Deps(
        storage=store,
        identity=IapIdentity("aud-test", sw.verify_fake),
        settings=sw.settings_for(tmp_path),
        facilitate=fac,
        now=now,
        speech=ScriptedSpeech("(локальний режим) розпізнаний текст"),
    )
    return WebApp(TestClient(create_app(deps), raise_server_exceptions=False, follow_redirects=False), store)


USAGE = pl.Usage(prompt_tokens=10, output_tokens=5, thought_tokens=0)


@dataclass
class TwoArgLlm:
    """The shape of the sealed fakes: `Done(raw, usage)` built with two arguments, no `search_text`."""

    streams: list[tuple[list[str], str]] = field(default_factory=list)
    generate: list[str] = field(default_factory=list)
    kinds: list[str] = field(default_factory=list)

    def stream_json(
        self, system: str, contents: Sequence[pl.Turn], schema: type[BaseModel], rev: pl.KnowledgeRev | None
    ) -> Iterator[pl.ReplyDelta | pl.Done]:
        self.kinds.append("stream")
        deltas, raw = self.streams.pop(0)
        return self._stream(deltas, raw)

    def _stream(self, deltas: list[str], raw: str) -> Iterator[pl.ReplyDelta | pl.Done]:
        for d in deltas:
            yield pl.ReplyDelta(text=d)
        yield pl.Done(raw, USAGE)

    def generate_json(
        self, system: str, contents: Sequence[pl.Turn], schema: type[Any], rev: pl.KnowledgeRev | None
    ) -> Any:
        self.kinds.append("generate")
        return schema.model_validate_json(self.generate.pop(0))
