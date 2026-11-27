"""The Gemini Deep Research agent (deep-research-agent, ADR-0007): port, adapter, double.

The agent lives in Google: `plan` waits for its plan (seconds), `start` launches the research and returns
its id at once, `state` asks once how it is. Knows nothing of topics or conversations.
"""

import functools
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Protocol

from thinkhow.platform.config import Settings
from thinkhow.platform.links import GOOGLE_REDIRECT, httpx_head, resolve_link
from thinkhow.platform.log import log_event

AGENT = "deep-research-preview-04-2026"
AGENT_MAX = "deep-research-max-preview-04-2026"
START_INPUT = (
    "The plan is approved. Start the research; write the report in the language named in the request."
)
PLAN_MARKER = "**Research Plan:**"
RUNNING = ("in_progress", "queued")
RESOLVE_THREADS = 8
REDIRECT_LINK = re.compile(re.escape(GOOGLE_REDIRECT) + r"[^\s()\"<>\]]+")


@dataclass(frozen=True)
class Planned:
    id: str
    text: str


@dataclass(frozen=True)
class Running:
    pass


@dataclass(frozen=True)
class Ready:
    text: str


@dataclass(frozen=True)
class Broken:
    reason: str


ResearchState = Running | Ready | Broken


class ResearchUnavailable(Exception):
    """The agent did not answer as it should: its call failed, ended badly or took too long."""


class Researcher(Protocol):
    def plan(self, brief: str, previous: str | None) -> Planned: ...

    def start(self, plan_id: str, plan: str, brief: str, deepest: bool) -> str: ...

    def state(self, research_id: str) -> ResearchState: ...


