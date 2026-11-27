"""Contract tests of deep-research-agent through `workspace` on `LocalStorage`: the launch recorded in
deep_running.json (Q17, Seam 11, I7), the agent unavailable (Seam 9), old files (Seam 7), delivery of the
reports (Seams 3, 8, 13, 14; I1, I2, I3, I5) (slice tester; from the contract, not the code)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from dra_fakes import (
    ALICE,
    BOB,
    BROKEN_TEXT,
    DAY,
    EXPIRED_TEXT,
    MINUTE,
    OWNER,
    T0,
    ArmedStorage,
    CollectDouble,
    Down,
    DraLlm,
    FakeResearcher,
    Scripted,
    Stream,
    add_running,
    again,
    card_raw,
    consent_raw,
    deliver,
    fa,
    fac,
    install_logs,
    intro_raw,
    make_awaiting,
    new_store,
    pending,
    plain,
    put_pending,
    put_raw,
    put_research,
    put_running,
    read_doc,
    read_raw,
    record,
    report,
    report_ready,
    report_sources,
    research_entries,
    router_deep,
    rq,
    running_ids,
    say,
    seed,
    sessions,
    snapshot,
    turns,
    unavailable,
    upd,
)

from thinkhow.facilitation.types import DeepBroken, DeepRunning, DeepStarted
from thinkhow.platform.storage import LocalStorage
from thinkhow.workspace import Answered, Delivery, TopicNotFound, TopicRef, delete_topic, open_topic

DQ = "Як Mittelstand купує консалтинг?"
STARTED = "Дослідження запущено — можна писати далі; звіт з'явиться тут."
FAILED = "Не вдалося запустити дослідження; можна попросити пізніше."
NOW = T0 + MINUTE
YES = "Так, запускай."


def last_turn(store: LocalStorage, ref: TopicRef, at: Any = NOW) -> tuple[int, str, str]:
    return turns(store, ref, at)[-1]


def proposal_waiting(store: LocalStorage) -> TopicRef:
    """A topic whose answer 2 showed a proposal (deep_pending.json, turn 2)."""
    ref = seed(store)
    put_pending(store, ref, 2, pending(plan_id="v1_plan_A", question=DQ, started=STARTED, failed=FAILED))
    return ref


# --- the launch (Q17) ---


def test_deep_started_is_recorded_with_its_answer_turn_and_the_proposal_is_gone(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    ref = proposal_waiting(store)
    facilitate = Scripted([[STARTED, DeepStarted("v1_research_1", DQ, True), upd(STARTED)]])
    got, text = say(store, facilitate, ref, YES, NOW)
    assert got[-1] == Answered(4), got[-1]
    assert facilitate.contexts[0].pending_deep is not None
    assert text == STARTED
    assert last_turn(store, ref) == (4, "model", STARTED)
    doc = read_doc(store, ref, "deep_running.json")
    assert [(r["id"], r["turn"], r["question"], r["deepest"]) for r in doc["researches"]] == [
        ("v1_research_1", 4, DQ, True)
    ]
    assert "started_at" in doc["researches"][0]
    assert read_raw(store, ref, "deep_pending.json") is None


def test_seam11_the_launch_is_recorded_before_any_exit_of_the_answer(tmp_path: Path) -> None:
    def arm(store: ArmedStorage) -> None:
        store.armed = True

    def check(store: LocalStorage, ref: TopicRef, rid: str) -> None:
        assert running_ids(store, ref) == [rid]
        assert read_raw(store, ref, "deep_pending.json") is None

    # (a) the facilitator gives no answer
    store = ArmedStorage(tmp_path / "a")
    ref = proposal_waiting(store)
    got, _ = say(store, Scripted([[DeepStarted("r-a", DQ, False)]]), ref, YES, NOW)
    assert type(got[-1]).__name__ == "Failed", got[-1]
    check(store, ref, "r-a")
    after = Scripted([plain("Відповідь.")])
    again(store, after, ref, NOW)
    assert after.contexts[0].pending_deep is None

    # (b) another answer was written meanwhile (Superseded)
    store = ArmedStorage(tmp_path / "b")
    ref = proposal_waiting(store)
    other = Scripted([plain("Інша відповідь.")])
    script = [STARTED, DeepStarted("r-b", DQ, False), lambda: again(store, other, ref, NOW), upd(STARTED)]
    got, _ = say(store, Scripted([script]), ref, YES, NOW)
    assert type(got[-1]).__name__ == "Failed", got[-1]
    check(store, ref, "r-b")
    after = Scripted([plain("Відповідь.")])
    say(store, after, ref, YES, NOW)
    assert after.contexts[0].pending_deep is None

    # (c) writing conversation.md fails
    store = ArmedStorage(tmp_path / "c")
    ref = proposal_waiting(store)
    script = [STARTED, DeepStarted("r-c", DQ, False), lambda: arm(store), upd(STARTED)]
    try:
        say(store, Scripted([script]), ref, YES, NOW)
    except Exception:  # a failed write may come out of reply
        pass
    store.armed = False
    check(store, ref, "r-c")
    after = Scripted([plain("Відповідь.")])
    again(store, after, ref, NOW)
    assert after.contexts[0].pending_deep is None

    # (d) the stream raises after DeepStarted
    store = ArmedStorage(tmp_path / "d")
    ref = proposal_waiting(store)
    got, _ = say(store, Scripted([[STARTED, DeepStarted("r-d", DQ, False), Down("down")]]), ref, YES, NOW)
    assert type(got[-1]).__name__ == "Failed", got[-1]
    check(store, ref, "r-d")
    after = Scripted([plain("Відповідь.")])
    again(store, after, ref, NOW)
    assert after.contexts[0].pending_deep is None


def test_I7_once_start_returned_an_id_it_is_in_deep_running_and_the_proposal_is_gone_whatever_the_end(
    tmp_path: Path,
) -> None:
    # Answered
    store = ArmedStorage(tmp_path / "1")
    ref = proposal_waiting(store)
    researcher = FakeResearcher(starts=["r-1"])
    got, _ = say(store, fac(DraLlm(consents=[consent_raw("yes")]), researcher), ref, YES, NOW)
    assert got[-1] == Answered(4), got[-1]
    assert running_ids(store, ref) == ["r-1"]
    assert read_raw(store, ref, "deep_pending.json") is None

    # the write of the answer fails after start
    store = ArmedStorage(tmp_path / "2")
    ref = proposal_waiting(store)

    def start_then_break() -> str:
        store.armed = True
        return "r-2"

    researcher = FakeResearcher(starts=[start_then_break])
    try:
        say(store, fac(DraLlm(consents=[consent_raw("yes")]), researcher), ref, YES, NOW)
    except Exception:  # the files are checked after it
        pass
    store.armed = False
    assert running_ids(store, ref) == ["r-2"]
    assert read_raw(store, ref, "deep_pending.json") is None

    # another answer was written while the agent started (Superseded)
    store3 = ArmedStorage(tmp_path / "3")
    ref3 = proposal_waiting(store3)

    def start_while_answered() -> str:
        again(store3, Scripted([plain("Інша відповідь.")]), ref3, NOW)
        return "r-3"

    researcher = FakeResearcher(starts=[start_while_answered])
    got, _ = say(store3, fac(DraLlm(consents=[consent_raw("yes")]), researcher), ref3, YES, NOW)
    assert type(got[-1]).__name__ == "Failed", got[-1]
    assert running_ids(store3, ref3) == ["r-3"]
    assert read_raw(store3, ref3, "deep_pending.json") is None
    assert len(researcher.of("start")) == 1


# --- Seam 9: the agent unavailable ---


def test_seam9_an_unavailable_agent_never_leaves_the_turn_unanswered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    logs = install_logs(monkeypatch, capsys)
    intro = intro_raw("Ось план агента.", STARTED, FAILED)
    card_reply = "Звучить як питання ринку. Що для вас тут найважливіше?"

    # with_deep: the card asked for deep research, the plan fails → the card's answer without a proposal
    store = new_store(tmp_path / "with_deep")
    ref = seed(store)
    rq.put_routing(store, ref, [rq.d_choose(1, "alpha")])
    llm = DraLlm(streams=[Stream([card_reply], card_raw(card_reply, "a_one", DQ))], intros=[intro])
    got, _ = say(store, fac(llm, FakeResearcher(plans=[unavailable()])), ref, "Досліди ринок глибоко.", NOW)
    assert got[-1] == Answered(4), got[-1]
    assert last_turn(store, ref) == (4, "model", card_reply)
    assert read_raw(store, ref, "deep_pending.json") is None
    assert len(logs.events("deep_unavailable")) >= 1

    # deep_offer: the router asked for deep research, the plan fails → the quick fact answer
    store = new_store(tmp_path / "deep_offer")
    ref = seed(store)
    llm = DraLlm(router=[router_deep(DQ)], streams=[Stream(fa.DELTAS, fa.fact_raw())], intros=[intro])
    got, _ = say(store, fac(llm, FakeResearcher(plans=[unavailable()])), ref, "Досліди глибоко ціни.", NOW)
    assert got[-1] == Answered(4), got[-1]
    assert fa.REPLY in last_turn(store, ref)[2]
    assert read_raw(store, ref, "deep_pending.json") is None
    assert len(logs.events("deep_unavailable")) >= 2

    # a change: the new plan fails → an ordinary answer, the proposal is gone
    store = new_store(tmp_path / "change")
    ref = proposal_waiting(store)
    rq.put_routing(store, ref, [rq.d_choose(1, "alpha")])
    llm = DraLlm(
        consents=[consent_raw("change")],
        intros=[intro],
        streams=[Stream([card_reply], card_raw(card_reply, "a_one"))],
    )
    got, _ = say(store, fac(llm, FakeResearcher(plans=[unavailable()])), ref, "Додай конкурентів.", NOW)
    assert got[-1] == Answered(4), got[-1]
    assert last_turn(store, ref) == (4, "model", card_reply)
    assert read_raw(store, ref, "deep_pending.json") is None
    assert len(logs.events("deep_unavailable")) >= 3

    # «так»: start fails → the proposal's own sentence, nothing runs
    store = new_store(tmp_path / "yes")
    ref = proposal_waiting(store)
    researcher = FakeResearcher(starts=[unavailable()])
    got, _ = say(store, fac(DraLlm(consents=[consent_raw("yes")]), researcher), ref, YES, NOW)
    assert got[-1] == Answered(4), got[-1]
    assert last_turn(store, ref) == (4, "model", FAILED)
    assert read_raw(store, ref, "deep_pending.json") is None
    assert read_raw(store, ref, "deep_running.json") is None
    assert len(logs.events("deep_unavailable")) >= 4


# --- Seam 7: old files ---


def test_seam7_an_old_deep_pending_is_no_proposal_the_file_goes_and_the_turn_is_answered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    logs = install_logs(monkeypatch, capsys)
    old = {"question": DQ, "intro": "Дослідю ринок — дві хвилини.", "questions": ["Хто купує?", "Скільки?"]}
    for name, doc in (("wrapped", {"turn": 2, "pending": old}), ("bare", old)):
        store = new_store(tmp_path / name)
        ref = seed(store)
        put_raw(store, ref, "deep_pending.json", json.dumps(doc, ensure_ascii=False).encode())
        facilitate = Scripted([plain("Звичайна відповідь.")])
        got, _ = say(store, facilitate, ref, YES, NOW)
        assert got[-1] == Answered(4), (name, got[-1])
        assert facilitate.contexts[0].pending_deep is None
        assert last_turn(store, ref) == (4, "model", "Звичайна відповідь.")
        assert read_raw(store, ref, "deep_pending.json") is None
    assert len(logs.events("deep_pending_stale")) == 2


def test_seam7_an_old_deep_running_is_deleted_with_a_log_line_and_nothing_collected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    logs = install_logs(monkeypatch, capsys)
    for name, data in (("fields", b'{"researches": [{"id": "r1"}]}'), ("garbage", b"not json at all")):
        store = new_store(tmp_path / name)
        ref = seed(store)
        put_raw(store, ref, "deep_running.json", data)
        collect = CollectDouble({})
        assert deliver(store, collect, ref, NOW) == Delivery(False, 0), name
        assert collect.calls == []
        assert read_raw(store, ref, "deep_running.json") is None
        assert len(turns(store, ref, NOW)) == 2
    assert len(logs.events("deep_running_stale")) == 2


# --- delivery ---


def test_without_deep_running_delivery_is_false_zero_and_writes_nothing(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    ref = seed(store)
    before = snapshot(store, ref)
    collect = CollectDouble({})
    assert deliver(store, collect, ref, NOW) == Delivery(False, 0)
    assert collect.calls == [] and snapshot(store, ref) == before


def test_a_ready_report_becomes_the_next_model_turn_and_a_deep_research_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    logs = install_logs(monkeypatch, capsys)
    store = new_store(tmp_path)
    ref = seed(store)
    put_running(store, ref, [record("r-A", 2, DQ)])
    collect = CollectDouble({"r-A": [report_ready("A")]})
    assert deliver(store, collect, ref, NOW) == Delivery(False, 1)
    assert collect.calls == ["r-A"]
    view = open_topic(store, ALICE, ref, NOW)
    last = view.sessions[-1].turns[-1]
    assert (last.no, last.role, last.text, last.at) == (3, "model", report("A"), NOW)
    assert research_entries(store, ref) == [
        {
            "turn": 3,
            "depth": "deep",
            "queries": [],
            "sources": report_sources("A"),
            "suggestions_html": None,
            "question": DQ,
            "report": report("A"),
        }
    ]
    assert read_raw(store, ref, "deep_running.json") is None
    lines = logs.events("deep_delivered")
    assert len(lines) == 1
    assert {k: lines[0][k] for k in ("uid", "topic_id", "turn", "research_id")} == {
        "uid": ALICE.id,
        "topic_id": ref.topic_id,
        "turn": 3,
        "research_id": "r-A",
    }


def test_a_report_after_a_closed_session_opens_a_new_session(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    ref = seed(store)
    put_running(store, ref, [record("r-A", 2)])
    later = T0 + DAY
    deliver(store, CollectDouble({"r-A": [report_ready("A")]}), ref, later)
    assert sessions(store, ref, later) == [[1, 2], [3]]


def test_a_broken_research_gives_the_broken_line_and_its_record_goes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    logs = install_logs(monkeypatch, capsys)
    store = new_store(tmp_path)
    ref = seed(store)
    put_running(store, ref, [record("r-A", 2)])
    got = deliver(store, CollectDouble({"r-A": [DeepBroken("budget_exceeded")]}), ref, NOW)
    assert got.running is False
    assert last_turn(store, ref) == (3, "model", BROKEN_TEXT)
    assert read_raw(store, ref, "deep_running.json") is None
    lines = logs.events("deep_broken")
    assert len(lines) == 1
    assert {k: lines[0][k] for k in ("uid", "topic_id", "turn", "research_id", "reason")} == {
        "uid": ALICE.id,
        "topic_id": ref.topic_id,
        "turn": 3,
        "research_id": "r-A",
        "reason": "budget_exceeded",
    }


def test_seam14_a_research_google_no_longer_holds_gives_the_expired_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    logs = install_logs(monkeypatch, capsys)
    store = new_store(tmp_path)
    ref = seed(store)
    put_running(store, ref, [record("r-A", 2)])
    deliver(store, CollectDouble({"r-A": [DeepBroken("not_found")]}), ref, NOW)
    assert last_turn(store, ref) == (3, "model", EXPIRED_TEXT)
    assert all(t[2] != BROKEN_TEXT for t in turns(store, ref, NOW))
    lines = logs.events("deep_broken")
    assert len(lines) == 1 and lines[0]["reason"] == "not_found"


def test_a_failed_collect_keeps_the_record_and_logs_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    logs = install_logs(monkeypatch, capsys)
    store = new_store(tmp_path)
    ref = seed(store)
    put_running(store, ref, [record("r-A", 2)])
    before = snapshot(store, ref)
    got = deliver(store, CollectDouble({"r-A": [unavailable()]}), ref, NOW)
    assert got == Delivery(True, 0)
    assert snapshot(store, ref) == before
    assert len(logs.events("deep_collect_failed")) == 1


def test_a_running_research_stays_and_nothing_is_written(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    ref = seed(store)
    put_running(store, ref, [record("r-A", 2)])
    before = snapshot(store, ref)
    collect = CollectDouble({"r-A": [DeepRunning()]})
    assert deliver(store, collect, ref, NOW) == Delivery(True, 0)
    assert collect.calls == ["r-A"]
    assert snapshot(store, ref) == before


def test_seam3_while_the_persons_turn_awaits_an_answer_delivery_calls_nothing_and_writes_nothing(
    tmp_path: Path,
) -> None:
    store = new_store(tmp_path)
    ref = seed(store)
    make_awaiting(store, ref, "Ще одне питання.", NOW)
    put_running(store, ref, [record("r-A", 2)])
    before = snapshot(store, ref)
    collect = CollectDouble({"r-A": [report_ready("A")]})
    assert deliver(store, collect, ref, NOW) == Delivery(True, 0)
    assert collect.calls == []
    assert snapshot(store, ref) == before


def test_seam8_a_proposal_waiting_for_consent_holds_the_delivery_until_yes(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    ref = seed(store, (("Хочу продавати консалтинг.", "Кому саме?"), ("Досліди ще конкурентів.", "План B…")))
    put_running(store, ref, [record("r-A", 2)])
    put_pending(
        store, ref, 4, pending(plan_id="v1_plan_B", plan="(1) Конкуренти.", question="Хто конкуренти?")
    )
    before = snapshot(store, ref)
    collect = CollectDouble({"r-A": [report_ready("A")], "r-B": [DeepRunning()]})
    assert deliver(store, collect, ref, NOW) == Delivery(True, 0)
    assert collect.calls == [] and snapshot(store, ref) == before
    researcher = FakeResearcher(starts=["r-B"])
    got, _ = say(store, fac(DraLlm(consents=[consent_raw("yes")]), researcher), ref, YES, NOW)
    assert got[-1] == Answered(6), got[-1]
    assert [s[0] for s in researcher.of("start")] == ["v1_plan_B"]
    assert sorted(running_ids(store, ref) or []) == ["r-A", "r-B"]
    assert deliver(store, collect, ref, NOW + MINUTE) == Delivery(True, 1)
    assert turns(store, ref, NOW + MINUTE)[-1] == (7, "model", report("A"))
    assert running_ids(store, ref) == ["r-B"]


def test_seam13_a_turn_or_a_proposal_written_during_collect_stops_the_delivery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    logs = install_logs(monkeypatch, capsys)
    # (a) the person writes while collect runs
    store = new_store(tmp_path / "a")
    ref = seed(store)
    put_running(store, ref, [record("r-A", 2)])
    collect = CollectDouble(
        {"r-A": [lambda: make_awaiting(store, ref, "Нова репліка.", NOW), report_ready("A")]}
    )
    deliver(store, collect, ref, NOW)
    assert turns(store, ref, NOW) == [
        (1, "user", "Хочу продавати консалтинг."),
        (2, "model", "Кому саме?"),
        (3, "user", "Нова репліка."),
    ]
    assert research_entries(store, ref) == []
    assert running_ids(store, ref) == ["r-A"]
    assert len(logs.events("deep_delivery_skipped")) >= 1
    # (b) a proposal is written for the last answer while collect runs
    store = new_store(tmp_path / "b")
    ref = seed(store)
    put_running(store, ref, [record("r-A", 2)])
    collect = CollectDouble({"r-A": [lambda: put_pending(store, ref, 2, pending()), report_ready("A")]})
    deliver(store, collect, ref, NOW)
    assert turns(store, ref, NOW) == [(1, "user", "Хочу продавати консалтинг."), (2, "model", "Кому саме?")]
    assert research_entries(store, ref) == []
    assert running_ids(store, ref) == ["r-A"]
    assert len(logs.events("deep_delivery_skipped")) >= 2


def test_a_stranger_gets_topic_not_found_and_nothing_is_called(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    ref = seed(store)
    put_running(store, ref, [record("r-A", 2)])
    before = snapshot(store, ref)
    collect = CollectDouble({"r-A": [report_ready("A")]})
    with pytest.raises(TopicNotFound):
        deliver(store, collect, ref, NOW, user=BOB)
    assert collect.calls == [] and snapshot(store, ref) == before


def test_open_topic_shows_researching_while_deep_running_has_records(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    ref = seed(store)
    assert open_topic(store, ALICE, ref, NOW).researching is False
    put_running(store, ref, [])
    assert open_topic(store, ALICE, ref, NOW).researching is False
    put_running(store, ref, [record("r-A", 2)])
    assert open_topic(store, ALICE, ref, NOW).researching is True


def test_delete_topic_removes_deep_running_too(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    ref = seed(store)
    put_raw(store, ref, "deep_running.json", b'{"researches": []}')
    delete_topic(store, ALICE, ref)
    assert read_raw(store, ref, "deep_running.json") is None


# --- invariants ---


def test_I1_every_record_either_stays_or_gives_exactly_one_model_turn(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    ref = seed(store)
    put_running(store, ref, [record(f"r{i}", 2) for i in (1, 2, 3, 4)])
    collect = CollectDouble(
        {
            "r1": [DeepRunning(), report_ready("1")],
            "r2": [lambda: add_running(store, ref, record("r5", 2)), report_ready("2")],
            "r3": [DeepBroken("failed")],
            "r4": [RuntimeError("get failed"), report_ready("4")],
            "r5": [DeepRunning(), report_ready("5")],
        }
    )
    texts = {"r1": report("1"), "r2": report("2"), "r3": BROKEN_TEXT, "r4": report("4"), "r5": report("5")}

    def check(at: Any) -> None:
        held = set(running_ids(store, ref) or [])
        said = [t[2] for t in turns(store, ref, at) if t[1] == "model"]
        for rid, text in texts.items():
            assert said.count(text) == (0 if rid in held else 1), (rid, said.count(text), held)

    at = NOW
    for _ in range(4):
        deliver(store, collect, ref, at)
        check(at)
        at += MINUTE
    assert "r5" in collect.calls
    assert running_ids(store, ref) is None
    said = [t[2] for t in turns(store, ref, at) if t[1] == "model"]
    assert all(said.count(text) == 1 for text in texts.values()), said


def test_I2_while_a_turn_or_a_proposal_waits_delivery_changes_no_file_and_calls_no_collect(
    tmp_path: Path,
) -> None:
    records = [record("r1", 2), record("r2", 2)]
    plan = {"r1": [report_ready("1")], "r2": [DeepBroken("failed")]}
    # the person's turn awaits an answer
    store = new_store(tmp_path / "turn")
    ref = seed(store)
    make_awaiting(store, ref, "Питання.", NOW)
    put_running(store, ref, records)
    before, collect = snapshot(store, ref), CollectDouble(plan)
    deliver(store, collect, ref, NOW)
    assert collect.calls == [] and snapshot(store, ref) == before
    # a proposal for the last answer waits
    store = new_store(tmp_path / "proposal")
    ref = seed(store)
    put_pending(store, ref, 2, pending())
    put_running(store, ref, records)
    before, collect = snapshot(store, ref), CollectDouble(plan)
    deliver(store, collect, ref, NOW)
    assert collect.calls == [] and snapshot(store, ref) == before
    # either appears during collect: only what the other request wrote changes
    for name in ("turn-during", "proposal-during"):
        store = new_store(tmp_path / name)
        ref = seed(store)
        put_running(store, ref, records)
        seen: dict[str, bytes] = {}

        def other(
            store: LocalStorage = store, ref: TopicRef = ref, name: str = name, seen: dict[str, bytes] = seen
        ) -> None:
            if name == "turn-during":
                make_awaiting(store, ref, "Питання.", NOW)
            else:
                put_pending(store, ref, 2, pending())
            seen.update(snapshot(store, ref))

        collect = CollectDouble({"r1": [other, report_ready("1")], "r2": [DeepBroken("failed")]})
        deliver(store, collect, ref, NOW)
        assert seen and snapshot(store, ref) == seen, name


def test_I3_delivery_in_someone_elses_topic_changes_no_file(tmp_path: Path) -> None:
    cases: list[tuple[str, bytes | None, bool]] = [
        ("none", None, False),
        ("records", json.dumps({"researches": [record("r-A", 2)]}).encode(), True),
        ("stale", b'{"researches": [{"id": "r-A"}]}', False),
    ]
    for name, data, running in cases:
        store = new_store(tmp_path / name)
        ref = seed(store)
        if data is not None:
            put_raw(store, ref, "deep_running.json", data)
        before = snapshot(store, ref)
        collect = CollectDouble({"r-A": [report_ready("A")]})
        assert deliver(store, collect, ref, NOW, user=OWNER) == Delivery(running, 0), name
        assert collect.calls == [], name
        assert snapshot(store, ref) == before, name


def test_I5_research_json_keeps_every_entry_and_gains_one_per_delivered_report(tmp_path: Path) -> None:
    quick = {
        "turn": 2,
        "depth": "quick",
        "queries": ["Mittelstand Berater"],
        "sources": [{"title": "Studie", "url": "https://s.example/a"}],
        "suggestions_html": "<div>підказки</div>",
        "question": None,
        "report": None,
    }
    old_deep = {
        "turn": 2,
        "depth": "deep",
        "queries": ["q1", "q2"],
        "sources": [],
        "suggestions_html": None,
        "question": "Старе питання?",
        "report": "Старий звіт.",
    }
    for name, existing in (("empty", []), ("filled", [quick, old_deep])):
        store = new_store(tmp_path / name)
        ref = seed(store)
        if existing:
            put_research(store, ref, existing)
        put_running(
            store, ref, [record("r1", 2, "Питання 1?"), record("r2", 2, "Питання 2?"), record("r3", 2)]
        )
        plan = {"r1": [report_ready("1")], "r2": [report_ready("2")], "r3": [DeepBroken("failed")]}
        deliver(store, CollectDouble(plan), ref, NOW)
        entries = research_entries(store, ref)
        assert entries[: len(existing)] == existing, name
        added = entries[len(existing) :]
        assert len(added) == 2, (name, added)
        by_turn = {t[2]: t[0] for t in turns(store, ref, NOW) if t[1] == "model"}
        for n, question in (("1", "Питання 1?"), ("2", "Питання 2?")):
            mine = [e for e in added if e["report"] == report(n)]
            assert len(mine) == 1, (name, n)
            assert mine[0] == {
                "turn": by_turn[report(n)],
                "depth": "deep",
                "queries": [],
                "sources": report_sources(n),
                "suggestions_html": None,
                "question": question,
                "report": report(n),
            }
        # a later delivery appends again and changes nothing before it
        put_running(store, ref, [record("r4", 4, "Питання 4?")])
        deliver(store, CollectDouble({"r4": [report_ready("4")]}), ref, NOW + MINUTE)
        again_entries = research_entries(store, ref)
        assert again_entries[: len(entries)] == entries
        assert len(again_entries) == len(entries) + 1
        assert again_entries[-1]["report"] == report("4")
        assert again_entries[-1]["turn"] == turns(store, ref, NOW + MINUTE)[-1][0]


def test_two_reports_at_once_are_numbered_one_after_another(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    ref = seed(store)
    put_running(store, ref, [record("r1", 2), record("r2", 2)])
    got = deliver(store, CollectDouble({"r1": [report_ready("1")], "r2": [report_ready("2")]}), ref, NOW)
    assert got == Delivery(False, 2)
    rest = turns(store, ref, NOW)[2:]
    assert [(n, role) for n, role, _ in rest] == [(3, "model"), (4, "model")]
    assert sorted(text for _, _, text in rest) == sorted([report("1"), report("2")])
