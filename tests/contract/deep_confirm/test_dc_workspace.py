"""Contract tests of deep-research-confirm-first through `workspace.reply` / `retry` on `LocalStorage`: the
proposal, the person's next turn (yes, change, no, other), `deep_pending.json` between answers, and the
hardest seams 2–6, rewritten to the deep-research-agent contract (supersede: the plan is the agent's, «yes»
starts the agent and answers the `started` line) (slice tester; from the contracts, not the code). Every
answer reads the topic through a new storage object on the same folder: nothing is carried in memory from one
answer to the next."""

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from dc_fakes import (
    ASK_REPLY,
    CARD_PLAIN,
    CARD_REPLY,
    CHANGE,
    DAY,
    DQ,
    FIRST_REPLY_LINE,
    ID_A,
    ID_B,
    INTRO_RAW_A,
    INTRO_RAW_B,
    PENDING_A,
    PENDING_B,
    PLAN_A,
    PLAN_B,
    PROPOSAL_A,
    PROPOSAL_B,
    RESEARCH_1,
    STARTED,
    STEP,
    T0,
    DcLlm,
    Down,
    FakeResearcher,
    Q,
    Scripted,
    Stream,
    again,
    agree_llm,
    card_raw,
    chosen_step,
    consent_raw,
    fa,
    fac,
    new_topic,
    pending_file,
    plain,
    planned,
    propose_on_router,
    propose_under_card,
    put_pending_raw,
    raw_file,
    recorded,
    router_ask,
    router_deep,
    routing_raw,
    rq,
    running_ids,
    say,
    starting,
    store_at,
)

from thinkhow.platform.storage import LocalStorage
from thinkhow.workspace import Answered, Delta, Failed, TopicRef, open_topic, reply, retry
from thinkhow.workspace.conversation import normalize

YES = "Так, запускай."
NO = "Ні, не треба."


# ------------------------------------------------------------------ yes


def test_yes_starts_the_agent_on_the_shown_plan_and_answers_the_started_line(tmp_path: Path) -> None:
    ref = new_topic(tmp_path)
    propose_on_router(tmp_path, ref)
    assert pending_file(tmp_path, ref) == (2, PENDING_A)
    routing_before = routing_raw(tmp_path, ref)

    llm = agree_llm()
    researcher = starting(RESEARCH_1)
    got, shown = say(tmp_path, fac(llm, researcher), ref, YES)
    assert got[-1] == Answered(4), got[-1]
    (start,) = researcher.of("start")
    assert (start[0], start[1], start[3]) == (ID_A, PLAN_A, False)
    assert researcher.of("plan") == []
    assert llm.of("intro") == [] and llm.of("router") == [] and llm.of("stream") == []
    assert len(llm.of("consent")) == 1
    assert shown == STARTED
    assert recorded(tmp_path, ref) == normalize(STARTED)
    assert running_ids(tmp_path, ref) == [RESEARCH_1]
    assert routing_raw(tmp_path, ref) == routing_before
    assert pending_file(tmp_path, ref) is None


# ------------------------------------------------------------------ Seam 2


def test_seam2_a_change_shows_a_new_proposal_for_the_same_question_and_replaces_the_file(
    tmp_path: Path,
) -> None:
    ref = new_topic(tmp_path)
    propose_on_router(tmp_path, ref)
    routing_before = routing_raw(tmp_path, ref)
    llm = DcLlm(consents=[consent_raw("change")], intros=[INTRO_RAW_B])
    researcher = planned((ID_B, PLAN_B))
    got, shown = say(tmp_path, fac(llm, researcher), ref, CHANGE)
    assert got[-1] == Answered(4), got[-1]
    assert shown == PROPOSAL_B
    assert recorded(tmp_path, ref) == normalize(PROPOSAL_B)
    assert pending_file(tmp_path, ref) == (4, PENDING_B)
    assert llm.of("router") == [] and researcher.of("start") == []
    assert researcher.of("plan") == [(CHANGE, ID_A)]
    assert CHANGE in llm.of("intro")[0].text
    assert routing_raw(tmp_path, ref) == routing_before


