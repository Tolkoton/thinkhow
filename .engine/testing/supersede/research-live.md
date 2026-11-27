# Supersede package: research-live by deep-research-agent

tests/contract/research_in_conversation_block/test_ric_block.py and test_ric_disputed_q1_deep_question.py fail
at collection: they import `DeepPlan` and the research-deep helpers (rdp_fakes: `card_answer`, `consent_raw`,
`with_deep_question`, the deep cycle's model double), and their deep entry runs «yes → the report with sources».

New contract lines: «`DeepPlan`, `DeepReport` прибрано.»; «`deep_agreed(pending, ctx, researcher)` →
`researcher.start(…)` → `ReplyDelta(started)`, `DeepStarted(…)`»; «`deliver_research(...)` … `DeepReady` →
репліка `model` з номером `last_no()+1` … запис у `research.json` (… `depth="deep"`, `queries=[]`, `sources`,
`suggestions_html=None`, `question`, `report=text`)».
Why: the block's connection «a deep question → the proposal → yes → the deep report in research.json» still
exists but goes through the agent and `deliver_research` now; the quick search part of the block is not changed.
`deep_question` only under the router (Q1 of research-live) still holds. tests/contract/research_live/*
(helpers, invariants) are not affected as far as the builder sees.

Note after the research-deep supersession (2026-11-27): rdp_fakes.py was rewritten by that tester.
tests/contract/research_in_conversation_block/ric_fakes.py imports from it names that no longer exist:
`plan_raw`, `report_raw`, `QUERIES_ABC`, `REPORT` (now another text), `LINE_ABC`, `PROPOSAL_ABC`, `FACT_1`,
`FACT_2`, `deep_llm(plans=…, reports=…)`. The new helpers there: `deep_llm`, `full_deep` (with the «Вступ»
answer), `intro_raw`, `pending()`, `AgentDouble` / `agent()`; or use tests/contract/deep_research_agent/dra_fakes.py.
