"""Contract tests of deep-research-confirm-first: its invariants I2–I4, each on inputs chosen by hand from its
«Domain», rewritten to the deep-research-agent contract (supersede: the proposal is the agent's plan,
«yes» starts the agent and answers the `started` line; I1 — the searches after «yes» — is gone with the search
cycle) (slice tester; expected values written by hand). Every answer reads the topic through a new storage
object on the same folder."""

from pathlib import Path
from typing import Any

from dc_fakes import (
    CARD_REPLY,
    CHANGE,
    DAY,
    DQ,
    ID_A,
    ID_B,
    ID_C,
    INTRO_RAW_A,
    INTRO_RAW_B,
    INTRO_RAW_C,
    PENDING_A,
    PENDING_B,
    PENDING_C,
    PLAN_A,
    PLAN_B,
    PLAN_C,
    PROPOSAL_A,
    PROPOSAL_B,
    PROPOSAL_C,
    RESEARCH_1,
    STARTED,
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
    recorded,
    router_ask,
    router_deep,
    rq,
    say,
    starting,
    store_at,
)

from thinkhow.workspace import Answered, Failed
from thinkhow.workspace.conversation import normalize


def research_raw(tmp_path: Path, ref: Any) -> bytes | None:
    data: bytes | None = rq.raw_research(store_at(tmp_path), ref)
    return data


# ------------------------------------------------------------------ I2


def test_I2_the_answer_that_decides_to_research_deep_makes_no_search_and_writes_no_research(
    tmp_path: Path,
) -> None:
    # the router's «answer» with a deep_question (the model double fails any search call)
    a = tmp_path / "a"
    ref = new_topic(a)
    _, researcher = propose_on_router(a, ref)
    assert researcher.of("start") == []
    assert research_raw(a, ref) is None

    # the facilitator under the card with a deep_question, after a quick search that wrote research.json
    b = tmp_path / "b"
    ref = new_topic(b, "alpha")
    quick = DcLlm(
        streams=[
            Stream(
                ["Оренда в центрі — від 30 євро за метр."],
                card_raw("Оренда в центрі — від 30 євро за метр."),
                fa.FOUND,
            )
        ]
    )
    got, _ = say(b, fac(quick, FakeResearcher()), ref, "Скільки коштує оренда?")
    assert got[-1] == Answered(2), got[-1]
    before = research_raw(b, ref)
    assert before is not None
    llm = DcLlm(streams=[Stream([CARD_REPLY], card_raw(CARD_REPLY, "a_one", DQ))], intros=[INTRO_RAW_A])
    researcher = planned((ID_A, PLAN_A))
    got, _ = say(b, fac(llm, researcher), ref, "Досліди ринок глибоко.")
    assert got[-1] == Answered(4), got[-1]
    assert researcher.of("start") == []
    assert research_raw(b, ref) == before

    # a change of the proposal
    c = tmp_path / "c"
    ref = new_topic(c)
    propose_on_router(c, ref)
    llm = DcLlm(consents=[consent_raw("change")], intros=[INTRO_RAW_B])
    researcher = planned((ID_B, PLAN_B))
    got, _ = say(c, fac(llm, researcher), ref, CHANGE)
    assert got[-1] == Answered(4), got[-1]
    assert researcher.of("start") == []
    assert research_raw(c, ref) is None


# ------------------------------------------------------------------ I3


