# Supersede package — voice-reply-language, by fde-case (task 315)

The new sealed contract `.engine/slices/fde-case.md` adds a 26th card `cards/fde-case.yaml`, one `when_no` item in
`issue-tree.yaml` and `goal-to-plan.yaml`, one bullet in `src/thinkhow/facilitation/rules.md`, 9 cases to
`tests/fixtures/routing/cases.yaml` (128) and document turns framed by `document_turn` in `scripts/router_eval.py`.
Q7 of the new contract: every sealed test still failing because a line of this contract changes what it holds goes in one package per old slice; the content the set's and the cards' own rules demand (cases, notes file, 75 locale titles, the detector) is already written, no test relaxed.

## Tests (fail now) and the line that changes each

1. `tests/contract/voice_reply_language/test_vrl_respond.py — the 6 failing tests (::test_rules_md_verbatim_first_with_and_without_language, ::test_respond_sends_the_context_language_in_the_section, ::test_respond_without_context_language_sends_the_no_language_rule, ::test_system_instruction_puts_the_language_section_between_rules_and_card, ::test_system_instruction_without_language_argument_carries_the_no_language_rule, ::test_update_retry_sends_the_same_instruction_with_the_language)`
   fails: «the instruction does not start with rules.md, then «# Мова відповіді»» — `vrl_fakes.RULES` is the old `rules.md` copied.
   line: S3: «`src/thinkhow/facilitation/rules.md` — one new bullet after «Спершу своє, потім питання» with rule 2 of the Goal; the other bullets unchanged»
2. `tests/contract/voice_reply_language/test_vrl_disputed_q1_rule_text_exact.py::test_q1_system_instruction_section_is_exactly_rules_head_rule_newline`
   fails: the same copy of `rules.md`.
   line: S3: «`src/thinkhow/facilitation/rules.md` — one new bullet after «Спершу своє, потім питання» with rule 2 of the Goal; the other bullets unchanged»

Asked: the copied `rules.md` takes the new bullet; the language section's place and text stay.
