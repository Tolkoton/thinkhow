# Supersede package — router-eval, by fde-case (task 315)

The new sealed contract `.engine/slices/fde-case.md` adds a 26th card `cards/fde-case.yaml`, one `when_no` item in
`issue-tree.yaml` and `goal-to-plan.yaml`, one bullet in `src/thinkhow/facilitation/rules.md`, 9 cases to
`tests/fixtures/routing/cases.yaml` (128) and document turns framed by `document_turn` in `scripts/router_eval.py`.
Q7 of the new contract: every sealed test still failing because a line of this contract changes what it holds goes in one package per old slice; the content the set's and the cards' own rules demand (cases, notes file, 75 locale titles, the detector) is already written, no test relaxed.

## Tests (fail now) and the line that changes each

1. `tests/contract/thinking_models_router_block/test_tmr_block.py::test_s2_to_s3_route_on_every_situation_of_the_set_gives_the_outcome_with_candidates_0_first`
   fails: 128 situations; its fake router is keyed by `case["text"]`, while `fde-3`'s own turn reaches the router framed by `document_turn`.
   line: S5: «The set: 128 cases; the 119 old cases unchanged (I1).»
   line: S6: «a turn … whose `text` is `📎 <name>` may carry `document: <path …>`: the context of the situation gives the model that turn as `thinkhow.facilitation.types.document_turn(<name>, <the file's UTF-8 text>)`»

Asked: the fake router keys a situation by the text the router receives (`context_of(case).text`); the law «candidates[0] first on every situation» stays.
