# Supersede package — product-router-eval, by fde-case (task 315)

The new sealed contract `.engine/slices/fde-case.md` adds a 26th card `cards/fde-case.yaml`, one `when_no` item in
`issue-tree.yaml` and `goal-to-plan.yaml`, one bullet in `src/thinkhow/facilitation/rules.md`, 9 cases to
`tests/fixtures/routing/cases.yaml` (128) and document turns framed by `document_turn` in `scripts/router_eval.py`.
Q7 of the new contract: every sealed test still failing because a line of this contract changes what it holds goes in one package per old slice; the content the set's and the cards' own rules demand (cases, notes file, 75 locale titles, the detector) is already written, no test relaxed.

## Tests (fail now) and the line that changes each

1. `tests/contract/product_thinking_pack_block/test_ptp_block.py::test_ac1_job_cards_publishes_the_25_cards_over_the_18_as_a_new_revision`
   fails: `assert 26 == 25`.
   line: Goal M1: «`cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it»
2. `tests/contract/product_thinking_pack_block/test_ptp_block.py::test_ac6_job_cards_then_a_restarted_service_carries_the_25_cards_and_routes_with_the_new_revision`
   fails: 26 cards (and 19 over the 18 in the old-cards folder built from `cards/` minus the 7).
   line: Goal M1: «`cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it»
3. `tests/contract/product_thinking_pack_block/test_ptp_block.py::test_s1_to_s2_the_seven_ids_and_their_cases_stand_as_s1_left_them_and_s2_edited_only_texts`
   fails: the set's case id list has the 9 `fde-*` ids.
   line: S5: «The set: 128 cases; the 119 old cases unchanged (I1).»
4. `tests/contract/product_thinking_pack_block/test_ptp_block.py::test_s2_router_eval_outcomes_of_the_real_cases_are_what_compare_reads_case_by_case`
   fails: 128 cases; its fake router is keyed by `case["text"]`, which `fde-3`'s framed document turn no longer equals.
   line: S5: «The set: 128 cases; the 119 old cases unchanged (I1).»
   line: S6: «a turn … whose `text` is `📎 <name>` may carry `document: <path …>`: the context of the situation gives the model that turn as `thinkhow.facilitation.types.document_turn(<name>, <the file's UTF-8 text>)`»
5. `tests/contract/product_thinking_pack_block/test_ptp_block.py::test_ac3_run_is_the_real_model_on_the_frozen_set_and_its_compare_md_is_compare_against_the_base`
   fails: the frozen set grew to 128 cases.
   line: S5: «The set: 128 cases; the 119 old cases unchanged (I1).»

Asked: the counts take 26 cards / 128 cases; the fake router keys a document case by the text the model receives (`router_eval.context_of(case).text`), as S6 frames it.
