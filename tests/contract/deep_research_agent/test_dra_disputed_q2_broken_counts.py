"""Disputed (Q2): a failure line written for a DeepBroken counts in `Delivery.delivered`, like a report —
the page reloads on `delivered > 0` to show what was written."""

from __future__ import annotations

from pathlib import Path

from dra_fakes import MINUTE, T0, CollectDouble, deliver, new_store, put_running, record, report_ready, seed

from thinkhow.facilitation.types import DeepBroken
from thinkhow.workspace import Delivery


def test_q2_a_broken_or_expired_line_counts_as_delivered(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    ref = seed(store)
    put_running(store, ref, [record("r1", 2), record("r2", 2), record("r3", 2)])
    plan = {"r1": [DeepBroken("failed")], "r2": [DeepBroken("not_found")], "r3": [report_ready("3")]}
    assert deliver(store, CollectDouble(plan), ref, T0 + MINUTE) == Delivery(False, 3)
