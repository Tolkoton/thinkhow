"""Contract tests of deep-research-agent, `platform/research.py`: GeminiResearcher on a double of the
Interactions API, ScriptedResearcher, make_researcher (Seams 1, 2, 10, 12; I6) (slice tester)."""

from __future__ import annotations

import re
from typing import Any

import pytest
from dra_fakes import (
    REDIRECT,
    Resolve,
    bad_request,
    cfg_get,
    client_404,
    done_with,
    gemini,
    image_step,
    install_logs,
    interaction,
    not_found,
    out_step,
    plan_answers,
    thought_step,
    user_step,
)

from thinkhow.facilitation.types import LINK
from thinkhow.platform.config import load_settings
from thinkhow.platform.research import (
    AGENT,
    AGENT_MAX,
    Broken,
    GeminiResearcher,
    Planned,
    Ready,
    ResearchUnavailable,
    Running,
    ScriptedResearcher,
    make_researcher,
)

START = "The plan is approved. Start the research; write the report in the language named in the request."
PLAN_BODY = "(1) Знайти, як Mittelstand обирає консультантів.\n(2) Знайти ціни проєктів."
PLAN_TEXT = (
    "**Title:** Консалтинг для Mittelstand\n**Input:** [Розмова]\nЛюдина: Хочу продавати консалтинг.\n"
    "**Research Plan:**\n" + PLAN_BODY + "\n"
)
BRIEF = "Людина: Хочу продавати консалтинг.\n\n[Питання дослідження]\nЯк Mittelstand купує консалтинг?"
LOCAL = {"THINKHOW_LOCAL": "true", "THINKHOW_OWNER_EMAIL": "owner@example.com"}
CLOUD = {
    "THINKHOW_LOCAL": "false",
    "THINKHOW_USERS_BUCKET": "users-b",
    "THINKHOW_SYSTEM_BUCKET": "system-b",
    "THINKHOW_OWNER_EMAIL": "owner@example.com",
}


def absent_or_none(kwargs: dict[str, Any], name: str) -> bool:
    return kwargs.get(name) is None


def check_create(kwargs: dict[str, Any], agent: str, planning: bool) -> None:
    assert kwargs.get("agent") == agent, kwargs
    config = kwargs.get("agent_config")
    assert cfg_get(config, "collaborative_planning") is planning, config
    assert cfg_get(config, "visualization") == "off", config
    assert kwargs.get("background") is True, kwargs
    assert kwargs.get("store") is True, kwargs


# --- plan ---


def test_plan_creates_the_standard_agent_with_planning_polls_until_completed_and_returns_the_plan() -> None:
    researcher, inter, clock = gemini(
        on_create=plan_answers("queued", "in_progress", done_with("x", PLAN_TEXT))
    )
    got = researcher.plan(BRIEF, None)
    assert got == Planned("v1_made_1", PLAN_BODY)
    assert len(inter.creates) == 1
    kwargs = inter.creates[0]
    check_create(kwargs, AGENT, True)
    assert kwargs.get("input") == BRIEF
    assert absent_or_none(kwargs, "previous_interaction_id")
    assert inter.gets[-1] == "v1_made_1" and len(inter.gets) >= 3
    assert clock.sleeps and all(0 < s <= 3.0 for s in clock.sleeps)


def test_plan_with_previous_passes_it_as_previous_interaction_id() -> None:
    researcher, inter, _ = gemini(on_create=plan_answers(done_with("x", PLAN_TEXT)))
    got = researcher.plan("Не треба про ціни.", "v1_plan_A")
    assert got.text == PLAN_BODY
    kwargs = inter.creates[0]
    check_create(kwargs, AGENT, True)
    assert kwargs.get("previous_interaction_id") == "v1_plan_A"
    assert kwargs.get("input") == "Не треба про ціни."


def test_seam12b_plan_text_is_the_part_after_the_last_marker_trimmed() -> None:
    echoed = (
        "**Title:** T\n**Input:** Людина пише: **Research Plan:** (1) луна input, не план\n"
        "**Research Plan:**\n  (1) Справжній крок плану.\n(2) Другий крок.  \n"
    )
    researcher, _, _ = gemini(on_create=plan_answers(done_with("x", echoed)))
    assert researcher.plan(BRIEF, None).text == "(1) Справжній крок плану.\n(2) Другий крок."


