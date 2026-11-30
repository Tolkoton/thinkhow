# Supersede package — cards-library, by fde-case (task 315)

The new sealed contract `.engine/slices/fde-case.md` adds a 26th card `cards/fde-case.yaml`, one `when_no` item in
`issue-tree.yaml` and `goal-to-plan.yaml`, one bullet in `src/thinkhow/facilitation/rules.md`, 9 cases to
`tests/fixtures/routing/cases.yaml` (128) and document turns framed by `document_turn` in `scripts/router_eval.py`.
Q7 of the new contract: every sealed test still failing because a line of this contract changes what it holds goes in one package per old slice; the content the set's and the cards' own rules demand (cases, notes file, 75 locale titles, the detector) is already written, no test relaxed.

## Tests (fail now) and the line that changes each

1. `tests/contract/cards_library/test_cl_content.py::test_seam5_cards_holds_exactly_the_18_ids_of_the_goal`
   fails: the id list of `cards/` now has `fde-case` (26 files).
   line: Goal M1: «`cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it»
2. `tests/contract/cards_library/test_cl_job.py::test_goal2_revision_1_with_pre_mortem_becomes_revision_2_with_18_cards_and_the_same_pre_mortem_file`
   fails: the revision published from `cards/` lists 26 ids, `fde-case` among them.
   line: Goal M1: «`cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it»
3. `tests/contract/cards_library/test_cl_catchup_smoke.py::test_smoke_runs_from_the_repository_root_and_exits_0, ::test_smoke_leaves_the_repository_cards_and_knowledge_untouched, ::test_smoke_gives_the_job_its_own_temporary_folder_not_an_inherited_local_dir`
   fails: the smoke counts the cards the Job publishes from `cards/` (now 26).
   line: Goal M1: «`cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it»
4. `tests/contract/cards_library/test_cl_catchup_disputed_q1_smoke_checks.py::test_q1_smoke_fails_when_the_job_publishes_17_or_19_cards_instead_of_18`
   fails: the count the smoke checks against `cards/` moved.
   line: Goal M1: «`cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it»
5. `tests/contract/cards_library/test_cl_catchup_disputed_q2_smoke_output.py::test_q2_smoke_output_shows_cards_published_with_rev_2_then_rev_null`
   fails: the smoke's published count moved with `cards/`.
   line: Goal M1: «`cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it»

Asked: the counts and id lists of the repository's `cards/` take 26 files with `fde-case`; what the Job does with them stays as sealed.
