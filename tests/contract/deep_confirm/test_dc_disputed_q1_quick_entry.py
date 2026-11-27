"""Disputed test of deep-research-confirm-first (question Q1; answered and sealed), rewritten to the
deep-research-agent contract (supersede: the proposal is the agent's plan).

Q1: I2 says the answer that decides to research deep «не пише в research.json», while «Швидкий пошук у
відповіді (S1 research-quick) — без змін». Under the card one answer can carry both: the facilitator's own
quick search (its stream found sources) and a deep_question. The reading taken: I2 is about the deep cycle —
that answer adds no deep entry and starts nothing; the quick search's entry of the same answer is written as
before.
"""

from pathlib import Path

from dc_fakes import (
    CARD_REPLY,
    DQ,
    ID_A,
    INTRO_RAW_A,
    PENDING_A,
    PLAN_A,
    PROPOSAL_A,
    DcLlm,
    Stream,
    card_raw,
    fa,
    fac,
    new_topic,
    pending_file,
    planned,
    rq,
    say,
    store_at,
)

from thinkhow.workspace import Answered


def test_q1_a_proposal_under_the_card_keeps_the_quick_search_entry_of_the_same_answer(tmp_path: Path) -> None:
    ref = new_topic(tmp_path, "alpha")
    stream = Stream([CARD_REPLY], card_raw(CARD_REPLY, "a_one", DQ), fa.FOUND)
    llm = DcLlm(streams=[stream], intros=[INTRO_RAW_A])
    researcher = planned((ID_A, PLAN_A))
    got, shown = say(
        tmp_path, fac(llm, researcher), ref, "Скільки коштує консалтинг? І досліди ринок глибоко."
    )
    assert got[-1] == Answered(2), got[-1]
    assert shown.startswith(CARD_REPLY) and shown.endswith(PROPOSAL_A)
    assert researcher.of("start") == []
    entries = rq.read_research(store_at(tmp_path), ref)
    assert entries is not None
    assert [(e["turn"], e["depth"]) for e in entries] == [(2, "quick")]
    assert pending_file(tmp_path, ref) == (2, PENDING_A)