def test_plan_without_the_marker_is_the_whole_text_trimmed() -> None:
    researcher, _, _ = gemini(on_create=plan_answers(done_with("x", "\n  (1) Крок без маркера.\n")))
    assert researcher.plan(BRIEF, None).text == "(1) Крок без маркера."


def test_seam10_plan_ends_at_once_with_unavailable_on_every_other_status() -> None:
    for status in (
        "budget_exceeded",
        "requires_action",
        "something_new",
        "failed",
        "cancelled",
        "incomplete",
    ):
        researcher, inter, clock = gemini(on_create=plan_answers(status))
        with pytest.raises(ResearchUnavailable):
            researcher.plan(BRIEF, None)
        assert clock.elapsed < 120.0, (status, clock.elapsed)
        assert len(inter.gets) <= 2, (status, inter.gets)


def test_plan_sdk_errors_and_an_empty_plan_are_unavailable() -> None:
    researcher, _, _ = gemini(create_error=bad_request())
    with pytest.raises(ResearchUnavailable):
        researcher.plan(BRIEF, None)
    researcher, _, _ = gemini(on_create=plan_answers("in_progress", RuntimeError("connection reset")))
    with pytest.raises(ResearchUnavailable):
        researcher.plan(BRIEF, None)
    researcher, _, _ = gemini(on_create=plan_answers(done_with("x", "   \n")))
    with pytest.raises(ResearchUnavailable):
        researcher.plan(BRIEF, None)
    researcher, _, _ = gemini(on_create=plan_answers(interaction("x", "completed")))
    with pytest.raises(ResearchUnavailable):
        researcher.plan(BRIEF, None)


def test_seam12c_a_plan_that_never_ends_is_unavailable_after_plan_timeout_s() -> None:
    researcher, inter, clock = gemini(on_create=plan_answers("in_progress"), plan_timeout_s=120.0, poll_s=3.0)
    with pytest.raises(ResearchUnavailable):
        researcher.plan(BRIEF, None)
    assert 120.0 <= clock.elapsed <= 126.0, clock.elapsed
    researcher, inter, clock = gemini(on_create=plan_answers("queued"), plan_timeout_s=10.0, poll_s=2.0)
    with pytest.raises(ResearchUnavailable):
        researcher.plan(BRIEF, None)
    assert 10.0 <= clock.elapsed <= 14.0, clock.elapsed


# --- start ---


def test_start_standard_continues_the_plan_with_the_fixed_input_and_returns_the_id_without_waiting() -> None:
    researcher, inter, clock = gemini()
    rid = researcher.start("v1_plan_A", PLAN_BODY, BRIEF, False)
    assert rid == "v1_made_1"
    assert len(inter.creates) == 1 and inter.gets == []
    kwargs = inter.creates[0]
    check_create(kwargs, AGENT, False)
    assert kwargs.get("previous_interaction_id") == "v1_plan_A"
    assert kwargs.get("input") == START
    assert clock.sleeps == []


def test_seam2_the_plan_binds_the_agent_plan_never_calls_max_and_max_starts_fresh_with_the_plan() -> None:
    def bound(kwargs: dict[str, Any], iid: str) -> Any:
        previous = kwargs.get("previous_interaction_id")
        if previous is not None and inter.agent_of.get(previous) != kwargs.get("agent"):
            raise bad_request(f"Previous interaction {previous} belongs to a different agent")
        planning = cfg_get(kwargs.get("agent_config"), "collaborative_planning")
        if kwargs.get("agent") == AGENT_MAX and planning:
            return [done_with(iid, "# Звіт Max без плану\n\nУсе дослідження одразу.")]
        return [done_with(iid, PLAN_TEXT)]

    researcher, inter, _ = gemini(on_create=bound)
    first = researcher.plan(BRIEF, None)
    changed = researcher.plan("Додай конкурентів.", first.id)
    assert changed.text == PLAN_BODY
    assert [c.get("agent") for c in inter.creates] == [AGENT, AGENT]
    rid = researcher.start(changed.id, changed.text, BRIEF, True)
    assert rid == "v1_made_3"
    kwargs = inter.creates[2]
    check_create(kwargs, AGENT_MAX, False)
    assert absent_or_none(kwargs, "previous_interaction_id")
    assert kwargs.get("input") == (
        "Людина: Хочу продавати консалтинг.\n\n[Питання дослідження]\nЯк Mittelstand купує консалтинг?"
        "\n\n[Approved research plan]\n"
        "(1) Знайти, як Mittelstand обирає консультантів.\n(2) Знайти ціни проєктів."
        "\n\n"
        "The plan is approved. Start the research; write the report in the language named in the request."
    )


