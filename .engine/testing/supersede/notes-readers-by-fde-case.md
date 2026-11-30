# Supersede package — notes-readers, by fde-case (task 315)

The new sealed contract `.engine/slices/fde-case.md` adds a 26th card `cards/fde-case.yaml`, one `when_no` item in
`issue-tree.yaml` and `goal-to-plan.yaml`, one bullet in `src/thinkhow/facilitation/rules.md`, 9 cases to
`tests/fixtures/routing/cases.yaml` (128) and document turns framed by `document_turn` in `scripts/router_eval.py`.
Q7 of the new contract: every sealed test still failing because a line of this contract changes what it holds goes in one package per old slice; the content the set's and the cards' own rules demand (cases, notes file, 75 locale titles, the detector) is already written, no test relaxed.

## Tests (fail now) and the line that changes each

1. `tests/contract/notes_readers/test_nr_respond.py::test_facilitator_memory_holds_its_own_note_in_the_same_form_as_before, ::test_facilitator_memory_without_own_notes_is_empty_as_before`
   fails: the golden facilitator instruction holds the old `rules.md` (diff: the new bullet «Виводь сам те, що можна вивести …»).
   line: S3: «`src/thinkhow/facilitation/rules.md` — one new bullet after «Спершу своє, потім питання» with rule 2 of the Goal; the other bullets unchanged»
2. `tests/contract/notes_readers/test_nr_catchup_smoke.py::test_smoke_builds_the_router_instruction_on_the_25_real_cards_and_two_notes_and_exits_0, ::test_smoke_builds_the_facilitator_instruction_of_five_whys_and_of_pre_mortem, ::test_smoke_writes_its_output_to_the_artifact`
   fails: `real_card_ids()` is 26 now; the smoke's router instruction is built on 26 cards.
   line: Goal M1: «`cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it»
3. `tests/contract/notes_readers/test_nr_catchup_disputed_q1_full_instructions.py::test_smoke_artifact_holds_the_router_and_both_facilitator_instructions_in_full`
   fails: the same smoke run (26 cards, the new `rules.md`).
   line: Goal M1: «`cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it»
   line: S3: «`src/thinkhow/facilitation/rules.md` — one new bullet after «Спершу своє, потім питання» with rule 2 of the Goal; the other bullets unchanged»

Asked: the card count takes 26 and the golden facilitator texts take the new `rules.md` bullet; the notes' form stays.