class GeminiResearcher:
    """The agent through the Gemini API's Interactions (`client.interactions`)."""

    def __init__(
        self,
        client: Any,
        resolve: Callable[[str], str],
        plan_timeout_s: float = 120.0,
        poll_s: float = 3.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._resolve = resolve
        self._plan_timeout_s = plan_timeout_s
        self._poll_s = poll_s
        self._sleep = sleep
        self._clock = clock

    def plan(self, brief: str, previous: str | None) -> Planned:
        """Flow: create the planning interaction → wait for its end by `get` → the plan after its marker."""
        kwargs: dict[str, Any] = {}
        if previous is not None:
            kwargs["previous_interaction_id"] = previous
        made = self._create(AGENT, brief, collaborative=True, **kwargs)
        done = self._wait(str(made.id))
        text = _plan_text(_joined_text(done))  # trimmed: blank is empty
        if not text:
            raise ResearchUnavailable("the agent gave an empty plan")
        return Planned(str(made.id), text)

    def start(self, plan_id: str, plan: str, brief: str, deepest: bool) -> str:
        """The approved plan launched in Google; its id at once, nothing awaited."""
        if deepest:
            text = f"{brief}\n\n[Approved research plan]\n{plan}\n\n{START_INPUT}"
            made = self._create(AGENT_MAX, text, collaborative=False)
        else:
            made = self._create(AGENT, START_INPUT, collaborative=False, previous_interaction_id=plan_id)
        return str(made.id)

    def state(self, research_id: str) -> ResearchState:
        """One `get`: running, ready with its text (links resolved), or broken (every other status)."""
        try:
            got = self._client.interactions.get(id=research_id)
        except Exception as exc:
            if _not_found(exc):
                return Broken("not_found")
            raise ResearchUnavailable(f"{type(exc).__name__} asking for the research") from exc
        status = str(getattr(got, "status", ""))
        if status in RUNNING:
            return Running()
        _log_finished(got, status)
        if status != "completed":
            return Broken(status)
        text = _joined_text(got)
        if not text.strip():
            return Broken("empty")
        return Ready(_resolved(text, self._resolve))

    def _create(self, agent: str, text: str, collaborative: bool, **extra: Any) -> Any:
        config = {"type": "deep-research", "collaborative_planning": collaborative, "visualization": "off"}
        try:
            return self._client.interactions.create(
                agent=agent, input=text, agent_config=config, background=True, store=True, **extra
            )
        except Exception as exc:
            raise ResearchUnavailable(f"{type(exc).__name__} creating the interaction") from exc

    def _wait(self, interaction_id: str) -> Any:
        """`get` until the interaction leaves the running statuses, at most `plan_timeout_s`."""
        deadline = self._clock() + self._plan_timeout_s
        while True:
            try:
                got = self._client.interactions.get(id=interaction_id)
            except Exception as exc:
                raise ResearchUnavailable(f"{type(exc).__name__} waiting for the plan") from exc
            status = str(getattr(got, "status", ""))
            if status == "completed":
                return got
            if status not in RUNNING:
                raise ResearchUnavailable(f"the plan ended {status!r}")
            if self._clock() >= deadline:
                raise ResearchUnavailable("the plan took longer than plan_timeout_s")
            self._sleep(self._poll_s)


@dataclass
class ScriptedResearcher:
    """The double of local mode and tests: a plan from the brief's first line, every research ready."""

    calls: list[tuple[str, tuple[Any, ...]]] = field(default_factory=list)

    def plan(self, brief: str, previous: str | None) -> Planned:
        self.calls.append(("plan", (brief, previous)))
        first = next((line.strip() for line in brief.splitlines() if line.strip()), "")
        return Planned(f"local-plan-{len(self.calls)}", f"(1) {first}")

    def start(self, plan_id: str, plan: str, brief: str, deepest: bool) -> str:
        self.calls.append(("start", (plan_id, plan, brief, deepest)))
        return f"local-research-{len(self.calls)}"

    def state(self, research_id: str) -> ResearchState:
        self.calls.append(("state", (research_id,)))
        return Ready(SCRIPTED_REPORT)


SCRIPTED_REPORT = "Місцевий звіт дослідження (без Google).\n\n1. [example.com](https://example.com/)"


def make_researcher(settings: Settings) -> Researcher | None:
    """Local → the double; no key → none (no deep research, Q10); otherwise the agent with the key."""
    if settings.local:
        return ScriptedResearcher()
    if not settings.gemini_api_key:
        return None
    from google import genai

    client = genai.Client(api_key=settings.gemini_api_key)
    return GeminiResearcher(client, functools.partial(resolve_link, head=httpx_head))


def _joined_text(got: Any) -> str:
    """The text parts of every `model_output` step, in order, joined (`output_text` is only the last)."""
    parts: list[str] = []
    for step in getattr(got, "steps", None) or []:
        if getattr(step, "type", None) != "model_output":
            continue
        for part in getattr(step, "content", None) or []:
            text = getattr(part, "text", None) if getattr(part, "type", None) == "text" else None
            if text:
                parts.append(text)
    return "".join(parts)


def _plan_text(text: str) -> str:
    """The part after the LAST plan marker (the input is echoed before it), trimmed; no marker → all."""
    return text.rpartition(PLAN_MARKER)[2].strip()


def _resolved(text: str, resolve: Callable[[str], str]) -> str:
    """Every redirect link resolved in parallel and replaced; `(`/`)` escaped for the page's link pattern."""
    links = list(dict.fromkeys(REDIRECT_LINK.findall(text)))
    if not links:
        return text
    with ThreadPoolExecutor(max_workers=min(RESOLVE_THREADS, len(links))) as pool:
        urls = list(pool.map(resolve, links))
    found = {link: url.replace("(", "%28").replace(")", "%29") for link, url in zip(links, urls, strict=True)}
    return REDIRECT_LINK.sub(lambda m: found[m.group(0)], text)


def _not_found(exc: Exception) -> bool:
    """Either family of the SDK's errors saying 404 (`status_code` or `code`, PR9)."""
    return 404 in (getattr(exc, "status_code", None), getattr(exc, "code", None))


def _log_finished(got: Any, status: str) -> None:
    usage = getattr(got, "usage", None)
    log_event(
        "deep_research_finished",
        id=str(getattr(got, "id", "")),
        agent=str(getattr(got, "agent", None) or ""),
        status=status,
        usage=_plain(usage),
        created=_iso(getattr(got, "created", None)),
        updated=_iso(getattr(got, "updated", None)),
    )


def _plain(usage: Any) -> Any:
    dump = getattr(usage, "model_dump", None)
    return dump(exclude_none=True) if callable(dump) else usage


def _iso(value: Any) -> str | None:
    if isinstance(value, datetime):
        return (
            value.strftime("%Y-%m-%dT%H:%M:%SZ") if value.utcoffset() == timedelta(0) else value.isoformat()
        )
    return None if value is None else str(value)
