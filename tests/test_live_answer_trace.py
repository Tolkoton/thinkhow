"""scripts/live_answer_trace.py reads Cloud Trace v1 and Cloud Logging answers right (slice answer-trace, Exit
criterion «Серверна перевірка»: its parsing is tested on recorded answers, without the network)."""

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))


def _load(name: str) -> Any:
    """A script of `scripts/` as a module (typed Any: scripts are not a package mypy checks)."""
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


lat = _load("live_answer_trace")

TID = "034951302404087a9cfad550dc0343f2"
ROUTING = "users/u1/t-1/routing.json"


def span(sid: str, name: str, parent: str | None, **labels: str) -> dict[str, Any]:
    out: dict[str, Any] = {"spanId": sid, "name": name, "labels": {"service.name": "thinkhow", **labels}}
    if parent is not None:
        out["parentSpanId"] = parent
    return out


def good_trace() -> dict[str, Any]:
    return {
        "projectId": lat.PROJECT,
        "traceId": TID,
        "spans": [
            span(
                "1",
                "reply",
                None,
                **{"thinkhow.topic_id": "t-1", "thinkhow.turn": "1", "thinkhow.routing": ROUTING},
            ),
            span(
                "2",
                "route",
                "1",
                **{
                    "thinkhow.decision.kind": "choose",
                    "thinkhow.decision.card_id": "issue-tree",
                    "thinkhow.decision.candidates": '["issue-tree","complexity-sensemaking"]',
                },
            ),
            span("3", "llm", "2", **{"thinkhow.kind": "RouterAnswer"}),
            span("4", "lead", "1", **{"thinkhow.card_id": "issue-tree"}),
            span("5", "llm", "4", **{"thinkhow.kind": "RoutedFacilitatorAnswer"}),
        ],
    }


def decision(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "turn": 1,
        "kind": "choose",
        "card_id": "issue-tree",
        "candidates": [
            {"card_id": "issue-tree", "why": "x"},
            {"card_id": "complexity-sensemaking", "why": "y"},
        ],
        "trace_id": TID,
    }
    return {**base, **over}


def line(**over: Any) -> dict[str, Any]:
    base = {
        "event": "llm_call",
        "kind": "RouterAnswer",
        "trace_id": TID,
        "logging.googleapis.com/trace": f"projects/{lat.PROJECT}/traces/{TID}",
    }
    return {**base, **over}


def check(trace: dict[str, Any], decisions: list[dict[str, Any]], lines: list[dict[str, Any]]) -> list[str]:
    failed: list[str] = lat.check_trace(trace, decisions, 1, "t-1", ROUTING, lines)
    return failed


def test_a_whole_trace_passes() -> None:
    assert check(good_trace(), [decision()], [line(), line(kind="RoutedFacilitatorAnswer")]) == []


def test_an_llm_span_outside_route_and_lead_fails() -> None:
    trace = good_trace()
    trace["spans"][2]["parentSpanId"] = "1"
    assert any("not under `route` or `lead`" in f for f in check(trace, [decision()], []))


def test_a_missing_lead_fails() -> None:
    trace = good_trace()
    trace["spans"] = [s for s in trace["spans"] if s["name"] != "lead"][:3]
    failed = check(trace, [decision()], [])
    assert any("`lead`" in f for f in failed)


@pytest.mark.parametrize(
    "label, expected",
    [('["complexity-sensemaking","issue-tree"]', False), ("issue-tree", False), (None, False)],
)
def test_candidates_must_decode_to_the_ordered_ids(label: str | None, expected: bool) -> None:
    trace = good_trace()
    labels = trace["spans"][1]["labels"]
    if label is None:
        labels.pop("thinkhow.decision.candidates")
    else:
        labels["thinkhow.decision.candidates"] = label
    assert (check(trace, [decision()], []) == []) is expected


def test_no_candidates_means_no_label() -> None:
    trace = good_trace()
    assert any("candidates label" in f for f in check(trace, [decision(candidates=[])], []))
    trace["spans"][1]["labels"].pop("thinkhow.decision.candidates")
    assert check(trace, [decision(candidates=[])], []) == []


def test_a_decision_without_this_trace_fails() -> None:
    assert any(f.startswith("(c)") for f in check(good_trace(), [decision(trace_id=None)], []))


def test_a_log_line_of_another_trace_fails() -> None:
    failed = check(good_trace(), [decision()], [line(trace_id="0" * 32)])
    assert any(f.startswith("(d)") for f in failed)


def test_a_root_label_off_by_type_fails() -> None:
    trace = good_trace()
    trace["spans"][0]["labels"]["thinkhow.turn"] = "1.0"
    assert any(f.startswith("(b) root label thinkhow.turn") for f in check(trace, [decision()], []))


def test_the_first_traced_log_entry_is_taken() -> None:
    entries = [
        {"jsonPayload": {"event": "llm_call", "kind": "x"}},
        {"jsonPayload": {"event": "reply_superseded", "trace_id": "a" * 32}},
        {"jsonPayload": {"event": "llm_call", "kind": "RouterAnswer", "trace_id": TID}},
        {"jsonPayload": {"event": "llm_call", "kind": "later", "trace_id": "b" * 32}},
    ]
    found = lat.first_traced_line(entries)
    assert found is not None and found["trace_id"] == TID
    assert lat.first_traced_line(entries[:2]) is None


def test_the_routing_path_names_the_object_and_the_topic() -> None:
    assert lat.routing_of(ROUTING) == ("u1/t-1/routing.json", "t-1")
    with pytest.raises(ValueError):
        lat.routing_of("u1/t-1/routing.json")


def test_llm_lines_are_read_from_stdout() -> None:
    out = 'noise\n{"event": "llm_call", "kind": "A"}\n{"event": "other"}\n{broken\n'
    assert [x["kind"] for x in lat.llm_lines(out)] == ["A"]
