# Supersede package — starting-notes, by fde-case (task 315)

The new sealed contract `.engine/slices/fde-case.md` adds a 26th card `cards/fde-case.yaml`, one `when_no` item in
`issue-tree.yaml` and `goal-to-plan.yaml`, one bullet in `src/thinkhow/facilitation/rules.md`, 9 cases to
`tests/fixtures/routing/cases.yaml` (128) and document turns framed by `document_turn` in `scripts/router_eval.py`.
Q7 of the new contract: every sealed test still failing because a line of this contract changes what it holds goes in one package per old slice; the content the set's and the cards' own rules demand (cases, notes file, 75 locale titles, the detector) is already written, no test relaxed.

## Tests (fail now) and the line that changes each

1. `tests/contract/starting_notes/test_sn_repo_notes.py::test_every_card_has_a_notes_file_with_exactly_its_router_and_facilitator_note`
   fails: `assert 26 == 25` — `notes/fde-case.yaml` exists with one router and one facilitator note, only the count moved.
   line: Goal M1: «`cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it»
2. `tests/contract/starting_notes/test_sn_router_eval.py::test_router_eval_with_notes_routes_on_the_seeded_cards_plus_the_notes, ::test_router_eval_without_notes_routes_on_the_seeded_cards_alone`
   fails: `assert 26 == 25` — seeded cards.
   line: Goal M1: «`cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it»

Asked: the counts take 26; every card still has exactly its two notes.
