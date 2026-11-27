# Supersede package: research-deep by deep-research-agent

All six sealed files of research-deep fail at collection now: they import `run_deep`, `DeepDone`, `DeepPlan`,
`DeepReport`, `PendingDeep(questions=…)`, or `deep.RULES["План"|"Пошук"|"Звіт"]`, which the new contract removes.

- tests/contract/research_deep/test_rdp_deep.py, test_rdp_invariants.py, test_rdp_respond.py,
  test_rdp_workspace.py, test_rdp_llm.py, test_rdp_route.py and the helper rdp_fakes.py.
  New contract lines: «`run_deep`, `_search_all`, `_search_one`, `_findings`, `_united_*`, `_suggestions`,
  `_fact_items`, `DeepDone` прибрано; правила `deep.md` «План», «Пошук», «Звіт» замінені одним «Вступ»; «Згода»
  без змін.» and «`DeepPlan`, `DeepReport` прибрано.» and (types) «`PendingDeep`: `question`, `intro`, `plan: str`,
  `plan_id: str`, `deepest: bool = False` …, `started: str` … Поле `questions` прибрано.»
  Why: the deep cycle these tests hold (2–4 searches → report → facts as map items) is gone; the report now comes
  from the agent through `deliver_research`.
- What may still hold and is for you to judge (test_right or rewrite): the router's `deep_question` field and its
  blank → None (test_rdp_route.py); `with_deep` placing the proposal after the card's answer with a separator
  (test_rdp_respond.py); research.json keeping earlier entries (I5 of research-deep, now I5 of the new contract);
  `Llm.search_text` (test_rdp_llm.py) — the new contract keeps it: «`Llm.search_text` і його двійники в тестах —
  лишаються (Deferred: простота)».
- Unsealed builder tests of this slice (tests/research_deep/test_rd_gaps.py) the builder already rewrote: two
  kept on the new API, the third (queries of two searches) removed with the cycle.
- Note: rdp_fakes.py is also imported by tests/contract/research_in_conversation_block/ (sealed by research-live;
  its own package comes after this one) and was by tests/research_deep/test_rd_gaps.py (no longer). If you delete
  or rewrite rdp_fakes, say so in your answer so the research-live package can follow.