def test_start_errors_are_unavailable() -> None:
    researcher, _, _ = gemini(create_error=bad_request("belongs to a different agent"))
    with pytest.raises(ResearchUnavailable):
        researcher.start("v1_plan_A", PLAN_BODY, BRIEF, False)
    researcher, _, _ = gemini(create_error=RuntimeError("connection reset"))
    with pytest.raises(ResearchUnavailable):
        researcher.start("v1_plan_A", PLAN_BODY, BRIEF, True)


# --- state ---


def test_state_running_while_in_progress_or_queued_with_one_get_each() -> None:
    researcher, inter, clock = gemini({"r1": ["in_progress"], "r2": ["queued"]})
    assert researcher.state("r1") == Running()
    assert researcher.state("r2") == Running()
    assert inter.gets == ["r1", "r2"]
    assert clock.sleeps == []


def test_seam1_the_report_is_every_text_part_of_the_model_output_steps_in_order() -> None:
    first = "# Звіт\n\nПерша частина про Mittelstand."
    second = "\n\n### Друга частина\n\nЦіни проєктів."
    done = interaction(
        "r1",
        "completed",
        [
            user_step("ВХІД-ЛЮДИНИ"),
            thought_step(),
            out_step(first),
            image_step(),
            out_step(second, image=True),
        ],
        output_text=second,
    )
    researcher, inter, _ = gemini({"r1": [done]})
    got = researcher.state("r1")
    assert isinstance(got, Ready), got
    assert re.fullmatch(
        r"\s*" + re.escape(first.strip()) + r"\s*" + re.escape(second.strip()) + r"\s*", got.text
    ), got.text
    assert "ВХІД-ЛЮДИНИ" not in got.text
    assert inter.gets == ["r1"]


def test_state_completed_with_empty_text_is_broken_empty() -> None:
    researcher, _, _ = gemini(
        {"r1": [interaction("r1", "completed", [image_step()])], "r2": [done_with("r2", "  \n ")]}
    )
    assert researcher.state("r1") == Broken("empty")
    assert researcher.state("r2") == Broken("empty")


def test_seam10_state_every_other_status_is_broken_with_that_status() -> None:
    statuses = ("failed", "cancelled", "incomplete", "budget_exceeded", "requires_action", "something_new")
    researcher, _, _ = gemini({s: [s] for s in statuses})
    for status in statuses:
        assert researcher.state(status) == Broken(status), status


def test_seam12a_404_of_either_family_is_not_found_any_other_error_is_unavailable() -> None:
    researcher, _, _ = gemini(
        {
            "gone1": [not_found()],
            "gone2": [client_404()],
            "bad": [bad_request()],
            "reset": [RuntimeError("connection reset")],
        }
    )
    assert researcher.state("gone1") == Broken("not_found")
    assert researcher.state("gone2") == Broken("not_found")
    with pytest.raises(ResearchUnavailable):
        researcher.state("bad")
    with pytest.raises(ResearchUnavailable):
        researcher.state("reset")


A = REDIRECT + "AUZ1aaa"
B = REDIRECT + "AUZ2bbb"
C = REDIRECT + "AUZ3ccc"


def test_I6_every_redirect_link_resolve_unrolled_is_replaced_and_the_rest_of_the_text_is_unchanged() -> None:
    resolve = Resolve({A: "https://niss.gov.ua/a", B: "https://djinni.co/b", C: "https://dou.ua/c"})
    plain = "# Звіт без посилань\n\nЛише текст [cite: 1], (дужки) і [не посилання]."
    linked = (
        "Ринок [cite: 1] росте.\n\n1. [niss.gov.ua](" + A + ")\n2. [djinni.co](" + B + ")\n"
        "3. [niss.gov.ua](" + A + ") ще раз\n4. [dou.ua](" + C + ")  кінець"
    )
    expected = (
        "Ринок [cite: 1] росте.\n\n1. [niss.gov.ua](https://niss.gov.ua/a)\n2. [djinni.co](https://djinni.co/b)\n"
        "3. [niss.gov.ua](https://niss.gov.ua/a) ще раз\n4. [dou.ua](https://dou.ua/c)  кінець"
    )
    researcher, _, _ = gemini(
        {"r0": [done_with("r0", plain)], "r1": [done_with("r1", linked)]}, resolve=resolve
    )
    assert researcher.state("r0") == Ready(plain)
    assert researcher.state("r1") == Ready(expected)


