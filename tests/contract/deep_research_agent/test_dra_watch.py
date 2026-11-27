"""Contract tests of deep-research-agent, Seam 6: createResearchWatch of conversation.js."""

from __future__ import annotations

import os
import re
import shutil
import subprocess

import pytest
from dra_fakes import HERE, REPO

FILE = HERE / "dra_watch.test.mjs"


def run_node_test(name: str) -> None:
    node = os.environ.get("THINKHOW_NODE") or shutil.which("node")
    if not node:
        pytest.fail("node not found on PATH nor in THINKHOW_NODE: the JS seam depends on node --test")
    pattern = "^" + re.escape(name) + "$"
    proc = subprocess.run(
        [node, "--test", "--test-reporter=tap", f"--test-name-pattern={pattern}", str(FILE)],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=REPO,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0 and "# pass 1" in out and "# fail 0" in out, out


def test_seam6_starts_with_one_get_at_once_then_every_20_s() -> None:
    run_node_test("start: one GET of the url at once, then an interval of 20 s")


def test_seam6_delivered_and_idle_reloads() -> None:
    run_node_test("delivered and idle: reload")


def test_seam6_delivered_and_not_idle_does_nothing() -> None:
    run_node_test("delivered and not idle: nothing, the watch goes on")


def test_seam6_not_running_nothing_delivered_hides_and_stops() -> None:
    run_node_test("not running, nothing delivered: hide and stop")


def test_seam6_not_running_delivered_idle_reloads_hides_and_stops() -> None:
    run_node_test("not running, delivered, idle: reload, hide and stop")


def test_seam6_not_running_delivered_not_idle_only_stops() -> None:
    run_node_test("not running, delivered, not idle: stop only, no hide, no reload")


def test_seam6_a_get_on_the_way_blocks_the_next_one() -> None:
    run_node_test("a GET still on the way: the next tick sends no new one")
