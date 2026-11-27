"""Contract tests of deep-research-agent through the web app: `GET …/research`, the page's «йде»,
the restart (Seam 4) and `build_deps` without a key (Seam 5) (slice tester; from the contract)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from dra_fakes import (
    ALICE,
    REPO,
    T0,
    CollectDouble,
    DraLlm,
    Scripted,
    Stream,
    fa,
    new_store,
    put_running,
    read_doc,
    record,
    report,
    report_ready,
    router_deep,
    running_ids,
    seed,
    sw,
    turns,
    upd,
)
from fastapi.testclient import TestClient

from thinkhow.facilitation import respond
from thinkhow.facilitation.types import DeepBroken, DeepProposed, DeepRunning, DeepStarted, ReplyDelta
from thinkhow.platform.identity import IapIdentity
from thinkhow.platform.speech import ScriptedSpeech
from thinkhow.platform.storage import LocalStorage
from thinkhow.web.server import Deps, create_app
from thinkhow.workspace import TopicRef

DQ = "Як Mittelstand купує консалтинг?"
STARTED = "Дослідження запущено — можна писати далі; звіт з'явиться тут."
DEEP_RUNNING = "Дослідження йде — можна писати далі або піти; звіт з'явиться тут, щойно буде готовий."
DEEP_BROKEN = "Глибоке дослідження не вдалося завершити. Можна попросити ще раз."
DEEP_EXPIRED = (
    "Результат дослідження вже недоступний: Google зберігає його 7 днів, а тему за цей час не відкривали. "
    "Можна попросити ще раз."
)
CARDS = REPO / "cards"
CLOUD = {
    "THINKHOW_LOCAL": "false",
    "THINKHOW_USERS_BUCKET": "users-b",
    "THINKHOW_SYSTEM_BUCKET": "system-b",
    "THINKHOW_OWNER_EMAIL": "owner@example.com",
}


def client(tmp_path: Path, store: LocalStorage, collect: Any = None, facilitate: Any = None) -> TestClient:
    deps = Deps(
        storage=store,
        identity=IapIdentity("aud-test", sw.verify_fake),
        settings=sw.settings_for(tmp_path),
        facilitate=facilitate if facilitate is not None else Scripted([]),
        now=lambda: T0,
        speech=ScriptedSpeech("(локальний режим) розпізнаний текст"),
        collect=collect,
    )
    return TestClient(create_app(deps), raise_server_exceptions=False, follow_redirects=False)


def topic_url(ref: TopicRef, tail: str = "") -> str:
    return f"/topics/{ref.uid}/{ref.topic_id}{tail}"


def ready_topic(tmp_path: Path) -> tuple[LocalStorage, TopicRef]:
    store = new_store(tmp_path)
    sw.choose_language(store, ALICE)
    ref = seed(store)
    return store, ref


def test_research_route_delivers_and_answers_running_and_delivered(tmp_path: Path) -> None:
    store, ref = ready_topic(tmp_path)
    put_running(store, ref, [record("r-A", 2, DQ), record("r-B", 2, DQ)])
    collect = CollectDouble({"r-A": [report_ready("A")], "r-B": [report_ready("B")]})
    r = client(tmp_path, store, collect).get(topic_url(ref, "/research"), headers=sw.H_ALICE)
    assert r.status_code == 200, r.text
    assert r.json() == {"running": False, "delivered": 2}
    assert sorted(t[2] for t in turns(store, ref)[2:]) == sorted([report("A"), report("B")])
    store2, ref2 = ready_topic(tmp_path / "running")
    put_running(store2, ref2, [record("r-C", 2, DQ)])
    r = client(tmp_path / "running", store2, CollectDouble({"r-C": [DeepRunning()]})).get(
        topic_url(ref2, "/research"), headers=sw.H_ALICE
    )
    assert r.status_code == 200 and r.json() == {"running": True, "delivered": 0}


def test_research_route_writes_the_persons_words_for_a_broken_and_an_expired_research(tmp_path: Path) -> None:
    for name, reason, words in (("broken", "failed", DEEP_BROKEN), ("expired", "not_found", DEEP_EXPIRED)):
        store, ref = ready_topic(tmp_path / name)
        put_running(store, ref, [record("r-A", 2)])
        r = client(tmp_path / name, store, CollectDouble({"r-A": [DeepBroken(reason)]})).get(
            topic_url(ref, "/research"), headers=sw.H_ALICE
        )
        assert r.status_code == 200, (name, r.text)
        assert r.json()["running"] is False
        assert turns(store, ref)[-1] == (3, "model", words), name


def test_research_route_without_collect_is_not_running_and_nothing_delivered(tmp_path: Path) -> None:
    store, ref = ready_topic(tmp_path)
    put_running(store, ref, [record("r-A", 2)])
    r = client(tmp_path, store, None).get(topic_url(ref, "/research"), headers=sw.H_ALICE)
    assert r.status_code == 200, r.text
    assert r.json() == {"running": False, "delivered": 0}
    assert running_ids(store, ref) == ["r-A"]


def test_the_topic_page_shows_researching_and_never_delivers(tmp_path: Path) -> None:
    store, ref = ready_topic(tmp_path)
    collect = CollectDouble({"r-A": [report_ready("A")]})
    app = client(tmp_path, store, collect)
    page = sw.Page(app.get(topic_url(ref), headers=sw.H_ALICE).text)
    assert not page.has_id("researching")
    put_running(store, ref, [record("r-A", 2)])
    r = app.get(topic_url(ref), headers=sw.H_ALICE)
    assert r.status_code == 200
    page = sw.Page(r.text)
    assert page.has_id("researching")
    attrs = [a for t, a in page.tags if a.get("id") == "researching"]
    assert attrs and attrs[0].get("class") == "researching" and attrs[0].get("role") == "status"
    assert [t for t, a in page.tags if a.get("id") == "researching"] == ["p"]
    assert page.text_of("researching").strip() == DEEP_RUNNING
    assert collect.calls == []
    assert running_ids(store, ref) == ["r-A"] and len(turns(store, ref)) == 2


def test_seam4_a_research_started_in_one_process_is_delivered_by_a_new_app_on_the_same_storage(
    tmp_path: Path,
) -> None:
    store = new_store(tmp_path)
    sw.choose_language(store, ALICE)
    ref = seed(store)
    first = client(
        tmp_path,
        store,
        None,
        Scripted([[STARTED, DeepStarted("v1_research_77", DQ, False), upd(STARTED)]]),
    )
    r = first.post(topic_url(ref, "/reply"), data={"text": "Так, запускай."}, headers=sw.H_ALICE)
    assert r.status_code == 200, r.text
    assert running_ids(LocalStorage(tmp_path / "data"), ref) == ["v1_research_77"]
    del first

    collect = CollectDouble({"v1_research_77": [report_ready("77")]})
    second = client(tmp_path, LocalStorage(tmp_path / "data"), collect)
    page = sw.Page(second.get(topic_url(ref), headers=sw.H_ALICE).text)
    assert page.has_id("researching")
    r = second.get(topic_url(ref, "/research"), headers=sw.H_ALICE)
    assert r.json() == {"running": False, "delivered": 1}
    assert collect.calls == ["v1_research_77"]
    html = second.get(topic_url(ref), headers=sw.H_ALICE).text
    page = sw.Page(html)
    assert not page.has_id("researching")
    assert "Звіт 77" in page.text()
    assert 'href="https://a.example/77"' in html
    assert read_doc(LocalStorage(tmp_path / "data"), ref, "research.json")["entries"][-1]["report"] == report(
        "77"
    )


class GenaiFactory:
    def __init__(self) -> None:
        self.made: list[dict[str, Any]] = []

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        self.made.append(dict(kwargs))
        return self


def test_seam5_build_deps_gives_collect_only_when_there_is_a_researcher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from thinkhow import knowledge
    from thinkhow.web import app as web_app

    store = LocalStorage(tmp_path / "cloud")
    knowledge.seed(store, CARDS)
    monkeypatch.setattr(web_app, "make_storage", lambda settings: store)
    monkeypatch.setattr("google.genai.Client", GenaiFactory())
    assert web_app.build_deps(CLOUD, CARDS).collect is None
    keyed = web_app.build_deps(CLOUD | {"THINKHOW_GEMINI_API_KEY": "k-test-123"}, CARDS)
    assert callable(keyed.collect)
    local = web_app.build_deps(
        {
            "THINKHOW_LOCAL": "true",
            "THINKHOW_LOCAL_DIR": str(tmp_path / "local"),
            "THINKHOW_OWNER_EMAIL": "o@x.y",
        },
        CARDS,
    )
    assert callable(local.collect)
    # the router's deep_question without a researcher: the quick answer, not a proposal
    llm = DraLlm(router=[router_deep(DQ)], streams=[Stream(fa.DELTAS, fa.fact_raw())])
    items = list(
        respond(fa.context(routing=(), text="Досліди глибоко ціни на Octavia."), fa.knowledge(), llm, None)
    )
    assert not any(isinstance(i, DeepProposed) for i in items)
    assert fa.REPLY in "".join(i.text for i in items if isinstance(i, ReplyDelta))
    assert llm.of("intro") == []
