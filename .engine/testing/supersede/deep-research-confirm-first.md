# Supersede package: deep-research-confirm-first by deep-research-agent

All six sealed files fail at collection (they import `DeepPlan`, `PendingDeep(questions=…)`, `run_deep`, the
«План» rule, or call `propose`/`deep_agreed`/`deep_changed` with the old signatures).

- tests/contract/deep_confirm/test_dc_deep.py, test_dc_invariants.py, test_dc_prompts.py, test_dc_types.py,
  test_dc_workspace.py, test_dc_disputed_q1_quick_entry.py and dc_fakes.py.
  New contract lines: «`propose(question, ctx, llm, researcher, rev, first, changed=False, previous: PendingDeep |
  None = None) -> PendingDeep` — Flow: паралельно … виклик «Вступ» … і план агента»; «`proposal_text(pending) =
  intro + "\n\n" + question + "\n" + plan`.»; «`deep_agreed(pending, ctx, researcher)` → `researcher.start(…)` →
  `ReplyDelta(started)`, `DeepStarted(id, pending.question, pending.deepest)`, `FacilitatorUpdate(…)`»;
  «`PendingDeep`: … Поле `questions` прибрано.»
  Why: consent still works as before (yes / change / no / other; «Згода» без змін; `_answered` only on the turn
  right after the proposal), but what «yes» does changed: the agent starts in Google and the answer is the
  `started` line, not a report; the plan is the agent's text, not 2–4 sub-questions.
- Likely test_right (for you to judge): the consent classification and its rule «Згода»; deep_pending.json is
  written after the answer that shows the proposal and deleted after any other answer; the proposal is honoured
  only on the turn `waiting.turn + 1` (a step question in between drops it, S6); «no» sets `deep_off`; the quick
  entry Q1 if it is about research.json of the quick answer.
