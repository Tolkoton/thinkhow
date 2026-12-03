"""The live check of slice answer-trace (task 316): one answer, one trace in Cloud Trace, and the way back to
routing.json.

Local (the slice's Exit criterion): `PYTHONPATH=src uv run python scripts/live_answer_trace.py` — a stand
topic
(local storage, the real `gemini-4-argon` on `eu`, tracing on with the real OTLP exporter) answers situation
`it-1` of `tests/fixtures/routing/cases.yaml`; the stand's stdout (`llm_call` lines) is captured; the trace is
read back from the Cloud Trace API v1 (up to 60 s) and checked against `routing.json`.

Server (AC2 of the feature): `… scripts/live_answer_trace.py --server [--since <RFC3339>]` — the first
`llm_call` line of Cloud Run service `thinkhow` with a `trace_id` since `--since`, its trace and the topic's
`routing.json` from the users bucket.

Exit: 0 — every check holds; 1 — a check failed (the record names it); 2 — no access (PERMISSION_DENIED) or
the
trace never appeared; 3 — `--server`: no live answer with a trace yet; 4 — the router did not choose a card on
this run («router did not choose; rerun»), not a defect of tracing.
Record: `.engine/artifacts/answer-trace-live/<time>.md`.
"""

import argparse
import io
import json
import sys
import time
from collections.abc import Callable, Sequence
from contextlib import redirect_stdout
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".engine" / "artifacts" / "answer-trace-live"
CASES = ROOT / "tests" / "fixtures" / "routing" / "cases.yaml"
PROJECT = "pocket-lawyer-431614"
SERVICE = "thinkhow"
USERS_BUCKET = f"{PROJECT}-thinkhow-users"
CASE_ID = "it-1"
WAIT_S = 60.0
TRACE_URL = "https://cloudtrace.googleapis.com/v1/projects/{project}/traces/{tid}"
LOGGING_URL = "https://logging.googleapis.com/v2/entries:list"

Fetch = Callable[[str], tuple[int, dict[str, Any]]]


class NoAccess(Exception):
    """The Cloud Trace or Logging API refused (403) or the trace never appeared."""


# --- the checks (pure: tests/test_live_answer_trace.py runs them on recorded answers) -------------------


def labels(span: dict[str, Any]) -> dict[str, str]:
    got: dict[str, str] = span.get("labels") or {}
    return got


def check_trace(
    trace: dict[str, Any],
    decisions: Sequence[dict[str, Any]],
    turn: int,
    topic_id: str,
    routing_path: str,
    lines: Sequence[dict[str, Any]],
    project: str = PROJECT,
    need_lead: bool = True,
) -> list[str]:
    """Every failed check of (a)–(d) as a sentence; [] when all hold.

    `trace`: the Cloud Trace v1 answer. `decisions`: the decisions of `routing.json` made on this
    answer's turn. `lines`: the `llm_call` lines written in this answer (on the server: the one line of
    Cloud Logging that led to the trace)."""
    spans: list[dict[str, Any]] = list(trace.get("spans") or [])
    tid = str(trace.get("traceId", ""))
    by_id = {str(s["spanId"]): s for s in spans}
    failed: list[str] = []
    roots = [s for s in spans if s["name"] == "reply"]
    if len(roots) != 1:
        return [f"(a) one root `reply` expected, found {len(roots)}"]
    root = roots[0]
    if root.get("parentSpanId") and str(root["parentSpanId"]) in by_id:
        failed.append("(a) the root `reply` has a parent in the trace")
    root_id = str(root["spanId"])

    def parent(s: dict[str, Any]) -> str | None:
        p = s.get("parentSpanId")
        return None if p is None else str(p)

    named = {n: [s for s in spans if s["name"] == n] for n in ("route", "lead", "llm")}
    for name in ("route", "lead") if need_lead else ("route",):
        if len(named[name]) != 1:
            failed.append(f"(a) one span `{name}` expected, found {len(named[name])}")
        elif parent(named[name][0]) != root_id:
            failed.append(f"(a) `{name}` is not a child of `reply`")
    holders = {str(s["spanId"]) for s in named["route"] + named["lead"]}
    llm = named["llm"]
    if len(llm) < 2:
        failed.append(f"(a) at least 2 spans `llm` expected, found {len(llm)}")
    for s in llm:
        if not labels(s).get("thinkhow.kind"):
            failed.append(f"(a) span `llm` {s['spanId']} has no `thinkhow.kind`")
        if parent(s) not in holders:
            failed.append(f"(a) span `llm` {s['spanId']} is not under `route` or `lead`")
    root_labels = labels(root)
    expected_root = {
        "thinkhow.topic_id": topic_id,
        "thinkhow.routing": routing_path,
        "thinkhow.turn": str(turn),
    }
    for key, value in expected_root.items():
        if root_labels.get(key) != value:
            failed.append(f"(b) root label {key} = {root_labels.get(key)!r}, expected {value!r}")
    chosen = [d for d in decisions if d.get("kind") != "end"]
    if named["route"] and chosen:
        failed.extend(_decision_labels(labels(named["route"][0]), chosen[0]))
    for d in decisions:
        if d.get("trace_id") != tid:
            failed.append(
                f"(c) routing.json decision {d.get('kind')} has trace_id {d.get('trace_id')!r}, not {tid}"
            )
    for line in lines:
        if line.get("trace_id") != tid:
            failed.append(f"(d) llm_call {line.get('kind')} has trace_id {line.get('trace_id')!r}")
        want = f"projects/{project}/traces/{tid}"
        if line.get("logging.googleapis.com/trace") != want:
            failed.append(
                f"(d) llm_call {line.get('kind')} has logging trace "
                f"{line.get('logging.googleapis.com/trace')!r}"
            )
    return failed


