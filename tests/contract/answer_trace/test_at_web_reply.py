"""answer-trace through the web layer: `POST /reply` via `create_app` and `TestClient` (task 764).

The sealed contract tests call `workspace.reply` directly, so they do not see the answer as `_Finishing` and
`_sse` run it: a worker thread under a copy of the request's context. A change there that resumes the
generator in another context per chunk (e.g. `iterate_in_threadpool`) would lose the current span after the
first yield — `route` and `lead` become no-op spans and `routing.json` gets `trace_id` None. This test reads
the spans and `routing.json` after a real request.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from at_fakes import (
    ALICE,
    T0,
    Plan,
    choose,
    configure,
    decisions,
    hex32,
    memory,
    one,
    parent_id,
    reset_tracing,
    scripted,
    span_id,
    spans,
    store_at,
    topic,
    trace_of,
)
from fastapi.testclient import TestClient

from thinkhow.platform.config import load_settings
from thinkhow.platform.identity import FixedIdentity, Identity
from thinkhow.platform.speech import ScriptedSpeech
from thinkhow.web.server import Deps, create_app
from thinkhow.workspace import set_language


@pytest.fixture(autouse=True)
def fresh_trace() -> Iterator[None]:
    reset_tracing()
    yield
    reset_tracing()


def test_post_reply_keeps_route_and_lead_under_the_reply_root_and_writes_its_trace_id(tmp_path: Path) -> None:
    exporter = memory()
    configure(exporter)
    store = store_at(tmp_path / "data")
    set_language(store, ALICE, "uk-UA")
    ref = topic(store)
    deps = Deps(
        storage=store,
        identity=FixedIdentity(Identity(id=ALICE.id, email=ALICE.email)),
        settings=load_settings({"THINKHOW_LOCAL": "true", "THINKHOW_LOCAL_DIR": str(tmp_path)}),
        facilitate=scripted(Plan(router=choose("alpha"))),
        now=lambda: T0,
        speech=ScriptedSpeech("(локальний режим) розпізнаний текст"),
    )
    client = TestClient(create_app(deps), raise_server_exceptions=False)

    response = client.post(
        f"/topics/{ref.uid}/{ref.topic_id}/reply", data={"text": "Хочу відкрити кав'ярню."}
    )

    assert response.status_code == 200
    assert "event: answered" in response.text
    got = spans(exporter)
    root, route, lead = one(got, "reply"), one(got, "route"), one(got, "lead")
    assert root.parent is None
    assert parent_id(route) == span_id(root)
    assert parent_id(lead) == span_id(root)
    assert {trace_of(s) for s in got} == {trace_of(root)}
    [decision] = decisions(store, ref)
    assert decision["trace_id"] == hex32(trace_of(root))
