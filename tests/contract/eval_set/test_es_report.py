"""The report of a run (slice eval-set, Hardest seam 6 and the report's fields; slice tester, from the
contract, not the code)."""

import json
from pathlib import Path
from typing import Any

from es_fakes import Clock, FakeRepo, Stand, case, go, md, report, rows


def _numbers(value: Any) -> list[float]:
    if isinstance(value, bool):
        return []
    if isinstance(value, int | float):
        return [float(value)]
    if isinstance(value, dict):
        return [n for v in value.values() for n in _numbers(v)]
    if isinstance(value, list):
        return [n for v in value for n in _numbers(v)]
    return []


def test_a_row_carries_the_router_decision_its_check_the_scores_and_the_trace_id(tmp_path: Path) -> None:
    decision = {"kind": "offer", "card_id": None, "candidates": [{"card_id": "fde-case", "why": "w"}]}
    stand = Stand({"x": [{"decisions": [decision], "trace_id": "ab" * 16}]})
    result = go([case("x", card="fde-case")], stand, tmp_path, Clock())
    r = rows(result)["x"]
    assert r["status"] == "ok"
    assert r["router"]["kind"] == "offer"
    assert r["router"]["card_id"] is None
    candidates = r["router"]["candidates"]
    assert [c if isinstance(c, str) else c["card_id"] for c in candidates] == ["fde-case"]
    assert r["router_ok"] is True
    assert r["scores"] == {"c1": 1, "situation": 1}
    assert r["trace_id"] == "ab" * 16
    assert r["reply"] == "REPLY[x#0]"
    assert r["reasons"]


def test_meta_names_the_schema_the_commit_dirty_only_and_the_exit(tmp_path: Path) -> None:
    result = go([case("x")], Stand({}), tmp_path, Clock(), repo=FakeRepo(head="deadbeef", dirty=True))
    meta = report(result)["meta"]
    assert meta["schema"] == 1
    assert meta["commit"] == "deadbeef"
    assert meta["dirty"] is True
    assert meta["only"] is None
    assert meta["exit"] == result.exit == 0
    assert meta["open"] == []


def test_the_product_cost_is_its_llm_call_tokens_at_the_argon_prices(tmp_path: Path) -> None:
    lines = [
        {"event": "llm_call", "prompt_tokens": 600_000, "output_tokens": 60_000, "thought_tokens": 0},
        {"event": "llm_call", "prompt_tokens": 400_000, "output_tokens": 40_000, "thought_tokens": 0},
    ]
    result = go([case("x")], Stand({"x": [{"lines": lines}]}), tmp_path, Clock(), count=lambda text: 0)
    r = rows(result)["x"]
    assert sorted(_numbers(r["tokens"]))[-2:] == [100_000.0, 1_000_000.0]
    # 1M input × $4/1M + 100k output × $20/1M = $6; the judge counted 0 tokens
    assert any(abs(n - 6.0) < 1e-9 for n in _numbers(report(result)["meta"]))


def test_the_same_moment_twice_gives_the_second_report_a_suffix_and_keeps_the_first(tmp_path: Path) -> None:
    clock = Clock(step=0)
    first = go([case("x")], Stand({}), tmp_path, clock, label="same")
    before_md = Path(first.md_path).read_bytes()
    before_json = Path(first.json_path).read_bytes()
    second = go([case("x")], Stand({}), tmp_path, clock, label="same")
    assert second.exit == 0
    assert Path(second.json_path) != Path(first.json_path)
    assert Path(second.json_path).stem == Path(first.json_path).stem + "-2"
    assert Path(second.md_path).stem == Path(first.md_path).stem + "-2"
    assert Path(first.md_path).read_bytes() == before_md
    assert Path(first.json_path).read_bytes() == before_json
    assert Path(first.json_path).stem.endswith("same")


def test_the_markdown_report_names_every_case_and_says_there_is_no_base(tmp_path: Path) -> None:
    result = go([case("x"), case("d", draft=True)], Stand({}), tmp_path, Clock())
    text = md(result)
    assert "x" in text and "d" in text
    assert "бази немає" in text.lower()
    assert json.loads(Path(result.json_path).read_text(encoding="utf-8"))["rows"]
