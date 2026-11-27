"""Pins of `scripts/live_deep_confirm.py` (tasks 747/754) before deep-research-agent removes it: its three cases
(yes / change / no) pass their own checks on the old deep cycle with the sealed model double of
deep-research-confirm-first. Runs on the code before the change (delete guard, way 1); removed with that script."""

import importlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
for folder in ("deep_confirm", "fact_answer"):
    if str(ROOT / "tests" / "contract" / folder) not in sys.path:
        sys.path.insert(0, str(ROOT / "tests" / "contract" / folder))

dc: Any = importlib.import_module("dc_fakes")
fa: Any = importlib.import_module("fa_fakes")
_spec = importlib.util.spec_from_file_location("live_deep_confirm", ROOT / "scripts" / "live_deep_confirm.py")
assert _spec is not None and _spec.loader is not None
live: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(live)

from thinkhow.platform.storage import LocalStorage  # noqa: E402


def _run(tmp_path: Path, case: Any, llm: Any) -> Any:
    run = live.Run()
    case(run, LocalStorage(tmp_path), live.Recorder(llm), fa.knowledge())
    return run


def test_case_yes_passes_its_checks_on_the_old_cycle(tmp_path: Path) -> None:
    llm = dc.DcLlm(
        router=[dc.router_deep()],
        plans=[dc.PLAN_RAW_1],
        consents=[dc.consent_raw("yes")],
        reports=[dc.REPORT_RAW],
    )
    assert _run(tmp_path, live.case_yes, llm).failed == []


def test_case_change_passes_its_checks_on_the_old_cycle(tmp_path: Path) -> None:
    changed = json.dumps(
        {"intro": dc.INTRO_2, "questions": list(dc.PLAN_2), "question": "Хто конкуренти в консалтингу?"},
        ensure_ascii=False,
    )
    llm = dc.DcLlm(
        router=[dc.router_deep()], plans=[dc.PLAN_RAW_1, changed], consents=[dc.consent_raw("change")]
    )
    assert _run(tmp_path, live.case_change, llm).failed == []


def test_case_no_passes_its_checks_on_the_old_cycle(tmp_path: Path) -> None:
    llm = dc.DcLlm(
        router=[dc.router_deep(), dc.router_deep()],
        plans=[dc.PLAN_RAW_1],
        consents=[dc.consent_raw("no")],
        streams=[dc.Stream(fa.DELTAS, fa.fact_raw())],
    )
    assert _run(tmp_path, live.case_no, llm).failed == []
