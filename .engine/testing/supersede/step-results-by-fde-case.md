# Supersede package — step-results, by fde-case (task 315)

The new sealed contract `.engine/slices/fde-case.md` adds a 26th card `cards/fde-case.yaml`, one `when_no` item in
`issue-tree.yaml` and `goal-to-plan.yaml`, one bullet in `src/thinkhow/facilitation/rules.md`, 9 cases to
`tests/fixtures/routing/cases.yaml` (128) and document turns framed by `document_turn` in `scripts/router_eval.py`.
Q7 of the new contract: every sealed test still failing because a line of this contract changes what it holds goes in one package per old slice; the content the set's and the cards' own rules demand (cases, notes file, 75 locale titles, the detector) is already written, no test relaxed.

## Tests (fail now) and the line that changes each

1. `tests/contract/learning_loop_block/test_ll_block_acceptance.py::test_AC1_after_a_full_cycle_of_learning_phases_goal_and_how_of_all_25_cards_are_the_same`
   fails: the cycle reads all cards of `cards/` (26).
   line: Goal M1: «`cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it»

Asked: the count of cards takes 26; the law «goal and how of every card are the same after the cycle» stays.