def _decision_labels(got: dict[str, str], decision: dict[str, Any]) -> list[str]:
    """(b) on `route`, by rule P1b: strings equal; candidates — a JSON array equal to the ordered card ids;
    a null field or no candidates — no label; a label that does not decode is a failure."""
    failed: list[str] = []
    if got.get("thinkhow.decision.kind") != decision.get("kind"):
        failed.append(f"(b) route kind {got.get('thinkhow.decision.kind')!r} ≠ {decision.get('kind')!r}")
    card = decision.get("card_id")
    if card is None:
        if "thinkhow.decision.card_id" in got:
            failed.append("(b) route has a card_id label while the decision's card_id is null")
    elif got.get("thinkhow.decision.card_id") != card:
        failed.append(f"(b) route card_id {got.get('thinkhow.decision.card_id')!r} ≠ {card!r}")
    ids = [c["card_id"] for c in decision.get("candidates") or []]
    label = got.get("thinkhow.decision.candidates")
    if not ids:
        if label is not None:
            failed.append("(b) route has a candidates label while the decision has none")
        return failed
    try:
        decoded = json.loads(label) if label is not None else None
    except ValueError:
        decoded = None
    if decoded != ids:
        failed.append(f"(b) route candidates {label!r} ≠ {ids!r}")
    return failed


def llm_lines(out: str) -> list[dict[str, Any]]:
    found = []
    for raw in out.splitlines():
        raw = raw.strip()
        if raw.startswith("{"):
            try:
                obj = json.loads(raw)
            except ValueError:
                continue
            if isinstance(obj, dict) and obj.get("event") == "llm_call":
                found.append(obj)
    return found