def test_I3_after_every_successful_answer_the_file_exists_iff_that_answer_proposed_and_holds_it(
    tmp_path: Path,
) -> None:
    ref = new_topic(tmp_path)

    def step(
        facilitate: Any, text: str, want_turn: int, want_file: Any, at: Any = T0, question: Any = None
    ) -> None:
        got, _ = say(tmp_path, facilitate, ref, text, at, question=question)
        assert got[-1] == Answered(want_turn), (text, got[-1])
        assert pending_file(tmp_path, ref) == want_file, text

    # an answer without research (it also writes a chosen step for later): no file
    step(Scripted([plain("Добре. Що зробите першим кроком?", [chosen_step(2)])]), "Шукаю клієнтів.", 2, None)
    # a proposal
    step(
        fac(DcLlm(router=[router_deep()], intros=[INTRO_RAW_A]), planned((ID_A, PLAN_A))),
        "Досліди глибоко.",
        4,
        (4, PENDING_A),
    )
    # a change: the new one, with the number of this answer
    step(
        fac(DcLlm(consents=[consent_raw("change")], intros=[INTRO_RAW_B]), planned((ID_B, PLAN_B))),
        CHANGE,
        6,
        (6, PENDING_B),
    )
    # something else: dropped
    step(
        fac(DcLlm(consents=[consent_raw("other")], router=[router_ask()]), FakeResearcher()),
        "А про нішу?",
        8,
        None,
    )
    # a proposal again, then a failed answer leaves it, then retry with «no»: gone
    step(
        fac(DcLlm(router=[router_deep()], intros=[INTRO_RAW_C]), planned((ID_C, PLAN_C))),
        "Досліди глибше.",
        10,
        (10, PENDING_C),
    )
    got, _ = say(tmp_path, Scripted([[Down("model down")]]), ref, "Ні.")
    assert isinstance(got[-1], Failed)
    assert pending_file(tmp_path, ref) == (10, PENDING_C)
    no = DcLlm(
        consents=[consent_raw("no")], router=[router_deep()], streams=[Stream(list(fa.DELTAS), fa.fact_raw())]
    )
    got, _ = again(tmp_path, fac(no, FakeResearcher()), ref)
    assert got[-1] == Answered(12), got[-1]
    assert pending_file(tmp_path, ref) is None
    # a proposal, then «yes»: gone
    step(
        fac(DcLlm(router=[router_deep()], intros=[INTRO_RAW_A]), planned((ID_A, PLAN_A))),
        "Досліди глибоко.",
        14,
        (14, PENDING_A),
    )
    step(fac(agree_llm(), starting(RESEARCH_1)), "Так.", 16, None)
    # a proposal, a break with the step question before the person's «так»: gone, and no consent read
    step(
        fac(DcLlm(router=[router_deep()], intros=[INTRO_RAW_B]), planned((ID_B, PLAN_B))),
        "Досліди конкурентів.",
        18,
        (18, PENDING_B),
    )
    step(fac(DcLlm(router=[router_ask()]), FakeResearcher()), "Так.", 21, None, T0 + DAY, Q)


# ------------------------------------------------------------------ I4


def test_I4_the_text_shown_equals_the_recorded_answer_on_every_path_of_the_slice(tmp_path: Path) -> None:
    # the proposal on the router's path
    a = tmp_path / "a"
    ref = new_topic(a)
    llm = DcLlm(router=[router_deep()], intros=[INTRO_RAW_A])
    got, shown = say(a, fac(llm, planned((ID_A, PLAN_A))), ref, "Досліди глибоко.")
    assert got[-1] == Answered(2), got[-1]
    assert shown == PROPOSAL_A and recorded(a, ref) == normalize(shown)

    # a change of it
    llm = DcLlm(consents=[consent_raw("change")], intros=[INTRO_RAW_C])
    got, shown = say(a, fac(llm, planned((ID_C, PLAN_C))), ref, CHANGE)
    assert got[-1] == Answered(4), got[-1]
    assert shown == PROPOSAL_C and recorded(a, ref) == normalize(shown)

    # the started line after yes
    b = tmp_path / "b"
    ref = new_topic(b)
    propose_on_router(b, ref)
    got, shown = say(b, fac(agree_llm(), starting(RESEARCH_1)), ref, "Так.")
    assert got[-1] == Answered(4), got[-1]
    assert shown == STARTED and recorded(b, ref) == normalize(shown)

    # the proposal after the card's reply
    d = tmp_path / "d"
    ref = new_topic(d, "alpha")
    llm = DcLlm(streams=[Stream([CARD_REPLY], card_raw(CARD_REPLY, "a_one", DQ))], intros=[INTRO_RAW_B])
    got, shown = say(d, fac(llm, planned((ID_B, PLAN_B))), ref, "Досліди ринок глибоко.")
    assert got[-1] == Answered(2), got[-1]
    assert shown.startswith(CARD_REPLY) and shown.endswith(PROPOSAL_B)
    assert recorded(d, ref) == normalize(shown)
