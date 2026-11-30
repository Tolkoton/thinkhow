# Supersede package — spoken-replies, by fde-case (task 315)

The new sealed contract `.engine/slices/fde-case.md` adds a 26th card `cards/fde-case.yaml`, one `when_no` item in
`issue-tree.yaml` and `goal-to-plan.yaml`, one bullet in `src/thinkhow/facilitation/rules.md`, 9 cases to
`tests/fixtures/routing/cases.yaml` (128) and document turns framed by `document_turn` in `scripts/router_eval.py`.
Q7 of the new contract: every sealed test still failing because a line of this contract changes what it holds goes in one package per old slice; the content the set's and the cards' own rules demand (cases, notes file, 75 locale titles, the detector) is already written, no test relaxed.

## Tests (fail now) and the line that changes each

1. `tests/contract/spoken_replies/test_sr_instructions.py::test_system_instruction_spoken_puts_section_after_language_rule, ::test_lead_passes_ctx_spoken`
   fails: the oracle strings hold the old `rules.md`.
   line: S3: «`src/thinkhow/facilitation/rules.md` — one new bullet after «Спершу своє, потім питання» with rule 2 of the Goal; the other bullets unchanged»
2. `tests/contract/spoken_replies/test_sr_invariants.py::test_I1_without_the_flag_each_instruction_is_byte_equal_to_before`
   fails: byte equality with the same oracle.
   line: S3: «`src/thinkhow/facilitation/rules.md` — one new bullet after «Спершу своє, потім питання» with rule 2 of the Goal; the other bullets unchanged»

Asked: the oracle literals take the new `rules.md` bullet; the laws about «# Людина слухає» stay.