def test_seam12d_parentheses_of_an_unrolled_address_are_escaped_and_collect_sees_the_source() -> None:
    from thinkhow.facilitation.deep import collect
    from thinkhow.facilitation.types import DeepReady, Source

    resolve = Resolve({A: "https://en.wikipedia.org/wiki/Mittelstand_(Germany)"})
    text = "Про Mittelstand [cite: 1].\n\n1. [wikipedia.org](" + A + ")"
    researcher, _, _ = gemini({"r1": [done_with("r1", text)]}, resolve=resolve)
    got = researcher.state("r1")
    assert got == Ready(
        "Про Mittelstand [cite: 1].\n\n1. [wikipedia.org](https://en.wikipedia.org/wiki/Mittelstand_%28Germany%29)"
    )
    researcher, _, _ = gemini({"r1": [done_with("r1", text)]}, resolve=resolve)
    collected = collect(researcher, "r1")
    assert isinstance(collected, DeepReady), collected
    assert collected.sources == (
        Source("wikipedia.org", "https://en.wikipedia.org/wiki/Mittelstand_%28Germany%29"),
    )


def test_links_are_resolved_in_parallel() -> None:
    links = [REDIRECT + f"AUZp{i}" for i in range(4)]
    resolve = Resolve({u: f"https://site{i}.example/" for i, u in enumerate(links)}, delay_s=0.3)
    text = "Звіт.\n\n" + "\n".join(f"{i}. [site{i}]({u})" for i, u in enumerate(links))
    researcher, _, _ = gemini({"r1": [done_with("r1", text)]}, resolve=resolve)
    got = researcher.state("r1")
    assert isinstance(got, Ready)
    assert sorted(resolve.calls) == sorted(links)
    assert resolve.most >= 2, "the links were resolved one after another"


def test_a_final_state_writes_one_deep_research_finished_line_a_running_one_none(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    logs = install_logs(monkeypatch, capsys)
    done = interaction("r1", "completed", [out_step("Звіт.")], output_text="Звіт.", agent=AGENT_MAX)
    researcher, _, _ = gemini({"r0": ["in_progress"], "r1": [done], "r2": ["budget_exceeded"]})
    researcher.state("r0")
    assert logs.events("deep_research_finished") == []
    researcher.state("r1")
    researcher.state("r2")
    lines = logs.events("deep_research_finished")
    assert len(lines) == 2, lines
    first, second = lines
    assert first["id"] == "r1" and first["agent"] == AGENT_MAX and first["status"] == "completed"
    assert second["id"] == "r2" and second["status"] == "budget_exceeded"
    for line in lines:
        assert {"usage", "created", "updated"} <= set(line), line
    assert "2129" in str(first["usage"])
    assert first["created"] == "2026-11-18T11:27:38Z" and first["updated"] == "2026-11-18T11:35:00Z"


# --- the double and the factory ---


def test_scripted_researcher_plans_from_the_first_line_starts_and_is_ready_with_one_link() -> None:
    scripted = ScriptedResearcher()
    planned = scripted.plan("Як Mittelstand купує консалтинг?\nДругий рядок брифу.", None)
    assert re.fullmatch(r"local-plan-\d+", planned.id), planned
    assert planned.text == "(1) Як Mittelstand купує консалтинг?"
    rid = scripted.start(planned.id, planned.text, "бриф", False)
    assert re.fullmatch(r"local-research-\d+", rid), rid
    state = scripted.state(rid)
    assert isinstance(state, Ready) and state.text.strip()
    assert len(LINK.findall(state.text)) == 1, state.text
    assert [c[0] for c in scripted.calls] == ["plan", "start", "state"]


def test_make_researcher_local_is_scripted_without_a_key_none_with_a_key_gemini(tmp_path: Any) -> None:
    local = load_settings(LOCAL | {"THINKHOW_LOCAL_DIR": str(tmp_path)})
    assert isinstance(make_researcher(local), ScriptedResearcher)
    assert make_researcher(load_settings(CLOUD)) is None
    keyed = load_settings(CLOUD | {"THINKHOW_GEMINI_API_KEY": "k-test-123"})
    assert keyed.gemini_api_key == "k-test-123"
    assert isinstance(make_researcher(keyed), GeminiResearcher)
