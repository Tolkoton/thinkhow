# Supersede package — product-cards, by fde-case (task 315)

The new sealed contract `.engine/slices/fde-case.md` adds a 26th card `cards/fde-case.yaml`, one `when_no` item in
`issue-tree.yaml` and `goal-to-plan.yaml`, one bullet in `src/thinkhow/facilitation/rules.md`, 9 cases to
`tests/fixtures/routing/cases.yaml` (128) and document turns framed by `document_turn` in `scripts/router_eval.py`.
Q7 of the new contract: every sealed test still failing because a line of this contract changes what it holds goes in one package per old slice; the content the set's and the cards' own rules demand (cases, notes file, 75 locale titles, the detector) is already written, no test relaxed.

## Tests (fail now) and the line that changes each

1. `tests/contract/product_cards/test_pc_cards.py::test_cards_holds_exactly_25_files_the_18_ids_of_task_302_and_the_7_new`
   fails: `cards/` holds 26 files.
   line: Goal M1: «`cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it»
2. `tests/contract/product_cards/test_pc_cards.py::test_other_old_cards_are_byte_for_byte_the_files_of_6091f88`
   fails: fails on `issue-tree` (and `goal-to-plan`): each has one new `when_no` item.
   line: S2: «`cards/issue-tree.yaml`, `cards/goal-to-plan.yaml` — one new `when_no` item each … Nothing else in these files changes.»
3. `tests/contract/product_cards/test_pc_cards.py::test_the_router_sees_all_25_cards_seeded_from_cards_dir`
   fails: 26 cards seeded.
   line: Goal M1: «`cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it»
4. `tests/contract/product_cards/test_pc_catchup_smoke.py — the 8 failing tests (::test_smoke_routes_on_knowledge_of_25_cards_with_the_7_new, ::test_smoke_exits_0_on_an_offer_of_2_known_cards, ::test_smoke_exits_0_on_an_offer_of_3_known_cards, ::test_smoke_output_file_has_the_region_line_25_cards_the_7_new_ids_offer_and_candidates, ::test_smoke_prints_action_candidates_with_why_text_and_new_cards_line, ::test_smoke_seeds_a_temporary_local_storage_not_the_repository, ::test_smoke_writes_its_output_to_a_product_cards_router_live_file, ::test_smoke_does_not_write_an_llm_call_line_itself)`
   fails: the smoke asserts 25 cards in knowledge and its output line; `cards/` has 26.
   line: Goal M1: «`cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it»

Asked: the counts take 26; the byte pin of the old cards takes the new `issue-tree.yaml` and `goal-to-plan.yaml` (each exactly one added `when_no` item, held by fde-case's own sealed I6); the other old cards stay byte for byte.
