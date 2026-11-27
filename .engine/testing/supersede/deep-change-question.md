# Supersede package: deep-change-question by deep-research-agent

All four sealed files fail at collection (they import `DeepPlan`/`CHANGE_LINE` semantics with `questions`, call
`propose(question, ctx, llm, rev, first, changed)` with the old signature, or `PendingDeep(questions=…)`).

- tests/contract/deep_change_question/test_dcq_deep.py, test_dcq_invariants.py, test_dcq_schema_prompt.py,
  test_dcq_workspace.py.
  New contract lines: «`deep_changed(pending, ctx, llm, researcher, rev)` → нова пропозиція (`propose(...,
  changed=True, previous=pending)`).»; «Питання: на правці — `clean_question(intro.question) or question`, інакше
  `question`.»; «на правці — `researcher.plan(ctx.text, previous.plan_id)`»; «`DeepIntro(_Frozen)` … `question:
  str | None = None`».
  Why: the rewritten question now comes from our «Вступ» call (`DeepIntro.question`), not from `DeepPlan`; the new
  plan is the agent's refinement of the shown one (previous_interaction_id), not new sub-questions. What the old
  slice held — the question shown after a change is rewritten with the change, a blank one falls back to the
  old question — still holds in the new form (the new contract's I4 and its propose-on-change test cover it).
