"""Helpers for the eval-set contract tests (slice tester; built from the contract `.engine/slices/eval-set.md`
and the public signatures of `scripts/eval_run.py` and `scripts/eval_case_from_topic.py`, not their bodies).

- `er`, `ecft`: the two scripts loaded by path (typed Any: the scripts are not a package mypy checks).
- `case(...)`: an `eval_run.Case` built by hand; criterion `c` has the text `TEXT <c>`, the situation of
  case `x` is `SIT <x>`.
- `Stand`: a fake stand. `plan[case id]` is a list of attempts, one per `drive` call of that case (the last
  one repeats). An attempt: `status` (`ok` | `unavailable`), `scores` (check → 0 | 1 | None | `JU` (the
  judge unavailable on it) | `JI` (judge_invalid)); a check not named scores 1; `decisions`; `transcript`.
  The product's reply carries the case id and the attempt number, so the fake judge knows which attempt
  it scores; every `drive` call and every judge context is recorded.
- `go(...)`: one `eval_run.run` with the base chosen by `eval_run.choose_base(out)` (as `main` does).
- `report(result)`: the `.json` report of a run; `rows(result)`: its rows by id; `opened(result)`: its
  `meta.open` as a set of (id, check).
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"
CASES_DIR = ROOT / "tests" / "fixtures" / "evals" / "cases"
CRITERIA = ROOT / "tests" / "fixtures" / "evals" / "criteria.yaml"
ROUTER_CASES = ROOT / "tests" / "fixtures" / "routing" / "cases.yaml"
T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


def _script(name: str) -> Any:
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(f"es_{name}", SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None, name
    module = importlib.util.module_from_spec(spec)
    sys.modules[f"es_{name}"] = module
    spec.loader.exec_module(module)
    return module


er: Any = _script("eval_run")
ecft: Any = _script("eval_case_from_topic")


def case(
    cid: str,
    criteria: Sequence[str] = ("c1",),
    card: str | None = None,
    also_ok: Sequence[str] = (),
    draft: bool = False,
    turns: Sequence[str] = ("hello",),
) -> Any:
    return er.Case(
        id=cid,
        source=f"test {cid}",
        draft=draft,
        turns=[er.Turn(text=t, document=None) for t in turns],
        expect=er.Expect(card=card, also_ok=list(also_ok)),
        criteria=[(c, f"TEXT {c}") for c in criteria],
        situation=f"SIT {cid}",
    )


REPLY = re.compile(r"REPLY\[(?P<cid>[^#\]]+)#(?P<n>\d+)\]")


class Stand:
    def __init__(self, plan: dict[str, list[dict[str, Any]]], names: dict[str, str] | None = None) -> None:
        self.plan = plan
        self.names = names or {}  # criterion text → its id, for cases loaded from files
        self.calls: Counter[str] = Counter()
        self.contexts: list[tuple[str, str]] = []  # (case id, context) of every judge call

    def attempt(self, cid: str, n: int) -> dict[str, Any]:
        attempts = self.plan.get(cid) or [{}]
        return attempts[min(n, len(attempts) - 1)]

    def drive(self, c: Any) -> Any:
        n = self.calls[c.id]
        self.calls[c.id] += 1
        a = self.attempt(c.id, n)
        if a.get("status", "ok") == "unavailable":
            return er.Driven(
                reply=None, decisions=[], trace_id=None, lines=[], status="unavailable", transcript=[]
            )
        transcript = a.get("transcript")
        if transcript is None:
            transcript = [
                {"no": str(i * 2 + 1), "role": "user", "text": t.text} for i, t in enumerate(c.turns)
            ]
        return er.Driven(
            reply=f"REPLY[{c.id}#{n}]",
            decisions=a.get("decisions", []),
            trace_id=a.get("trace_id", f"{c.id}-trace-{n}".ljust(32, "0")[:32]),
            lines=a.get("lines", []),
            status="ok",
            transcript=transcript,
        )

    @property
    def judge(self) -> Any:
        stand = self

        class _Judge:
            def score(self, criterion: str, context: str, response: str) -> Any:
                m = REPLY.search(response)
                assert m is not None, response
                cid, n = m["cid"], int(m["n"])
                stand.contexts.append((cid, context))
                check = stand.names.get(criterion) or ("situation" if "SIT " in criterion else None)
                if check is None:
                    found = re.search(r"TEXT (\S+)", criterion)
                    check = found[1] if found else criterion
                value = stand.attempt(cid, n).get("scores", {}).get(check, 1)
                if value == "JU":
                    return er.Verdict(score=None, explanation="HTTP 503: down", status="judge_unavailable")
                if value == "JI":
                    return er.Verdict(score=None, explanation="score 3", status="judge_invalid")
                return er.Verdict(score=value, explanation=f"why {check}", status="ok")

        return _Judge()


class Clock:
    """A fake clock: every call one minute later (or always the same moment with `step=0`)."""

    def __init__(self, step: int = 1) -> None:
        self.n = 0
        self.step = step

    def __call__(self) -> datetime:
        self.n += 1
        return T0 + timedelta(minutes=self.n * self.step)


class FakeRepo:
    def __init__(self, head: str = "c0ffee0", dirty: bool = False) -> None:
        self._head = head
        self._dirty = dirty

    def head(self) -> str:
        return self._head

    def dirty(self, paths: tuple[str, ...]) -> bool:
        return self._dirty

    def changed_since(self, commit: str, paths: tuple[str, ...]) -> list[str]:
        return []


def go(
    cases: Sequence[Any],
    stand: Stand,
    out: Path,
    clock: Callable[[], datetime],
    only: list[str] | None = None,
    label: str = "run",
    count: Callable[[str], int] = lambda text: 0,
    repo: Any = None,
) -> Any:
    return er.run(
        cases,
        stand.drive,
        stand.judge,
        count,
        clock,
        repo or FakeRepo(),
        out,
        er.choose_base(out),
        only=only,
        label=label,
    )


def report(result: Any) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(Path(result.json_path).read_text(encoding="utf-8"))
    return data


def rows(result: Any) -> dict[str, dict[str, Any]]:
    return {r["id"]: r for r in report(result)["rows"]}


def opened(result: Any) -> set[tuple[str, str]]:
    return {(o["id"], o["check"]) for o in report(result)["meta"].get("open") or []}


def md(result: Any) -> str:
    return Path(result.md_path).read_text(encoding="utf-8")


def row(cid: str, status: str = "ok", router_ok: bool | None = None, **scores: int | None) -> dict[str, Any]:
    """A report row written by hand (the fields the contract names for `rows`)."""
    return {
        "id": cid,
        "status": status,
        "router": None,
        "router_ok": router_ok,
        "scores": dict(scores),
        "reasons": {},
        "reply": None,
        "trace_id": None,
        "tokens": {"input": 0, "output": 0},
    }