def test_seam2_other_drops_the_proposal_and_the_reply_goes_the_usual_way(tmp_path: Path) -> None:
    ref = new_topic(tmp_path)
    propose_on_router(tmp_path, ref)
    llm = DcLlm(consents=[consent_raw("other")], router=[router_ask()])
    researcher = FakeResearcher()
    got, shown = say(tmp_path, fac(llm, researcher), ref, "А взагалі, як мені вибрати нішу?")
    assert got[-1] == Answered(4), got[-1]
    assert shown == ASK_REPLY
    assert len(llm.of("consent")) == 1 and len(llm.of("router")) == 1
    assert llm.of("intro") == [] and researcher.calls == []
    assert pending_file(tmp_path, ref) is None


def test_other_does_not_turn_deep_off_a_new_deep_question_gives_a_new_proposal(tmp_path: Path) -> None:
    ref = new_topic(tmp_path)
    propose_on_router(tmp_path, ref)
    llm = DcLlm(consents=[consent_raw("other")], router=[router_deep()], intros=[INTRO_RAW_B])
    researcher = planned((ID_B, PLAN_B))
    got, shown = say(tmp_path, fac(llm, researcher), ref, "Краще досліди конкурентів, це інше питання.")
    assert got[-1] == Answered(4), got[-1]
    assert shown == PROPOSAL_B
    assert pending_file(tmp_path, ref) == (4, PENDING_B)
    assert len(researcher.of("plan")) == 1 and researcher.of("plan")[0][1] is None
    assert researcher.of("start") == []


def test_seam2_a_failed_answer_leaves_the_file_and_retry_reads_the_proposal_again(tmp_path: Path) -> None:
    ref = new_topic(tmp_path)
    propose_on_router(tmp_path, ref)
    before = raw_file(tmp_path, ref, "deep_pending.json")
    got, _ = say(tmp_path, Scripted([[Down("model down")]]), ref, YES)
    assert isinstance(got[-1], Failed), got[-1]
    assert raw_file(tmp_path, ref, "deep_pending.json") == before

    researcher = starting(RESEARCH_1)
    got, shown = again(tmp_path, fac(agree_llm(), researcher), ref)
    assert got[-1] == Answered(4), got[-1]
    (start,) = researcher.of("start")
    assert (start[0], start[1]) == (ID_A, PLAN_A)
    assert shown == STARTED
    assert pending_file(tmp_path, ref) is None


def test_seam2_a_superseded_answer_does_not_touch_the_file(tmp_path: Path) -> None:
    ref = new_topic(tmp_path)
    propose_on_router(tmp_path, ref)
    late = reply(LocalStorage(tmp_path), Scripted([plain("Добре, без дослідження.")]), rq.ALICE, ref, YES, T0)
    for event in late:
        if isinstance(event, Delta):
            break
    else:
        raise AssertionError("no delta before the end")
    change = DcLlm(consents=[consent_raw("change")], intros=[INTRO_RAW_B])
    assert list(retry(LocalStorage(tmp_path), fac(change, planned((ID_B, PLAN_B))), rq.ALICE, ref, T0))[
        -1
    ] == Answered(4)
    assert pending_file(tmp_path, ref) == (4, PENDING_B)
    assert list(late)[-1] == Failed("Superseded")
    assert pending_file(tmp_path, ref) == (4, PENDING_B)


def test_a_pending_file_that_fails_the_check_is_no_proposal_and_is_deleted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    logs: Any = rq.install_log_capture(monkeypatch, capsys)
    old_form = b'{"turn": 2, "pending": {"question": "x", "intro": "y", "questions": ["a", "b"]}}'
    for i, data in enumerate(
        (
            b"not json",
            b'{"turn": 2}',
            old_form,
            b'{"turn": 2, "pending": {"question": "x", "intro": "y", "questions": ["a", "b"]}, "extra": 1}',
        )
    ):
        folder = tmp_path / str(i)
        ref = new_topic(folder)
        put_pending_raw(folder, ref, data)
        llm = DcLlm(router=[router_ask()])
        researcher = FakeResearcher()
        got, shown = say(folder, fac(llm, researcher), ref, YES)
        assert got[-1] == Answered(2), (data, got[-1])
        assert shown == ASK_REPLY
        assert llm.of("consent") == [] and researcher.calls == []
        assert raw_file(folder, ref, "deep_pending.json") is None, data
    assert len(logs.events("deep_pending_stale")) == 4


# ------------------------------------------------------------------ Seam 3


