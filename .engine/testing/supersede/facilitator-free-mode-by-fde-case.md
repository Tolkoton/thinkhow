# Supersede package — facilitator-free-mode, by fde-case (task 315)

The new sealed contract `.engine/slices/fde-case.md` adds a 26th card `cards/fde-case.yaml`, one `when_no` item in
`issue-tree.yaml` and `goal-to-plan.yaml`, one bullet in `src/thinkhow/facilitation/rules.md`, 9 cases to
`tests/fixtures/routing/cases.yaml` (128) and document turns framed by `document_turn` in `scripts/router_eval.py`.
Q7 of the new contract: every sealed test still failing because a line of this contract changes what it holds goes in one package per old slice; the content the set's and the cards' own rules demand (cases, notes file, 75 locale titles, the detector) is already written, no test relaxed.

## Tests (fail now) and the line that changes each

1. `tests/contract/facilitator_free_mode/test_ffm_invariants.py::test_I3_system_instruction_starts_with_the_new_rules_verbatim`
   fails: the verbatim `rules.md` the test copies lacks the new bullet after «Спершу своє, потім питання».
   line: S3: «`src/thinkhow/facilitation/rules.md` — one new bullet after «Спершу своє, потім питання» with rule 2 of the Goal; the other bullets unchanged»

Asked: the verbatim copy of `rules.md` takes the new bullet; the law «the instruction starts with the rules verbatim» stays.
