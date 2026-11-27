"""Contract tests of deep-research-confirm-first: the types of `facilitation/types.py` and the sections of
`deep.md`, rewritten to the deep-research-agent contract where it changed them (supersede; slice tester; from
the contract «Seam», not the code)."""

import dataclasses
from typing import Any

import pytest
from dc_fakes import DQ, FAILED, ID_A, ID_B, INTRO_A, PLAN_A, PLAN_B, STARTED, api, context, pending
from pydantic import ValidationError

from thinkhow.facilitation import deep
from thinkhow.facilitation import types as ft


def test_pending_deep_holds_the_agents_plan_and_its_id_instead_of_sub_questions() -> None:
    got = pending()
    assert (got.question, got.intro, got.plan, got.plan_id, got.deepest, got.started, got.failed) == (
        DQ,
        INTRO_A,
        PLAN_A,
        ID_A,
        False,
        STARTED,
        FAILED,
    )
    assert "questions" not in ft.PendingDeep.model_fields
    defaulted = ft.PendingDeep(
        question=DQ, intro=INTRO_A, plan=PLAN_A, plan_id=ID_A, started=STARTED, failed=FAILED
    )
    assert defaulted.deepest is False
    good: dict[str, Any] = {
        "question": DQ,
        "intro": INTRO_A,
        "plan": PLAN_A,
        "plan_id": ID_A,
        "started": STARTED,
    }
    for name in good:
        with pytest.raises(ValidationError):
            ft.PendingDeep(**(good | {name: ""}), failed=FAILED)


def test_deep_consent_answer_is_one_of_four_words_and_has_its_own_minute_limit() -> None:
    consent = api(ft, "DeepConsent")
    for word in ("yes", "change", "no", "other"):
        assert consent.model_validate_json(f'{{"answer": "{word}"}}').answer == word
    for bad in ('{"answer": "maybe"}', '{"answer": true}', "{}"):
        with pytest.raises(ValidationError):
            consent.model_validate_json(bad)
    assert consent.llm_timeout_s == 60.0  # measured 2.6–9.7 s (task 752)


def test_deep_proposed_is_a_frozen_event_carrying_the_pending_proposal() -> None:
    proposal = pending()
    event = api(ft, "DeepProposed")(proposal)
    assert event.pending == proposal
    with pytest.raises(dataclasses.FrozenInstanceError):
        event.pending = pending(ID_B, PLAN_B)


def test_facilitation_context_has_pending_deep_none_and_deep_off_false_by_default() -> None:
    ctx = context()
    assert api(ctx, "pending_deep") is None
    assert api(ctx, "deep_off") is False
    proposal = pending()
    given = context(pending_deep=proposal, deep_off=True)
    assert api(given, "pending_deep") == proposal and api(given, "deep_off") is True


def test_deep_md_has_the_one_intro_section_and_consent() -> None:
    assert set(deep.RULES) == {"Вступ", "Згода"}
    assert all(deep.RULES[name].strip() for name in deep.RULES)
