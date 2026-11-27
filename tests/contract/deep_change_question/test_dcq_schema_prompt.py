"""Contract tests of deep-change-question, rewritten to the deep-research-agent contract (supersede): the
optional schema field `DeepIntro.question`, and the change state line in the frame of the «Вступ» call only
on a change (slice tester; from the contract «Seam», not the code)."""

from typing import Any

from dcq_fakes import (
    CHANGE,
    CHANGE_PREFIX,
    DQ,
    DQ2,
    FAILED,
    INTRO,
    PLAN_1,
    PLAN_2,
    STARTED,
    dra,
    intro_with,
    pending_of,
)

from thinkhow.facilitation import deep
from thinkhow.facilitation.types import DeepIntro
from thinkhow.platform.research import Planned


def test_deep_intro_has_an_optional_question_field_where_empty_and_blank_are_valid() -> None:
    schema = DeepIntro.model_json_schema()
    assert "question" in schema["properties"]
    assert "question" not in schema.get("required", [])
    for value in (None, "", "   "):
        DeepIntro.model_validate_json(intro_with(value))
    given: Any = DeepIntro.model_validate_json(intro_with(DQ2))
    assert given.question == DQ2
    intro: Any = DeepIntro.model_validate_json(intro_with())
    assert intro.question is None
    assert (intro.intro, intro.started, intro.failed, intro.deepest) == (INTRO, STARTED, FAILED, False)


def test_the_intro_frame_carries_the_change_line_before_the_persons_reply_only_on_a_change() -> None:
    changed = dra.DraLlm(intros=[intro_with()])
    before = pending_of(DQ)
    researcher = dra.FakeResearcher(plans=[Planned("v1_plan_B", PLAN_2)])
    list(
        deep.deep_changed(before, dra.context(text=CHANGE, pending_deep=before), changed, researcher, dra.REV)
    )
    frame = changed.of("intro")[0].text
    assert CHANGE_PREFIX in frame
    assert frame.index(CHANGE_PREFIX) < frame.rindex(CHANGE)

    for first in (True, False):
        plain = dra.DraLlm(intros=[intro_with()])
        researcher = dra.FakeResearcher(plans=[Planned("v1_plan_A", PLAN_1)])
        ctx = dra.context(history=[], turn_no=1) if first else dra.context()
        deep.propose(DQ, ctx, plain, researcher, dra.REV, first)
        assert CHANGE_PREFIX not in plain.of("intro")[0].text, first
