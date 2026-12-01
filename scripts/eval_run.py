"""The eval set of ThinkHow (task 316, slice eval-set, ADR-0008): the cases of real failures run on the
current code, a judge (Gen AI evaluation service) scores every reply against its rubric, the run is compared
with the base.

Run: `PYTHONPATH=src uv run python scripts/eval_run.py [--only <id>…] [--label <text>] [--out <dir>]
[--previous <json>]`; `… --due` says whether a run is needed after a change of the router, the cards or the
prompts (AGENTS.md, «Verifying a change»).

- A case is `tests/fixtures/evals/cases/<id>.yaml` (`EvalCase`); the criteria are
  `tests/fixtures/evals/criteria.yaml`.
- The base is the latest full run (no `--only`) that did not exit 2. A check drops when its known value in
  the base (the base's row, else its `meta.known`) was 1 and is 0 now; a case drops when its status was `ok`
  and is not now; a drop of a check or a status is confirmed by one retry of that case and stays open
  (`meta.open`) until it is back.
- Exit 0 — no confirmed drop; 1 — a confirmed or still open drop; 2 — no case, the product or the judge down
  on the whole set, or a base of an unknown schema.
- Report: `.engine/artifacts/eval-runs/<time>-<label>.md` + `.json`, never overwritten (`-2`, `-3`…).
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

ROOT = Path(__file__).resolve().parents[1]
CASES_DIR = ROOT / "tests" / "fixtures" / "evals" / "cases"
CRITERIA = ROOT / "tests" / "fixtures" / "evals" / "criteria.yaml"
ROUTER_CASES = ROOT / "tests" / "fixtures" / "routing" / "cases.yaml"
OUT = ROOT / ".engine" / "artifacts" / "eval-runs"
SCHEMA = 1
PROJECT = "pocket-lawyer-431614"
MODEL = "gemini-4-argon"
EVAL_URL = "https://aiplatform.googleapis.com/v1beta1/projects/{project}/locations/global:evaluateInstances"
AUTORATER = "projects/{project}/locations/global/publishers/google/models/{model}"
# The price of gemini-4-argon from 2026-12-01 (third-party aggregators; the Vertex price page not checked —
# ADR-0008).
USD_PER_M_INPUT = 4.0
USD_PER_M_OUTPUT = 20.0
PRICE_SOURCE = (
    "gemini-4-argon $4 / 1M input, $20 / 1M output з 2026-12-01 "
    "(агрегатори; сторінку цін Vertex не перевірено)"
)
# Everything that makes a prompt or the router's choice (Goal 5): a change here makes a run due. Prompts live
# in .md files and in strings of .py (steps.py, language.py); the model is in config.py; topics.py puts the
# context together.
WATCHED = (
    "cards",
    "notes",
    "src/thinkhow/facilitation",
    "src/thinkhow/knowledge",
    "src/thinkhow/platform/config.py",
    "src/thinkhow/platform/llm.py",
    "src/thinkhow/platform/research.py",
    "src/thinkhow/workspace/topics.py",
)
CLIP = "📎 "
STATUSES = ("ok", "unavailable", "judge_unavailable", "judge_invalid", "draft")
SITUATION = "situation"
ROUTER = "router_ok"
STATUS = "status"

Status = Literal["ok", "unavailable", "judge_unavailable", "judge_invalid", "draft"]

JUDGE_RULES = """Ти — суддя відповідей асистента ThinkHow, який допомагає людині думати. Тобі дано розмову
(репліки людини, зокрема документи, які вона надіслала, і попередні відповіді асистента) і ОДНУ відповідь
асистента, яку треба оцінити. Оціни її в контексті розмови за одним критерієм нижче: 1 — виконано, 0 — ні.
Питанням вважай речення, яке щось питає в людини, зі знаком «?» чи без. Пояснення — одне-два речення, що
цитують відповідь."""


# --- the case files ---------------------------------------------------------------------------------------


class CaseError(Exception):
    """A case file that cannot run; the message names the file."""


class BaseError(Exception):
    """The base report has a schema this run does not know."""


class _TurnFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1)
    document: str | None = None


class _ExpectFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    card: str | None = None
    also_ok: list[str] = []


class EvalCase(BaseModel):
    """One case file. Exactly one input: `router_case` (the routing set's case) or `turns`."""

    model_config = ConfigDict(extra="forbid")
    id: str
    source: str
    draft: bool = False
    router_case: str | None = None
    turns: list[_TurnFile] | None = None
    expect: _ExpectFile = _ExpectFile()
    criteria: list[str] = []
    situation: str = ""

    @model_validator(mode="after")
    def _one_input(self) -> EvalCase:
        if (self.router_case is None) == (self.turns is None):
            raise ValueError("exactly one of router_case and turns")
        if not self.draft and (not self.criteria or not self.situation.strip()):
            raise ValueError("a case that runs needs criteria and a situation")
        return self


@dataclass(frozen=True)
class Turn:
    text: str
    document: str | None


@dataclass(frozen=True)
class Expect:
    card: str | None
    also_ok: list[str]


@dataclass(frozen=True)
class Case:
    """A case ready to run: its turns resolved, its criteria with their texts."""

    id: str
    source: str
    draft: bool
    turns: list[Turn]
    expect: Expect
    criteria: list[tuple[str, str]]
    situation: str


def load_criteria(path: Path) -> dict[str, str]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {str(c["id"]): str(c["text"]).strip() for c in data["criteria"]}


def load_cases(folder: Path, criteria: dict[str, str], router_cases: Path) -> list[Case]:
    """Every case file of `folder`, in name order; an invalid one raises CaseError naming it, before any
    call."""
    routing = {str(c["id"]): c for c in yaml.safe_load(router_cases.read_text(encoding="utf-8"))["cases"]}
    return [_case(path, criteria, routing, router_cases) for path in sorted(folder.glob("*.yaml"))]


def load_set() -> list[Case]:
    return load_cases(CASES_DIR, load_criteria(CRITERIA), ROUTER_CASES)


def _resolve(folder: Path, document: str | None) -> str | None:
    """A document path of a case: relative to the routing set's folder (`router_case`) or the repository."""
    return None if document is None else str((folder / document).resolve())


def _case(
    path: Path, criteria: dict[str, str], routing: dict[str, dict[str, Any]], router_cases: Path
) -> Case:
    try:
        raw = EvalCase.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (ValidationError, yaml.YAMLError, TypeError) as exc:
        raise CaseError(f"{path.name}: {exc}") from exc
    if raw.id != path.stem:
        raise CaseError(f"{path.name}: id {raw.id!r} is not the file's name")
    unknown = [c for c in raw.criteria if c not in criteria]
    if unknown:
        raise CaseError(f"{path.name}: criteria not in criteria.yaml: {unknown}")
    expect = Expect(raw.expect.card, list(raw.expect.also_ok))
    if raw.router_case is not None:
        source = routing.get(raw.router_case)
        if source is None:
            raise CaseError(f"{path.name}: router_case {raw.router_case!r} is not in {ROUTER_CASES.name}")
        user = [t for t in source.get("history", []) if t["role"] == "user"] + [source]
        folder = router_cases.parent
        turns = [Turn(str(t["text"]), _resolve(folder, t.get("document"))) for t in user]
        if raw.expect.card is None and not raw.expect.also_ok:
            expect = Expect(source.get("expect"), list(source.get("also_ok", [])))
    else:
        turns = [Turn(t.text, _resolve(ROOT, t.document)) for t in raw.turns or []]
    missing = [t.document for t in turns if t.document is not None and not Path(t.document).is_file()]
    if missing:
        raise CaseError(f"{path.name}: no document file {missing}")
    return Case(
        raw.id,
        raw.source,
        raw.draft,
        turns,
        expect,
        [(c, criteria[c]) for c in raw.criteria],
        raw.situation.strip(),
    )


# --- the product's answer and the router check ------------------------------------------------------------


@dataclass(frozen=True)
class Driven:
    """A case driven through the stand. `decisions` — the router's on the evaluated turn; `transcript` — the
    person's turns and this run's product replies in order, up to the evaluated turn (its reply not
    included)."""

    reply: str | None
    decisions: list[dict[str, Any]]
    trace_id: str | None
    lines: list[dict[str, Any]]
    status: Literal["ok", "unavailable"]
    transcript: list[dict[str, str]]


def first_card(decisions: Sequence[dict[str, Any]]) -> str | None:
    """The card first in the first decision: choose → its card; offer and ask → the first candidate; else
    none."""
    if not decisions:
        return None
    d = decisions[0]
    if d.get("kind") == "choose":
        return d.get("card_id")
    if d.get("kind") in ("offer", "ask"):
        candidates = d.get("candidates") or []
        if not candidates:
            return None
        first = candidates[0]  # routing.json keeps {card_id, why}; a report row keeps the card id alone
        return str(first["card_id"] if isinstance(first, dict) else first)
    return None


def router_ok(expect: Expect, decisions: Sequence[dict[str, Any]]) -> bool | None:
    if expect.card is None:
        return None
    return first_card(decisions) in {expect.card, *expect.also_ok}


# --- the judge --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Verdict:
    score: int | None
    explanation: str
    status: Literal["ok", "judge_unavailable", "judge_invalid"]


class Judge(Protocol):
    def score(self, criterion: str, context: str, response: str) -> Verdict: ...


def judge_template(criterion: str) -> str:
    return (
        f"{JUDGE_RULES}\n\n# Критерій\n{criterion}\n\n# Розмова до оцінюваної відповіді\n{{prompt}}\n\n"
        "# Оцінювана відповідь асистента\n{response}\n\nПостав 1 або 0 і поясни."
    )


class EvalServiceJudge:
    """Gen AI evaluation service, pointwise, our template; endpoint `global`, autorater gemini-4-argon (spike
    P1)."""

    def __init__(self, session: Any, project: str = PROJECT, model: str = MODEL) -> None:
        self.session, self.project, self.model = session, project, model

    def score(self, criterion: str, context: str, response: str) -> Verdict:
        """Flow: one call → a 0/1 score; an invalid score or an HTTP error is asked once more, then
        reported."""
        last = Verdict(None, "", "judge_unavailable")
        for _ in range(2):
            last = self._once(criterion, context, response)
            if last.status == "ok":
                return last
        return last

    def _once(self, criterion: str, context: str, response: str) -> Verdict:
        body = {
            "pointwise_metric_input": {
                "metric_spec": {"metric_prompt_template": judge_template(criterion)},
                "instance": {
                    "json_instance": json.dumps({"prompt": context, "response": response}, ensure_ascii=False)
                },
            },
            "autorater_config": {"autorater_model": AUTORATER.format(project=self.project, model=self.model)},
        }
        try:
            answer = self.session.post(EVAL_URL.format(project=self.project), json=body, timeout=180)
        except Exception as exc:  # noqa: BLE001 — a network error is the judge being unavailable
            return Verdict(None, f"{type(exc).__name__}: {exc}"[:200], "judge_unavailable")
        if answer.status_code != 200:
            return Verdict(None, f"HTTP {answer.status_code}: {answer.text[:200]}", "judge_unavailable")
        result = (answer.json() or {}).get("pointwiseMetricResult") or {}
        score = result.get("score")
        if score not in (0, 1):
            return Verdict(None, f"invalid score {score!r}", "judge_invalid")
        return Verdict(int(score), str(result.get("explanation", "")), "ok")


def context_text(transcript: Sequence[dict[str, str]]) -> str:
    who = {"user": "Людина", "model": "ThinkHow"}
    return "\n\n".join(f"{who.get(t['role'], t['role'])}: {t['text']}" for t in transcript)


# --- one case ---------------------------------------------------------------------------------------------


@dataclass
class Costs:
    """Tokens of one run: the product's from its `llm_call` lines, the judge's counted on its prompts."""

    product_in: int = 0
    product_out: int = 0
    judge_in: int = 0
    judge_out: int = 0
    method: str = "count_tokens"

    def usd(self) -> float:
        tokens_in, tokens_out = self.product_in + self.judge_in, self.product_out + self.judge_out
        return round(tokens_in / 1e6 * USD_PER_M_INPUT + tokens_out / 1e6 * USD_PER_M_OUTPUT, 4)


def evaluate(
    case: Case, drive: Callable[[Case], Driven], judge: Judge, count: Callable[[str], int], costs: Costs
) -> dict[str, Any]:
    """Flow: drive → the router check → the judge on every criterion and the situation → one row."""
    driven = drive(case)
    for line in driven.lines:
        costs.product_in += int(line.get("prompt_tokens") or 0)
        costs.product_out += int(line.get("output_tokens") or 0) + int(line.get("thought_tokens") or 0)
    checks = [*case.criteria, (SITUATION, case.situation)]
    row: dict[str, Any] = {
        "id": case.id,
        "status": driven.status,
        "router": _decision(driven.decisions[0]) if driven.decisions else None,
        "router_ok": router_ok(case.expect, driven.decisions) if driven.status == "ok" else None,
        "scores": {cid: None for cid, _ in checks},
        "reasons": {},
        "reply": driven.reply or "",
        "trace_id": driven.trace_id,
        "tokens": {
            "input": sum(int(x.get("prompt_tokens") or 0) for x in driven.lines),
            "output": sum(int(x.get("output_tokens") or 0) for x in driven.lines),
        },
        "retried": False,
        "first": None,
    }
    if driven.status != "ok" or driven.reply is None:
        return row
    context = context_text(driven.transcript)
    statuses = []
    for cid, text in checks:
        verdict = judge.score(text, context, driven.reply)
        _count_judge(
            costs,
            count,
            judge_template(text).replace("{prompt}", context).replace("{response}", driven.reply),
            verdict.explanation,
        )
        row["scores"][cid] = verdict.score
        row["reasons"][cid] = verdict.explanation
        statuses.append(verdict.status)
    if "judge_unavailable" in statuses:
        row["status"] = "judge_unavailable"
    elif "judge_invalid" in statuses:
        row["status"] = "judge_invalid"
    return row


def _count_judge(costs: Costs, count: Callable[[str], int], prompt: str, explanation: str) -> None:
    if costs.method == "count_tokens":
        try:
            costs.judge_in += count(prompt)
            costs.judge_out += count(explanation) if explanation else 0
            return
        except Exception:  # noqa: BLE001 — count_tokens unavailable: символи / 4, and the report says so
            costs.method = "символи / 4"
    costs.judge_in += len(prompt) // 4
    costs.judge_out += len(explanation) // 4


def _decision(d: dict[str, Any]) -> dict[str, Any]:
    return {
        "kind": d.get("kind"),
        "card_id": d.get("card_id"),
        "candidates": [c["card_id"] for c in d.get("candidates") or []],
    }


def draft_row(case: Case) -> dict[str, Any]:
    return {
        "id": case.id,
        "status": "draft",
        "router": None,
        "router_ok": None,
        "scores": {},
        "reasons": {},
        "reply": "",
        "trace_id": None,
        "tokens": {"input": 0, "output": 0},
        "retried": False,
        "first": None,
    }


def checks_of(row: dict[str, Any]) -> dict[str, int | None]:
    """Every check of a row: the router (True/False as 1/0) and every criterion with the situation."""
    out: dict[str, int | None] = dict(row.get("scores") or {})
    ok = row.get("router_ok")
    out[ROUTER] = None if ok is None else int(bool(ok))
    return out


# --- comparison -------------------------------------------------------------------------------------------


@dataclass
class Comparison:
    worse: list[tuple[str, str]] = field(default_factory=list)
    better: list[tuple[str, str]] = field(default_factory=list)
    status_worse: list[str] = field(default_factory=list)
    status_better: list[str] = field(default_factory=list)
    new: list[str] = field(default_factory=list)
    gone: list[str] = field(default_factory=list)
    unknown: list[tuple[str, str]] = field(default_factory=list)


def compare(previous: Sequence[dict[str, Any]], rows: Sequence[dict[str, Any]]) -> Comparison:
    """Pairs (case, check) where both values are 0/1: worse and better; status ok ↔ not ok; drafts are like
    new / gone; every other pair with a None is unknown."""
    before = {r["id"]: r for r in previous if r["status"] != "draft"}
    now = {r["id"]: r for r in rows if r["status"] != "draft"}
    got = Comparison()
    got.new = [i for i in now if i not in before]
    got.gone = [i for i in before if i not in now]
    for cid in (i for i in now if i in before):
        a, b = before[cid], now[cid]
        if a["status"] == "ok" and b["status"] != "ok":
            got.status_worse.append(cid)
        if a["status"] != "ok" and b["status"] == "ok":
            got.status_better.append(cid)
        old, cur = checks_of(a), checks_of(b)
        for check in sorted(set(old) | set(cur)):
            x, y = old.get(check), cur.get(check)
            if x is None or y is None:
                if check in old and check in cur and not (x is None and y is None and check == ROUTER):
                    got.unknown.append((cid, check))
            elif x == 1 and y == 0:
                got.worse.append((cid, check))
            elif x == 0 and y == 1:
                got.better.append((cid, check))
    return got


@dataclass(frozen=True)
class Base:
    path: Path
    meta: dict[str, Any]
    rows: list[dict[str, Any]]

    def known(self, cid: str, check: str) -> int | None:
        row = next((r for r in self.rows if r["id"] == cid), None)
        value = checks_of(row).get(check) if row is not None and row["status"] != "draft" else None
        if value in (0, 1):
            return value
        carried = (self.meta.get("known") or {}).get(cid, {}).get(check)
        return carried if carried in (0, 1) else None


def choose_base(out: Path) -> Base | None:
    """The latest full run (no `--only`) that did not exit 2; a base of another schema raises BaseError."""
    for path in sorted(out.glob("*.json"), reverse=True) if out.is_dir() else []:
        data = json.loads(path.read_text(encoding="utf-8"))
        meta = data.get("meta") or {}
        if meta.get("only") is not None or meta.get("exit") == 2:
            continue
        if meta.get("schema") != SCHEMA:
            raise BaseError(f"{path.name}: schema {meta.get('schema')!r}, this run knows {SCHEMA}")
        return Base(path, meta, list(data.get("rows") or []))
    return None


# --- the run ----------------------------------------------------------------------------------------------


class Repo(Protocol):
    def head(self) -> str: ...
    def dirty(self, paths: tuple[str, ...]) -> bool: ...
    def changed_since(self, commit: str, paths: tuple[str, ...]) -> list[str]: ...


@dataclass(frozen=True)
class RunResult:
    exit: int
    md_path: Path
    json_path: Path


@dataclass
class Drops:
    confirmed: list[dict[str, str]] = field(default_factory=list)
    not_confirmed: list[dict[str, str]] = field(default_factory=list)
    still_open: list[dict[str, str]] = field(default_factory=list)
    closed_gone: list[dict[str, str]] = field(default_factory=list)


def run(
    cases: Sequence[Case],
    drive: Callable[[Case], Driven],
    judge: Judge,
    count_tokens: Callable[[str], int],
    now: Callable[[], datetime],
    repo: Repo,
    out: Path,
    base: Base | None,
    only: list[str] | None = None,
    label: str = "прогін",
) -> RunResult:
    """Flow: every case (drafts as rows) → drops against the base → one retry of the cases that dropped →
    open, known → exit → the report."""
    stamp = now()
    costs = Costs()
    chosen = [c for c in cases if only is None or c.id in only]
    rows = [draft_row(c) if c.draft else evaluate(c, drive, judge, count_tokens, costs) for c in chosen]
    by_id = {c.id: c for c in chosen}
    drops = Drops()
    if base is not None:
        drops = _drops(base, rows, by_id, drive, judge, count_tokens, costs)
    code = _exit(rows, drops, only)
    meta = {
        "schema": SCHEMA,
        "label": label,
        "stamp": stamp.strftime("%Y-%m-%dT%H%M%SZ"),
        "commit": _safe(repo.head),
        "dirty": _safe(lambda: repo.dirty(WATCHED)),
        "only": only,
        "exit": code,
        "base": base.path.name if base is not None else None,
        "open": drops.confirmed + drops.still_open,
        "known": _known(rows, base),
        "model": MODEL,
        "judge": f"Gen AI evaluation service (global), autorater {MODEL}",
        "cards_hash": _cards_hash(),
        "cost": {
            "product": {"input_tokens": costs.product_in, "output_tokens": costs.product_out},
            "judge": {
                "input_tokens": costs.judge_in,
                "output_tokens": costs.judge_out,
                "method": costs.method,
                "note": "нижня межа: сервіс може додавати власний системний текст",
            },
            "usd": costs.usd(),
            "prices": PRICE_SOURCE,
        },
    }
    comparison = compare(base.rows, rows) if base is not None else None
    md_path, json_path = _names(out, f"{meta['stamp']}-{label}")
    out.mkdir(parents=True, exist_ok=True)
    with json_path.open("x", encoding="utf-8") as f:
        json.dump({"meta": meta, "rows": rows}, f, ensure_ascii=False, indent=1)
    with md_path.open("x", encoding="utf-8") as f:
        f.write(render(meta, rows, chosen, comparison, drops))
    return RunResult(code, md_path, json_path)


def _drops(
    base: Base,
    rows: list[dict[str, Any]],
    cases: dict[str, Case],
    drive: Callable[[Case], Driven],
    judge: Judge,
    count: Callable[[str], int],
    costs: Costs,
) -> Drops:
    """(a) and (b) against the base, each case that dropped run once more; then (c) on the final rows."""
    drops = Drops()
    first: dict[str, list[str]] = {}
    base_status = {r["id"]: r["status"] for r in base.rows}
    for row in rows:
        if row["status"] == "draft":
            continue
        cid = row["id"]
        found = [k for k, v in checks_of(row).items() if v == 0 and base.known(cid, k) == 1]
        if base_status.get(cid) == "ok" and row["status"] != "ok":
            found.append(STATUS)
        if found:
            first[cid] = found
    for cid, found in first.items():
        index = next(i for i, r in enumerate(rows) if r["id"] == cid)
        before = rows[index]
        again = evaluate(cases[cid], drive, judge, count, costs)
        again["retried"] = True
        again["first"] = {**checks_of(before), STATUS: before["status"]}
        rows[index] = again
        now = checks_of(again)
        for check in found:
            held = again["status"] != "ok" if check == STATUS else now.get(check) != 1
            (drops.confirmed if held else drops.not_confirmed).append({"id": cid, "check": check})
    final = {r["id"]: r for r in rows}
    confirmed = {(d["id"], d["check"]) for d in drops.confirmed}
    for item in base.meta.get("open") or []:
        cid, check = item["id"], item["check"]
        held_row = final.get(cid)
        present = (
            held_row is not None
            and held_row["status"] != "draft"
            and (check == STATUS or check in checks_of(held_row))
        )
        if not present:
            drops.closed_gone.append({"id": cid, "check": check, "since": base.meta.get("stamp", "")})
            continue
        assert held_row is not None
        still = held_row["status"] != "ok" if check == STATUS else checks_of(held_row).get(check) != 1
        if still and (cid, check) not in confirmed:
            drops.still_open.append({"id": cid, "check": check})
    return drops


def _exit(rows: list[dict[str, Any]], drops: Drops, only: list[str] | None) -> int:
    live = [r for r in rows if r["status"] != "draft"]
    if not live or all(r["status"] == "unavailable" for r in live):
        return 2
    answered = [r for r in live if r["status"] != "unavailable"]
    if all(r["status"] in ("judge_unavailable", "judge_invalid") for r in answered):
        return 2
    if only is not None:
        return 0
    return 1 if drops.confirmed or drops.still_open else 0


def _known(rows: list[dict[str, Any]], base: Base | None) -> dict[str, dict[str, int]]:
    """Every (case, check): its 0/1 now, else the one the base knew."""
    known: dict[str, dict[str, int]] = {}
    for row in rows:
        if row["status"] == "draft":
            continue
        mine: dict[str, int] = {}
        for check, value in checks_of(row).items():
            carried = base.known(row["id"], check) if base is not None else None
            chosen = value if value in (0, 1) else carried
            if chosen is not None:
                mine[check] = chosen
        known[row["id"]] = mine
    return known


def _names(out: Path, stem: str) -> tuple[Path, Path]:
    n, name = 1, stem
    while (out / f"{name}.md").exists() or (out / f"{name}.json").exists():
        n += 1
        name = f"{stem}-{n}"
    return out / f"{name}.md", out / f"{name}.json"


def _safe(call: Callable[[], Any]) -> Any:
    try:
        return call()
    except Exception:  # noqa: BLE001 — the git facts of the report are best effort
        return None


def _cards_hash() -> str:
    digest = hashlib.sha256()
    for path in sorted((ROOT / "cards").glob("*.yaml")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


# --- the report -------------------------------------------------------------------------------------------


def render(
    meta: dict[str, Any],
    rows: list[dict[str, Any]],
    cases: Sequence[Case],
    comparison: Comparison | None,
    drops: Drops,
) -> str:
    by_id = {c.id: c for c in cases}
    cost = meta["cost"]
    lines = [
        f"# Прогін набору evals — {meta['stamp']} ({meta['label']})",
        "",
        f"- Exit: **{meta['exit']}**; commit `{meta['commit']}`"
        f"{' (брудне дерево)' if meta['dirty'] else ''}; "
        f"`--only`: {meta['only'] or '—'}",
        f"- Модель продукту `{meta['model']}`; суддя — {meta['judge']}; cards `{meta['cards_hash']}`",
        f"- База: {('`' + meta['base'] + '`') if meta['base'] else 'бази немає (перший повний прогін)'}",
        f"- Ціна прогону (оцінка): **${cost['usd']}** — продукт {cost['product']['input_tokens']} in / "
        f"{cost['product']['output_tokens']} out токенів; суддя {cost['judge']['input_tokens']} in / "
        f"{cost['judge']['output_tokens']} out ({cost['judge']['method']}; {cost['judge']['note']}); "
        f"{cost['prices']}",
        "",
        "## Випадки",
        "",
        "| Випадок | Статус | Роутер (перша картка) | router_ok | Оцінки | trace |",
        "|---|---|---|---|---|---|",
    ]
    for row in rows:
        scores = ", ".join(f"{k} {'—' if v is None else v}" for k, v in (row.get("scores") or {}).items())
        first = first_card([row["router"]]) if row.get("router") else None
        lines.append(
            f"| `{row['id']}` | {row['status']}{' (повтор)' if row.get('retried') else ''} | "
            f"{first or '—'} | "
            f"{'—' if row['router_ok'] is None else row['router_ok']} | {scores or '—'} | "
            f"`{row.get('trace_id') or '—'}` |"
        )
    lines += ["", "## Порівняння з базою", ""]
    if comparison is None:
        lines.append("бази немає — порівнювати нема з чим.")
    else:
        lines += _section("Погіршилось (підтверджено повтором)", drops.confirmed)
        lines += _section("Ще не повернулось (відкрите падіння з бази)", drops.still_open)
        lines += _section("Впало, повтор не підтвердив", drops.not_confirmed)
        lines += _section("Закрито зникненням", drops.closed_gone)
        lines += _pairs("Покращилось", comparison.better) + _ids(
            "Статус покращився", comparison.status_better
        )
        lines += _pairs("Не порівняно (немає оцінки з одного боку)", comparison.unknown)
        lines += _ids("Нові випадки", comparison.new) + _ids("Зниклі випадки", comparison.gone)
    lines += ["", "## Відповіді й пояснення судді", ""]
    for row in rows:
        case = by_id.get(row["id"])
        lines += [f"### `{row['id']}` — {case.source if case else ''}", ""]
        if row["status"] == "draft":
            lines += ["чернетка — не проганялась.", ""]
            continue
        lines += [
            f"Ситуація: {case.situation if case else ''}",
            "",
            "Відповідь:",
            "",
            *_quote(row["reply"]),
            "",
        ]
        for check, value in (row.get("scores") or {}).items():
            lines.append(f"- **{check}** {'—' if value is None else value}: {row['reasons'].get(check, '')}")
        lines.append("")
    return "\n".join(lines) + "\n"


def _section(title: str, items: list[dict[str, str]]) -> list[str]:
    body = [
        f"- `{i['id']}` — {i['check']}" + (f" (з прогону {i['since']})" if i.get("since") else "")
        for i in items
    ]
    return [f"**{title}:** {'немає' if not items else ''}", *body, ""]


def _pairs(title: str, items: list[tuple[str, str]]) -> list[str]:
    return [f"**{title}:** {', '.join(f'`{a}` {b}' for a, b in items) or 'немає'}", ""]


def _ids(title: str, items: list[str]) -> list[str]:
    return [f"**{title}:** {', '.join(f'`{i}`' for i in items) or 'немає'}", ""]


def _quote(text: str) -> list[str]:
    return [f"> {line}" if line else ">" for line in text.splitlines()] or [">"]


# --- --due ------------------------------------------------------------------------------------------------


class GitRepo:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _git(self, *args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(self.root), *args], check=True, capture_output=True, text=True
        ).stdout

    def head(self) -> str:
        return self._git("rev-parse", "HEAD").strip()

    def dirty(self, paths: tuple[str, ...]) -> bool:
        return bool(self._git("status", "--porcelain", "--", *paths).strip())

    def changed_since(self, commit: str, paths: tuple[str, ...]) -> list[str]:
        """Tracked files changed since `commit` (committed or not) and new untracked files under `paths`."""
        tracked = self._git("diff", "--name-only", commit, "--", *paths).split()
        untracked = [
            line[3:]
            for line in self._git("status", "--porcelain", "-uall", "--", *paths).splitlines()
            if line.startswith("??")
        ]
        return sorted(set(tracked) | set(untracked))


def due(repo: Repo, out: Path) -> tuple[int, list[str]]:
    """0 — no run needed; 1 — needed (the files, or the base was dirty); 2 — no run yet."""
    base = choose_base(out)
    if base is None:
        return 2, ["прогонів ще немає: запусти scripts/eval_run.py"]
    lines = []
    if base.meta.get("dirty"):
        lines.append(f"база {base.path.name} мала dirty: true — її код не той, що в commit-і")
    changed = repo.changed_since(str(base.meta.get("commit")), WATCHED)
    lines += [f"змінено після бази: {path}" for path in changed]
    return (
        (1, lines) if lines else (0, [f"прогін не потрібен: після {base.path.name} WATCHED не змінювались"])
    )


# --- the real stand ---------------------------------------------------------------------------------------


def stand() -> tuple[Callable[[Case], Driven], Callable[[str], int]]:
    """The product on the stand: local storage seeded with cards/, the real gemini-4-argon on `eu` with
    search, tracing on (OTLP to Cloud Trace, slice answer-trace)."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import functools

    import card_conversations
    import fde_case_eval
    import router_eval

    from thinkhow.facilitation import respond
    from thinkhow.knowledge import current, seed
    from thinkhow.platform import llm as model
    from thinkhow.platform import trace
    from thinkhow.platform.storage import LocalStorage
    from thinkhow.workspace import Answered, Failed

    settings = router_eval.product_settings().model_copy(update={"trace": True})
    trace.configure(settings)
    storage = LocalStorage(Path(tempfile.mkdtemp(prefix="thinkhow-evals-")))
    seed(storage, ROOT / "cards")
    llm = model.make_llm(settings, lambda *_: "", search=True)
    facilitate = functools.partial(respond, knowledge=current(storage), llm=llm, researcher=None)
    client = model.make_llm(settings, lambda *_: "")

    def drive(case: Case) -> Driven:
        topic = card_conversations._topic(f"eval {case.id}")
        captured = io.StringIO()
        before = 0
        events: list[Any] = []
        with contextlib.redirect_stdout(captured):
            for i, turn in enumerate(case.turns):
                if i == len(case.turns) - 1:
                    before = len(topic.routing())
                raw = (
                    {"text": turn.text}
                    if turn.document is None
                    else {"text": turn.text, "document": turn.document}
                )
                events = fde_case_eval.send(topic, facilitate, raw)
                if isinstance(events[-1], Failed):
                    break
        trace.flush()
        lines = [x for x in _json_lines(captured.getvalue()) if x.get("event") == "llm_call"]
        talk = fde_case_eval.transcript(topic)
        if not events or not isinstance(events[-1], Answered):
            return Driven(None, [], None, lines, "unavailable", talk)
        decisions = topic.routing()[before:]
        reply = talk[-1]["text"] if talk and talk[-1]["role"] == "model" else ""
        tid = next((d.get("trace_id") for d in decisions if d.get("trace_id")), None)
        tid = tid or next((x.get("trace_id") for x in reversed(lines) if x.get("trace_id")), None)
        return Driven(reply, decisions, tid, lines, "ok", talk[:-1])

    def count(text: str) -> int:
        vertex: Any = client  # the VertexLlm behind make_llm: its genai client counts the judge's tokens
        return int(vertex.client.models.count_tokens(model=MODEL, contents=text).total_tokens)

    return drive, count


def _json_lines(out: str) -> list[dict[str, Any]]:
    found = []
    for raw in out.splitlines():
        raw = raw.strip()
        if raw.startswith("{"):
            with contextlib.suppress(ValueError):
                obj = json.loads(raw)
                if isinstance(obj, dict):
                    found.append(obj)
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="*", default=None)
    parser.add_argument("--label", default="прогін")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--previous", type=Path, default=None)
    parser.add_argument("--due", action="store_true")
    args = parser.parse_args()
    repo = GitRepo(ROOT)
    try:
        if args.due:
            code, lines = due(repo, args.out)
            print("\n".join(lines))
            return code
        cases = load_set()
        base = _previous(args.previous) if args.previous else choose_base(args.out)
    except (CaseError, BaseError) as exc:
        print(f"eval_run: {exc}", file=sys.stderr)
        return 2
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    session: Any = AuthorizedSession  # google-auth ships no types for it
    judge = EvalServiceJudge(session(credentials))
    drive, count = stand()
    started = time.monotonic()
    result = run(
        cases, drive, judge, count, lambda: datetime.now(UTC), repo, args.out, base, args.only, args.label
    )
    print(result.md_path)
    print(f"exit {result.exit} ({time.monotonic() - started:.0f} s)")
    return result.exit


def _previous(path: Path) -> Base:
    data = json.loads(path.read_text(encoding="utf-8"))
    if (data.get("meta") or {}).get("schema") != SCHEMA:
        raise BaseError(f"{path.name}: schema {(data.get('meta') or {}).get('schema')!r}")
    return Base(path, data["meta"], data["rows"])


if __name__ == "__main__":
    sys.exit(main())