def first_traced_line(entries: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    """The first Cloud Logging entry whose `llm_call` payload carries a trace id."""
    for entry in entries:
        payload = entry.get("jsonPayload") or {}
        if payload.get("event") == "llm_call" and payload.get("trace_id"):
            return dict(payload)
    return None


def routing_of(path: str) -> tuple[str, str]:
    """`users/<uid>/<topic>/routing.json` → (uid/topic/routing.json under the users bucket, topic id)."""
    parts = path.split("/")
    if len(parts) != 4 or parts[0] != "users" or parts[3] != "routing.json":
        raise ValueError(f"not a routing path: {path!r}")
    return "/".join(parts[1:]), parts[2]


# --- Google APIs ----------------------------------------------------------------------------------------


def session() -> Any:
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    authorized: Any = AuthorizedSession  # google-auth ships no types for it
    return authorized(credentials)


def read_trace(http: Any, tid: str, wait_s: float = WAIT_S) -> dict[str, Any]:
    """The trace, polled until it has its spans `route` and `llm` (spans come in batches) or `wait_s`
    passes."""
    deadline, last = time.monotonic() + wait_s, None
    while time.monotonic() < deadline:
        response = http.get(TRACE_URL.format(project=PROJECT, tid=tid), timeout=30)
        if response.status_code == 403:
            raise NoAccess(f"PERMISSION_DENIED reading trace {tid}: {response.text[:200]}")
        if response.status_code == 200:
            last = response.json()
            names = {s["name"] for s in last.get("spans") or []}
            if {"reply", "route", "llm"} <= names:
                time.sleep(5)  # the last batch may still be on its way
                return dict(http.get(TRACE_URL.format(project=PROJECT, tid=tid), timeout=30).json())
        time.sleep(5)
    if last is not None:
        return dict(last)
    raise NoAccess(f"trace {tid} did not appear in {wait_s:.0f} s")


# --- the two runs ---------------------------------------------------------------------------------------


def run_local() -> tuple[int, list[str]]:
    import card_conversations
    import router_eval

    from thinkhow.knowledge import current, seed
    from thinkhow.platform import llm as model
    from thinkhow.platform import trace
    from thinkhow.workspace import Answered

    case = next(c for c in yaml.safe_load(CASES.read_text(encoding="utf-8"))["cases"] if c["id"] == CASE_ID)
    settings = router_eval.product_settings().model_copy(update={"trace": True})
    trace.configure(settings)
    topic = card_conversations._topic("answer-trace live")
    seed(topic.storage, ROOT / "cards")
    import functools

    from thinkhow.facilitation import respond

    llm = model.make_llm(settings, lambda *_: "", search=True)
    facilitate = functools.partial(respond, knowledge=current(topic.storage), llm=llm, researcher=None)
    captured = io.StringIO()
    with redirect_stdout(captured):
        events = card_conversations._answer(topic, facilitate, str(case["text"]))
    trace.flush()
    out = captured.getvalue()
    sys.stdout.write(out)
    record = [
        f"# answer-trace live — {datetime.now(UTC).isoformat(timespec='seconds')}",
        "",
        f"Situation `{CASE_ID}`: «{case['text']}»",
        "",
    ]
    if not isinstance(events[-1], Answered):
        record.append(f"The answer failed: {events[-1]!r}")
        return 1, record
    decisions = topic.routing()
    record += ["routing.json:", "```json", json.dumps(decisions, ensure_ascii=False, indent=1), "```"]
    if not decisions or decisions[0].get("kind") != "choose":
        record.append("router did not choose; rerun")
        return 4, record
    tid = str(decisions[0].get("trace_id") or "")
    lines = llm_lines(out)
    record += [f"trace id from routing.json: `{tid}`", f"llm_call lines captured: {len(lines)}"]
    trace_json = read_trace(session(), tid)
    failed = check_trace(
        trace_json,
        [d for d in decisions if d.get("turn") == 1],
        1,
        topic.ref.topic_id,
        f"users/{topic.ref.uid}/{topic.ref.topic_id}/routing.json",
        lines,
    )
    record += _trace_record(trace_json) + _verdict(failed)
    return (1 if failed else 0), record


def run_server(since: str) -> tuple[int, list[str]]:
    http = session()
    query = (
        f'resource.type="cloud_run_revision" AND resource.labels.service_name="{SERVICE}" '
        f'AND jsonPayload.event="llm_call" AND jsonPayload.trace_id:* AND timestamp>="{since}"'
    )
    body = {
        "resourceNames": [f"projects/{PROJECT}"],
        "filter": query,
        "orderBy": "timestamp asc",
        "pageSize": 50,
    }
    response = http.post(LOGGING_URL, json=body, timeout=60)
    if response.status_code == 403:
        raise NoAccess(f"PERMISSION_DENIED reading logs: {response.text[:200]}")
    response.raise_for_status()
    line = first_traced_line(response.json().get("entries") or [])
    record = [
        f"# answer-trace server — {datetime.now(UTC).isoformat(timespec='seconds')}",
        "",
        f"since {since}",
    ]
    if line is None:
        record.append("no live answer with a trace yet")
        return 3, record
    tid = str(line["trace_id"])
    trace_json = read_trace(http, tid)
    root = next((s for s in trace_json.get("spans") or [] if s["name"] == "reply"), None)
    if root is None:
        return 1, [*record, f"trace {tid} has no root `reply`"]
    root_labels = labels(root)
    object_path, topic_id = routing_of(root_labels.get("thinkhow.routing", ""))
    turn = int(root_labels.get("thinkhow.turn", "0"))
    url = f"https://storage.googleapis.com/storage/v1/b/{USERS_BUCKET}/o/{object_path.replace('/', '%2F')}"
    data = http.get(url, params={"alt": "media"}, timeout=30)
    data.raise_for_status()
    decisions = [d for d in data.json()["decisions"] if d.get("turn") == turn]
    routed = bool(decisions)
    failed = check_trace(
        trace_json, decisions, turn, topic_id, root_labels["thinkhow.routing"], [line], need_lead=routed
    )
    if not routed:  # no decision on this turn: (a) holds for reply/llm only; (c) has nothing to check
        failed = [f for f in failed if not f.startswith("(a) one span `route`") and "under `route`" not in f]
    record += [f"trace `{tid}`, turn {turn}, decisions on that turn: {len(decisions)}"]
    record += _trace_record(trace_json) + _verdict(failed)
    return (1 if failed else 0), record


def _trace_record(trace_json: dict[str, Any]) -> list[str]:
    lines = ["", "Trace (Cloud Trace v1):", ""]
    for s in trace_json.get("spans") or []:
        own = {k: v for k, v in labels(s).items() if k.startswith("thinkhow.")}
        lines.append(
            f"- `{s['name']}` {s['spanId']} ← {s.get('parentSpanId', '—')}: "
            f"{json.dumps(own, ensure_ascii=False)}"
        )
    return lines


def _verdict(failed: list[str]) -> list[str]:
    return ["", "Verdict: " + ("PASS" if not failed else "FAIL"), *[f"- {f}" for f in failed]]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", action="store_true")
    parser.add_argument("--since", default="2026-11-30T00:00:00Z")
    args = parser.parse_args()
    try:
        code, record = run_server(args.since) if args.server else run_local()
    except NoAccess as exc:
        code, record = 2, [f"# answer-trace {'server' if args.server else 'live'}", "", str(exc)]
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H%M%SZ")
    path = OUT / f"{stamp}{'-server' if args.server else ''}.md"
    with path.open("x", encoding="utf-8") as out:
        out.write("\n".join([*record, "", f"exit {code}", ""]))
    print(path)
    print(f"exit {code}")
    return code


if __name__ == "__main__":
    sys.exit(main())