def test_seam3_the_answer_that_proposes_starts_nothing_and_writes_no_research(tmp_path: Path) -> None:
    for folder, card in ((tmp_path / "router", None), (tmp_path / "card", "alpha")):
        ref = new_topic(folder, card)
        llm, researcher = propose_on_router(folder, ref) if card is None else propose_under_card(folder, ref)
        assert researcher.of("start") == []
        assert llm.of("consent") == []
        assert len(researcher.of("plan")) == 1 and len(llm.of("intro")) == 1
        assert rq.raw_research(store_at(folder), ref) is None
        assert running_ids(folder, ref) is None
        assert pending_file(folder, ref) == (2, PENDING_A)


def test_under_the_card_the_proposal_follows_the_card_reply_and_the_card_goes_on(tmp_path: Path) -> None:
    ref = new_topic(tmp_path, "alpha")
    routing_before = routing_raw(tmp_path, ref)
    llm = DcLlm(streams=[Stream([CARD_REPLY], card_raw(CARD_REPLY, "a_one", DQ))], intros=[INTRO_RAW_A])
    got, shown = say(
        tmp_path, fac(llm, planned((ID_A, PLAN_A))), ref, "Хочу продавати консалтинг. Досліди ринок глибоко."
    )
    assert got[-1] == Answered(2), got[-1]
    assert shown.startswith(CARD_REPLY) and shown.endswith(PROPOSAL_A)
    assert shown[len(CARD_REPLY) : -len(PROPOSAL_A)].strip() == ""
    assert recorded(tmp_path, ref) == normalize(shown)
    assert routing_raw(tmp_path, ref) == routing_before
    assert rq.read_map(store_at(tmp_path), ref)["phase_id"] == "a_one"


# ------------------------------------------------------------------ Seam 4


def test_seam4_no_on_the_router_path_ignores_a_new_deep_question_and_answers_the_fact(tmp_path: Path) -> None:
    ref = new_topic(tmp_path)
    propose_on_router(tmp_path, ref)
    llm = DcLlm(
        consents=[consent_raw("no")],
        router=[router_deep()],
        streams=[Stream(list(fa.DELTAS), fa.fact_raw())],
    )
    researcher = FakeResearcher()
    got, shown = say(tmp_path, fac(llm, researcher), ref, NO)
    assert got[-1] == Answered(4), got[-1]
    assert shown == fa.REPLY
    assert len(llm.of("consent")) == 1 and len(llm.of("router")) == 1 and len(llm.of("stream")) == 1
    assert llm.of("intro") == [] and researcher.calls == []
    assert pending_file(tmp_path, ref) is None


def test_seam4_no_under_the_card_ignores_the_facilitators_new_deep_question(tmp_path: Path) -> None:
    ref = new_topic(tmp_path, "alpha")
    propose_under_card(tmp_path, ref)
    llm = DcLlm(
        consents=[consent_raw("no")], streams=[Stream([CARD_PLAIN], card_raw(CARD_PLAIN, "a_one", DQ))]
    )
    researcher = FakeResearcher()
    got, shown = say(tmp_path, fac(llm, researcher), ref, NO)
    assert got[-1] == Answered(4), got[-1]
    assert shown == CARD_PLAIN
    assert recorded(tmp_path, ref) == CARD_PLAIN
    assert len(llm.of("consent")) == 1
    assert llm.of("intro") == [] and researcher.calls == []
    assert pending_file(tmp_path, ref) is None


def test_yes_under_the_card_starts_the_research_without_ending_the_card_or_moving_the_phase(
    tmp_path: Path,
) -> None:
    ref = new_topic(tmp_path, "alpha")
    propose_under_card(tmp_path, ref)
    routing_before = routing_raw(tmp_path, ref)
    llm = agree_llm()
    researcher = starting(RESEARCH_1)
    got, shown = say(tmp_path, fac(llm, researcher), ref, YES)
    assert got[-1] == Answered(4), got[-1]
    assert shown == STARTED
    assert len(researcher.of("start")) == 1 and researcher.of("start")[0][0] == ID_A
    assert llm.of("stream") == [] and llm.of("router") == [] and llm.of("intro") == []
    assert routing_raw(tmp_path, ref) == routing_before
    assert rq.read_map(store_at(tmp_path), ref)["phase_id"] == "a_one"
    assert running_ids(tmp_path, ref) == [RESEARCH_1]
    assert pending_file(tmp_path, ref) is None


# ------------------------------------------------------------------ Seam 5


def test_seam5_the_first_reply_line_goes_into_the_intro_frame_only_on_the_router_path_with_no_model_turn(
    tmp_path: Path,
) -> None:
    # a fresh topic, the router's path: the first answer
    ref = new_topic(tmp_path / "a")
    llm, _ = propose_on_router(tmp_path / "a", ref)
    assert FIRST_REPLY_LINE in llm.of("intro")[0].text

    # the person's first turn failed; a day later turn #2 — still no model turn in the history
    ref = new_topic(tmp_path / "b")
    got, _ = say(tmp_path / "b", Scripted([[Down("model down")]]), ref, "Привіт.")
    assert isinstance(got[-1], Failed)
    llm, _ = propose_on_router(tmp_path / "b", ref, at=T0 + DAY)
    assert FIRST_REPLY_LINE in llm.of("intro")[0].text

    # the router answered before: not the first answer
    ref = new_topic(tmp_path / "c")
    got, _ = say(tmp_path / "c", fac(DcLlm(router=[router_ask()]), FakeResearcher()), ref, "Привіт.")
    assert got[-1] == Answered(2)
    llm, _ = propose_on_router(tmp_path / "c", ref)
    intro = llm.of("intro")[0]
    assert FIRST_REPLY_LINE not in intro.text and FIRST_REPLY_LINE not in intro.system

    # under the card the facilitator already says it: the intro frame does not
    ref = new_topic(tmp_path / "d", "alpha")
    llm, _ = propose_under_card(tmp_path / "d", ref)
    intro = llm.of("intro")[0]
    assert FIRST_REPLY_LINE not in intro.text and FIRST_REPLY_LINE not in intro.system


# ------------------------------------------------------------------ Seam 6


def topic_with_step_and_proposal(tmp_path: Path) -> TopicRef:
    """#1 person, #2 model writes a chosen step; #3 person asks to research deep, #4 the proposal."""
    ref = new_topic(tmp_path)
    got, _ = say(
        tmp_path,
        Scripted([plain("Добре. Що зробите першим кроком?", [chosen_step(2)])]),
        ref,
        "Шукаю клієнтів.",
    )
    assert got[-1] == Answered(2), got[-1]
    propose_on_router(tmp_path, ref)
    assert pending_file(tmp_path, ref) == (4, PENDING_A)
    return ref


def step_question_asked(tmp_path: Path, ref: TopicRef) -> bool:
    turns = [t for s in open_topic(store_at(tmp_path), rq.ALICE, ref, T0 + DAY).sessions for t in s.turns]
    return any(t.no == 5 and t.role == "model" and STEP in t.text for t in turns)


def test_seam6_a_step_question_between_the_proposal_and_yes_is_no_consent(tmp_path: Path) -> None:
    ref = topic_with_step_and_proposal(tmp_path)
    llm = DcLlm(router=[router_ask()])
    researcher = FakeResearcher()
    got, _ = say(tmp_path, fac(llm, researcher), ref, "Так.", T0 + DAY, question=Q)
    assert step_question_asked(tmp_path, ref)
    assert got[-1] == Answered(7), got[-1]
    assert llm.of("consent") == [] and llm.of("intro") == [] and researcher.calls == []
    assert pending_file(tmp_path, ref) is None
    assert running_ids(tmp_path, ref) is None


def test_seam6_retry_after_a_failure_behind_a_step_question_is_no_consent_either(tmp_path: Path) -> None:
    ref = topic_with_step_and_proposal(tmp_path)
    got, _ = say(tmp_path, Scripted([[Down("model down")]]), ref, "Так.", T0 + DAY, question=Q)
    assert isinstance(got[-1], Failed), got[-1]
    assert step_question_asked(tmp_path, ref)
    assert pending_file(tmp_path, ref) == (4, PENDING_A)
    llm = DcLlm(router=[router_ask()])
    researcher = FakeResearcher()
    got, _ = again(tmp_path, fac(llm, researcher), ref, T0 + DAY + timedelta(minutes=1))
    assert got[-1] == Answered(7), got[-1]
    assert llm.of("consent") == [] and llm.of("intro") == [] and researcher.calls == []
    assert pending_file(tmp_path, ref) is None
