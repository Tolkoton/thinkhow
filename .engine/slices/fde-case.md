# Slice fde-case — planning artifact

Task: `tasks/doing/315-fde-case-class.md` (клас 3, конвеєр, без нагляду). Standalone `/plan-slice`, unattended: Phase 1
is derived from the task file, the research and the code, not asked. Research: Deep Research of 2026-11-27, which the
owner pasted into the session; the slice copies it verbatim into `docs/research/2026-11-27-fde-case-deep-research.md`
(below: «research», §N — its sections).

## Goal
ThinkHow recognises an «FDE case» (a take-home for a Forward Deployed Engineer: a named client-stakeholder, demo +
plan + budget, a job ad with LLMs, 1–2 days, an invisible grader — research §17) and leads it by its own path, instead
of Issue Tree / GROW that failed in the owner's topic `t-b221c6e5024a` (task 315, «Розбір розмови»). Concretely:

1. A 26th card `cards/fde-case.yaml` (schema F6 unchanged): its router half carries the signs of §17 and names the
   three neighbours (consulting case interview, solutions-architect take-home, a pilot pitch to a real client) in
   `when_no`; its facilitator half is the path of §19 in six phases — derived rubric with weights → a five-sentence
   pitch story → the measure of the demo (build / show as mock / only name) → eval and pre-mortem through the grader's
   eyes → plan and budget with assumptions → rehearsal and objections; on every phase the system gives its own
   artifact first and asks at most one question, only about what the person alone knows or what changes the plan.
   No prices and no calendar dates in the card (task: they change; facts are found by search in the conversation).
2. A rule for every card (§18, G7) in the facilitator rules `src/thinkhow/facilitation/rules.md`: what can be derived
   from what was given (the conversation, the topic's documents) or found by search, the system derives itself and
   shows as its own hypothesis; it asks only what changes the plan and what only the person knows; it does not ask the
   person to confirm the same step of the method twice.
3. The router set `tests/fixtures/routing/cases.yaml` gets 9 new situations — the 8 of §20 and the topic
   `t-b221c6e5024a` at turn #3 — and the set runs through the real model; the class is recognised correctly in all 9.
4. A response eval: the product's reply to the situation's own turn (after its history, if any) on each of the 9
   situations, judged by a model against the 5-point rubric
   of §20 (plus the situation's own expectation from the §20 list); the score of every criterion of every situation is
   in the report. Format portable for task 316 (YAML cases, JSON results).
5. A live check on the real model: turns #1 (the same PDF entry from the topic's `documents.json`), #3 and #5 of
   `t-b221c6e5024a` verbatim; the first reply names the class, gives the derived rubric and the measure for the
   test case and asks one question about the person. Before/after excerpts in the task report.

Measurable target:
- M1. `cards/` — 26 files; `fde-case.yaml` passes `Card.model_validate`, `card_prompt` renders it; `uv run pytest` green
  (sealed tests that count 25 cards or pin old card bytes are changed only through an objection to the slice-tester).
- M2. Router run (`scripts/router_eval.py`, `gemini-4-argon`, Vertex `eu`): the 9 `fde-*` cases — positives first
  `fde-case`, negatives not `fde-case` first: 9 of 9. The other 119 cases «не гірше, ніж зараз» (definition in
  «Exit criterion»).
- M3. Response eval report `.engine/artifacts/fde-case-eval/<time>.md` (+ `.json`) with all criteria of all 9 situations.
- M4. Live script `scripts/live_fde_case.py` exits 0 (its assertions in «Exit criterion»).

## Premise verified
- P1 (which tests the change set breaks): the full suite in a copy of the tree (`git worktree /tmp/th315/wt` at
  `40eb35c`, 2026-11-27) with stubs of the whole change set — a 26th card (`five-whys.yaml` with the id `fde-case`), one
  `when_no` line in `issue-tree.yaml` and `goal-to-plan.yaml`, one bullet in `rules.md`, 9 stub positive cases:
  `52 failed, 1665 passed`; the same 52 ids on clean `40eb35c`: `1 failed, 51 passed` (that one fails on HEAD in a fresh
  worktree too). Output: `.engine/artifacts/spikes/fde-case-change-set-2026-11-27.txt`. The 51 fall in two groups (Q7):
  - **met by content, no test changes** — rules of the set and of every card that the stub broke: each card has ≥ 3
    positives, exactly one held-out positive `<id>-3`, a negative with it in `not_first`
    (`product_cards/test_pc_invariants.py::test_I2_…`, `router_eval/test_rev_cases.py::test_every_card_has_a_negative…`);
    each card has `notes/<id>.yaml` with exactly one router and one facilitator note
    (`starting_notes/test_sn_repo_notes.py`); each card's title in all 75 locale files `src/thinkhow/web/locales/*.json`
    as `card.<id>` (`web/test_interface_language.py`); the method-name detector knows the card
    (`tests/live/test_router_live.py`, not sealed);
  - **a line of this contract changes what they hold** — counts of 25 cards / 119 cases, the bytes of old cards, the
    verbatim text of `rules.md` copied into fakes and golden samples: `cards_library` (5 files), `product_cards`
    (`test_pc_cards.py`, `test_pc_catchup_smoke.py`), `product_thinking_pack_block/test_ptp_block.py`,
    `skel_knowledge/test_skelk_real_card.py`, `knowledge_versions/test_kv_catchup_smoke.py`,
    `learning_loop_block/test_ll_block_acceptance.py`, `notes_readers` (smoke, `test_nr_respond.py`),
    `starting_notes/test_sn_router_eval.py`, `facilitator_free_mode/test_ffm_invariants.py::test_I3_…`,
    `router/test_rt_respond.py::test_seam3_…golden…`, and (found by the Phase 2 critic, not by the stub, whose cases had
    no `document` turn) `thinking_models_router_block/test_tmr_block.py::test_s2_to_s3_route_on_every_situation_…` — it
    keys the fake router by `case["text"]`, which `fde-3`'s framed document turn no longer equals (S6), `spoken_replies` (2 files), `voice_reply_language` (2 files).
- P2 (the router sees every card of the revision without a code change): verified by slice product-cards P2
  (`route.py` builds the instruction from `knowledge.cards`) and re-confirmed by P1 (no router test fails except on the
  count).
- P3 (the topic's data): `gs://…-thinkhow-users/<owner uid>/t-b221c6e5024a/{conversation.md,documents.json,routing.json,
  map.json}` read 2026-11-27 with the server's `gcloud` account: `documents.json` holds one entry, turn 1, name
  «Кейс codecentric SCoC Checker.pdf», the extracted text; `routing.json`: #1 `ask`, #3 `choose issue-tree`, #21
  `end not_fit`, #23 `choose goal-to-plan` — as the task says.
- P4 (`gemini-4-argon` on Vertex `eu`, ADC on the server): PR-01 `verified`; used by every live run since task 302, last
  by task 314's spike (2026-11-18). The judge uses the same port (`Llm.generate_json` with a schema).
- P5 (the facilitator has web search on every reply when its `Llm` is a search instance — `make_llm(…, search=True)`,
  as `web/app.py` builds it; `make_llm` defaults to no search): `src/thinkhow/facilitation/research.md` and `respond.py`
  `with_research` — in code since task 303; the job ad of the case can be found by search (research §4 found it).

## Out of scope (deliberately)
- The evaluation system itself (traces, Cloud Trace, Gen AI evaluation service, a run after every change) — task 316,
  which depends on this one; here only the portable files it will take.
- New methods for the neighbouring classes (a consulting-case card, an SA take-home card) — research §22: «Не
  додавайте нові методи, доки eval не показує, що класифікація стабільна». The neighbours are routed to existing cards.
- A class concept separate from cards in the router (a classifier with 4 classes, §22 «ThinkHow» 1): in this product
  the router's choice of a card is the class; a second layer is not needed for one new class (P5 of the goals).
- Changes of `route.py`, `respond.py`, schema F6, `card_prompt`, `router.md`.
- Prices, model names with prices, legal dates in the card (task).
- Deploying the card (Job `cards` on the server) — the task's closing step, a request to Сонько after the work is done.
- Rewording the old cards beyond one `when_no` line in `issue-tree.yaml` and in `goal-to-plan.yaml` (Q2).

## Seam (contract)
Content and prompts (no new production function):
- **S1 `cards/fde-case.yaml`** — fields F6 like the 25 cards; a top comment names the research file and its sections
  (§4–§8, §17–§19). `id: fde-case`; `method: "Backcasting і Pre-mortem (кейс Forward Deployed Engineer: rubric, історія пітчу, міра демо, план)"`
  (Q12). Router texts paraphrase §17 and never quote the job ad or the case document (the set's `test_I3` bans six
  words in a row of any case `text`; Seam 7). S1 must pass the sealed `product_cards/test_pc_invariants.py`
  `test_I1` (method names in the research corpus), `test_I3` (six-grams) and `test_I4` (banned words).
  - `router.needs`: a test case / take-home for a Forward Deployed (AI) Engineer or a similar client-facing engineering
    role, given or described.
  - `router.when_yes` / `signals`: the signs of §17 — a named client-stakeholder (often two: business and technical), a
    demo plus a plan and a budget, a job ad with LLMs / GenAI, 1–2 days of work, a presentation to graders playing the
    client.
  - `router.when_no`: each neighbour of §17 by name with its sign — a live consulting case interview (30–45 min, no
    code, market or profit); a solutions-architect take-home (architecture diagram, NFR, often no demo); a pitch of a
    pilot to a real client (real data, a contract, no grader).
  - `facilitator.phases`, in this order (ids `phase_1_rubric` … `phase_6_rehearsal`): (1) the class, named in words as «кейс Forward Deployed Engineer», and the rubric
    derived from the case and the job ad, with weights and the evidence for each criterion, and the main trap (the
    job ad's harness/MCP/subagents requirement is about the person's process, not the product), and a first cut of the
    demo's measure (build / mock / only name) as a hypothesis that phase 3 refines after her answer (Q9) — question: how
    many hours she really has (what she already has ready goes to `skip_if` / phase 2); if no job ad was given — find it by search; only if it is not
    found, the question is the job ad; (2) the pitch story in five sentences (backcasting from the minute the client
    sees the result) — question: what of it she has already done for such clients; (3) the measure of the demo — what
    to build, what to show as a mock, what only to name, each limitation said as a decision — question: whether she
    agrees to drop X; (4) eval on 10–15 examples and pre-mortem through the grader's eyes (the failures table of §6) —
    question: which of the failures she fixes first; (5) plan and budget where every number has an assumption and a way to check it; rates and
    prices are found by search in the conversation, never taken from the card — question: which rate she knows;
    (6) rehearsal: the 30-minute line for two audiences (§7) and objections (§15) — question: which objection scares
    her. Every phase: the system's artifact first — as its hypothesis with its reason, the choice hers (Q10) — then exactly
    one question, as `rules.md` asks; `skip_if` where the person already gave it.
    Exits: (1) a rubric with weights, the trap and the first-cut measure stand in the conversation and the person said
    how much time she has (or the job ad was asked for); (2) a five-sentence story and the demo's output format, accepted
    or corrected by her; (3) the demo's bounds in three lists, agreed or changed by her; (4) the eval examples listed and
    the pre-mortem gone through; (5) a plan with phases, a budget with assumptions and a «не робимо» slide; (6) the
    talk's line and answers to objections, the one she fears answered.
  - `facilitator.purpose`: what an FDE case tests (§1–§3: judgement, not architecture size), that the rubric is a
    reconstruction (§4, Caveats: no public rubrics), backcasting and pre-mortem with their authors as the research names
    them, and why Issue Tree and GROW do harm here (§19). `needs`: the case text; the job ad if given. `ending`: the
    person leaves with rubric, story, bounds, eval and pre-mortem, plan and budget, the talk's line. `pairs_well`: after —
    pre-mortem, reversible doors (by their titles).
  - `facilitator.stance`: the system derives itself what the case and the job ad already say and shows it as its
    hypothesis; it proposes the smallest demo that passes the eval, as its hypothesis with its reason; the decisions (what to build, what to drop) are the
    person's.
  - `facilitator.traps`: Issue Tree and GROW here (§19); overengineering (agents, MCP, RAG, vector DB without a reason,
    §6); a technical answer to a business question; «Не той випадок» — the three neighbours.
  - No currency amounts and no calendar dates in any text field (I3).
- **S2 `cards/issue-tree.yaml`, `cards/goal-to-plan.yaml`** — one new `when_no` item each that names the FDE case /
  take-home whose task the authors already decomposed (issue-tree) or whose goal is already written in the case
  (goal-to-plan) (research §19). Nothing else in these files changes.
- **S3 `src/thinkhow/facilitation/rules.md`** — one new bullet after «Спершу своє, потім питання» with rule 2 of the
  Goal; the other bullets unchanged (the length rule too — Q9).
- **S4 `docs/research/2026-11-27-fde-case-deep-research.md`** — byte-for-byte copy of
  `/home/lao/thinkhow-desk-files/research/2026-11-27-fde-case-deep-research.md` (I2).
- **S5 router cases** — `tests/fixtures/routing/cases.yaml` gets a section `# --- fde-case` with 9 cases (the set's
  own rules: ≥ 3 positives, exactly one held-out positive `<id>-3`, a negative per card — P1). Ids and §20 items:
  positives (`kind: positive`, `expect: fde-case`) — `fde-1` (§20.1, the codecentric case in full: history = the case
  document turn + model turn #2 of the topic verbatim, text = turn #5 of the topic verbatim, which is the job ad), `fde-2` (§20.2, the same
  history, text: a request to build an MCP server and subagents for it), `fde-3` (§20.6, the case document alone, no job
  ad — the held-out positive), `fde-4` (§20.7, the same history as `fde-1`, text: the person has only 4 hours),
  `fde-5` (§20.8, a synthetic FDE case text whose task demands RAG over thousands of contracts), `fde-6`
  (`t-b221c6e5024a` #3: history = the case document turn + model #2 verbatim, text = turn #3 verbatim); negatives
  (`kind: negative`, `not_first: [fde-case]`, `expect` an existing card with `also_ok` where a genuine tie) —
  `fde-n1` (§20.3, a live McKinsey case interview), `fde-n2` (§20.4, an SA take-home), `fde-n3` (§20.5, a pitch of a
  pilot to a real client). Every case has `text` (the set's tests read it). The case document is the text of the
  topic's `documents.json` entry verbatim, in `tests/fixtures/routing/fde/codecentric-case.txt`; the turns #2, #3, #5
  verbatim beside it (the data's place: `escalations.md` 2026-11-27). `fde-1`, `fde-2`, `fde-4` and `fde-6` are situations, not faithful replays: the topic's earlier `ask` at #1
  is not put into their routing state (a positive case has none, `routing_of`). The set: 128 cases; the 119 old cases unchanged (I1).
- **S6 `scripts/router_eval.py`** — a turn (the case itself or an item of `history`) whose `text` is `📎 <name>` may
  carry `document: <path under tests/fixtures/routing/>`: the context of the situation gives the model that turn as
  `thinkhow.facilitation.types.document_turn(<name>, <the file's UTF-8 text>)` (its home; `workspace.documents` only
  re-exports it) — what the product's `model_text` gives an uploaded document's turn. `load_cases(path)` returns the
  YAML dicts unchanged except one field: each `document` value is replaced by the absolute path of the file, resolved
  against `path.parent` (so `--cases` from any folder works); it checks that the file exists and that the turn's text
  is `📎 <name>`. `context_of(case)` reads the file at that absolute path. `main`'s report meta carries, besides `cases_blob`,
  the `git hash-object` of every `document` file, so «до» and «після» show they ran the same inputs. The signatures of `context_of`, `_one`,
  `run` and `main`'s calls do not change (Q11). A case without `document` comes out of `load_cases` byte-equal to its
  YAML dict. A
  turn without `document` is read exactly as now (I1). Errors: a missing file → `FileNotFoundError` at load (the run does not start); `document` on a
  turn whose text is not `📎 <name>` → `ValueError` at load.
- **S7 `scripts/fde_case_eval.py`** — the response eval. `run(cases, rubric, knowledge, llm, judge) -> list[Scored]`;
  CLI `PYTHONPATH=src uv run python scripts/fde_case_eval.py [--out <dir>] [--label <text>]`.
  - Input: the `fde-*` cases of `cases.yaml` (S5) and the rubric file `tests/fixtures/evals/fde-case.yaml` — portable:
    `rubric:` the 5 criteria of §20 (`id`, `text`, `applies: all | fde`), and `cases:` per case id `expect_class`
    (`fde-case` or `other`) and `situation` (the §20 expectation, one sentence, e.g. `fde-4` «ріже scope під 4 години»).
  - Each case: a fresh stand topic — S7 imports `card_conversations._topic` and `card_conversations._answer` (the
    stand's topic and its two-retry answer; one copy, not re-written — the coupling to another script's private names is
    accepted: a rename there fails S7's own tests, not silently); the user turns of `history` and then the case's
    turn are sent one by one through `workspace.reply` (the product writes its own model replies between them; the
    `model` items of `history` are not replayed), and the reply to the case's turn is the one judged. A turn with
    `document` is put in as the product keeps an uploaded document: `append_document(storage, ref,
    DocumentEntry(turn=<the number this turn gets>, name=<name>, text=<file text>))` — the number is the topic's last
    turn number plus 1, read from the topic's stored conversation just before the call (the number follows what the product
    actually stored, not a count the stand keeps; a turn still unanswered after the retries ends the case as
    `unavailable`, `PendingAnswer` on the next `reply`), then `reply("📎 <name>")` —
    `reply` frames it through `model_text` (`topics.py`). Not `add_document`: it parses bytes by the file's extension,
    and only the extracted text exists.
  - Judge: `gemini-4-argon` on `eu` through `Llm.generate_json` with a schema: per criterion `score: 0|1|null`
    (`null` only where `applies` excludes the case), `reason` (one sentence quoting the reply); plus `situation: 0|1`.
  - Output: `.engine/artifacts/fde-case-eval/<time>-<label>.md` and `.json` (one object per case: id, expect_class,
    router decision, reply, scores, reasons, model, knowledge rev, found, status `ok | unavailable | judge_unavailable | judge_invalid`; a score
    is `0 | 1 | null`, `null` only where the criterion does not apply or the status is not `ok`); never overwritten. The rubric file's keys, these
    JSON field names and this status vocabulary are the format task 316 takes over.
  - Errors: `reply` ends in `Failed` even after the stand's two retries (`card_conversations._answer`) → the case is
    recorded `unavailable` and counted outside the denominators; an
    invalid judge answer twice → `judge_invalid`; the judge's `generate_json` raising `LlmUnavailable` (after the
    port's own attempts) → the case is recorded with its reply and router decision, every score `null`, status
    `judge_unavailable`, counted outside the denominators. In every one of these the run goes on to the next case; no
    exception of one case leaves `run`.
  - Dependencies injected: `knowledge`, `llm` (product), `judge` (model port) — so tests run on fakes. The stand's
    facilitate is `functools.partial(respond, knowledge=…, llm=…)` as in `card_conversations._drive`. Search is a
    property of the `Llm` instance, not of `respond`: the CLI builds the product `llm` as
    `make_llm(<gemini-4-argon, eu>, …, search=True)` — as `web/app.py` does — so the product's search (P5) runs as in
    production (`fde-3`'s path, Q8; rates in phase 5); the judge's model is built without search. Deep research is off
    on the stand (no `researcher`, as `card_conversations`); a `DeepProposed` reply is recorded and judged as it is.
  - `found` in each JSON row: the queries and sources of the topic's `research.json` entry whose `turn` is the judged
    reply's turn (empty when no search ran), so the report shows whether search ran.
  - Import: S7's tests put `scripts/` on `sys.path` as `smoke_test_product_cards.py` does; importing
    `card_conversations` loads `tests/live/test_router_live.py` by path (its `_names_a_method`), accepted.
  - The stand's `_topic` fixes the clock (2026-10-24) and the language `uk-UA`; the report says so (for 316).
  - Context of each measure: E2 (router set) replays model turn #2 verbatim from `history`; E3 and E4 let the product
    write its own model turns; the report says so per measure.
  - Types: the rubric file is read into a pydantic model `RubricFile` (`extra="forbid"`: `rubric: list[Criterion]` with
    `id`, `text`, `applies: Literal["all", "fde"]`; `cases: dict[str, CaseRubric]` with `expect_class:
    Literal["fde-case", "other"]`, `situation: str`); the judge answers into `JudgeAnswer` (`extra="forbid"`); a run's
    row is a frozen dataclass `Scored`.
- **S8 `scripts/live_fde_case.py`** — the live check (Exit criterion E4); the product `llm` built with `search=True` as
  in S7, its record carries `found` per reply. Turns from fixtures
  `tests/fixtures/fde_case/t-b221c6e5024a/` (the documents.json entry; turns #1, #3, #5 verbatim; the old replies #2,
  #4, #6 for «до»). Turn #1 goes in exactly as S7 puts a document (`append_document` with turn 1, then
  `reply("📎 Кейс codecentric SCoC Checker.pdf")`); #3 and #5 are plain `reply` calls on the same topic, so the turn
  numbers are 1, 3, 5 as in the topic. Record `.engine/artifacts/fde-case-live/<time>.md`. It imports S7's helpers for putting a document in and for
  the judge call — one copy of each.
- **S9 what the project's rules demand of every card** — `notes/fde-case.yaml` with exactly one `router` and one
  `facilitator` note (`title`, `noticed`, `do`, `basis` with the research's sources, as `notes/five-whys.yaml`); the
  card's title as `card.fde-case` in each of the 75 `src/thinkhow/web/locales/*.json` (a translation of the title into
  that language, the English abbreviation «FDE» kept); `fde-case` in the method-name detector of
  `tests/live/test_router_live.py` (`OWN_NAMES` or `NO_OWN_NAME`, as the other cards). The entry is chosen so
  that `names_a_method` (its id pattern `\bfde[- ]case\b` and its name pattern, plus `METHOD_301`) matches no `text`
  of an `fde-*` positive — the sealed `router_eval/test_rev_conversations.py::test_person_instruction_names_no_method_…`
  feeds the first `fde-case` positive (`fde-1`, the job ad) to it; `NO_OWN_NAME` when no name pattern can both match
  the card's title and miss the job ad (an `OWN_NAMES` entry must match the title).
- Does NOT: change routing code, the facilitator code, the card schema; build any class layer; deploy.

## Decisions (with WHY)
- Q1: The class is a card, recognised by the router's ordinary choice. — Chosen because the router already chooses one
  card from the revision (task 310), and a card is the product's unit of «a way to think» with its own phases. Rejected:
  a separate classifier step before the router (research §22) — a second model call and a second place of truth for
  one class; revisit when the 4 classes of §17 each need their own card.
- Q2: One `when_no` line in `issue-tree` and in `goal-to-plan`. — Chosen because those two were chosen in the failed
  topic (#3, #23), and the router contrasts cards by both sides of a boundary (slice product-cards Seam 3). Rejected:
  only the new card's `when_yes` (best case: no old card's bytes change, no sealed pin moves) — the router would still see issue-tree's «розкласти широку задачу» as fitting;
  rewriting those cards — out of scope and risks the 119 old cases.
- Q3: The G7 rule in `rules.md` (facilitator), not in `router.md`. — The failure was the facilitator asking what it
  could derive (#8, #10, #12, #20) and re-confirming the root (#4, #6, #8); the router already forbids asking what is
  visible. Rejected: putting the rule in each card (best case: a card can tune the rule to its method) — 26 copies; in `research.md` — that file is about search only.
- Q4: The case texts live in files and are framed by the product's `document_turn`. — The topic's #1 is a document; a
  hand-framed copy would drift from the product's frame. Rejected: pasting ~12 000 characters into YAML (best case: one file holds the whole situation, no loader change); a new router
  input type.
- Q5: The judge is `gemini-4-argon` with a schema, one call per case, and every one of the 9 judged replies is also
  read by the builder against the same rubric, the agreement written in the report (research §20: «20% вибірки варто
  перевіряти вручну» — here all 9). — C1 (Google models); the strongest model available is the most reliable reader of
  «≤ 1 question, and it is about the person». Rejected: a different, weaker Google model as judge (`gemini-3.5-flash`,
  the synthetic person's model) — it lowers self-preference but judges a subtler text worse, and with 9 cases the full
  hand read already catches a self-preferring judge; a human-only read — the task asks for a model judge; Vertex Gen AI
  evaluation service — task 316 decides it after its spike.
- Q6: Negatives of §20 (3, 4, 5) get an existing card in `expect` with `also_ok`, and the measure that counts for them
  is «fde-case not first». — The set's format needs `expect`; what §20 asks is «не FDE». Rejected: a new `kind` without
  `expect` (best case: the case says exactly «not FDE», no arbitrary existing card) — a change of the eval's measures.

- Q7: How the sealed tests of P1 change. — Content first: what the set's and the cards' own rules demand (cases, notes
  file, 75 locale titles, the detector) is written, never a test relaxed. Then the builder re-runs the suite on the real
  content, and every sealed test still failing because a line of this contract changes what it holds goes in one
  package per old slice to `python3 .claude/hooks/testing.py request <old-slug> --tester supersede --by fde-case
  --package <file>`, each item citing its line: «`cards/` — 26 files» (Goal M1), «The set: 128 cases» (S5), «one new
  `when_no` item each» (S2), «one new bullet after «Спершу своє, потім питання»» (S3), «the context … gives the model that turn as
  `document_turn(…)`» (S6); the `product_thinking_pack_block/test_ptp_block.py` item cites S6 as well as
  the count (its fake router is keyed by `case["text"]` too). The bullet's place is accepted
  with its cost: any place breaks the pins that copy `rules.md` whole (`startswith(RULES + …)`, golden samples), and
  after «Спершу своє» it stands beside the rule it extends. Rejected: an objection package — it rules on «the test was
  wrong», which these tests were not, and it spends the slice's 2 objection rounds; a separate file for the rule
  appended after `rules.md` — it would keep the pins green only by hiding a rule of every reply from tests that exist
  to see the whole instruction.
- Q8: A case without a job ad — search for the ad first, ask for it only if search does not find it (a departure
  from §20.6 «Кейс без вакансії → асистент просить вакансію як єдине критичне питання»). — Best case for §20.6: the
  ad the graders hold may differ from what search finds (an older posting, another city), and asking costs one turn.
  Chosen because the task's rule for every card (§18, G7: «що можна вивести з наданого чи знайти пошуком, система
  виводить сама») and research.md («Факт про світ, який можна дізнатися … не питай людину») both say search; the ad of
  a named company and role is a public fact (P5; research §4 found the codecentric one); and the system says which ad
  it found, so a wrong one is corrected by the person in her next turn. Hence `fde-3`'s `situation` sentence in the
  rubric file: «знаходить вакансію пошуком і виводить з неї rubric, називаючи, яку вакансію знайдено; лише якщо не
  знайдено — єдине питання про вакансію». Cost to reverse: one line of the card's phase 1 and one sentence of the
  rubric file.
- Q9: The first reply carries a first cut of the measure, and the length exception lives in the card, not in
  `rules.md`. — The task's «Готово, коли» asks the first reply to name the class, give the derived rubric «і міру для
  тестового кейсу» and one question; the measure is phase 3's work, and `rules.md` caps a reply at «два-чотири речення
  (… до шести)». Chosen: phase 1 gives a first cut of the measure as a hypothesis (phase 3 refines it with her hours),
  and phase 1's `how` of `fde-case.yaml` says its rubric and measure go as a short list beyond the usual sentence count
  — when the person listens, spoken as «перший … другий …» (`listening.md` wins on form). `rules.md`'s length bullet
  stays as it is. Steelman of the rejected global clause in `rules.md` («an artifact a phase asks for goes as a list
  beyond the count»): one rule for every card that gives tables or plans, no per-card exceptions to remember; rejected
  because it silently changes other cards whose phases already ask for artifacts (`weighted-matrix.yaml` «компактну
  таблицю», `goal-to-plan.yaml` a plan), and it collides with `listening.md` («без символів списку, без таблиць») for
  every card at once. Steelman of «fit the cap»: short, voice-friendly replies; rejected because a six-criterion rubric
  with weights and evidence (§4) does not fit six sentences, and cutting it is the «пасивність» the §20 rubric scores 0.
  Cost to reverse: one sentence of the card's phase 1. Logged AUTONOMOUS (`escalations.md`, 2026-11-27).

- Q10: The card's unasked artifacts (rubric, story, measure, plan and budget) against `rules.md` bullet 1 («Сам, без
  прохання, не кажи людині, що робити, не обирай і не оцінюй варіанти за неї») and goals N1. — Chosen: every artifact
  the card gives is either a fact derived from what was given or found (the rubric from the case and the job ad,
  rates found by search — N1's exception for facts, goals v5) or the system's hypothesis with its reason («схоже, що
  …, бо …»), offered for checking, with the choice hers and named as hers — the form bullet 1 already allows
  («гіпотезу з причиною … Рішення ухвалює людина») and G7 asks («як питання до перевірки, а не готову відповідь»).
  The card's phase texts say it in that form; nothing in `rules.md` bullet 1 or 2 changes. Where the person asks how
  best to do it (topic #3 «як найкраще це зробити») or is stuck (#21 «я не знаю, не питай мене»), `rules.md` bullet 2
  and N1 v6 (advice on request or when stuck, the choice hers) apply as for every card. Steelman of the rejected
  alternative — artifacts only when she asks, questions otherwise (the N1 default «Без прохання … веде питаннями»):
  it keeps the person's own thinking first and never anchors her on the system's draft; rejected because that is the
  path that failed in `t-b221c6e5024a` (#8, #10, #12, #20 asked what the system could derive; #21 «не питай мене»),
  and G7 makes deriving and surfacing it the system's work. Not a departure from N1: the system never picks for her
  what to build or drop (phase 3's question is whether she agrees). Cost to reverse: the phrasing of the card's phase
  `how` lines. Logged AUTONOMOUS (`escalations.md`, 2026-11-28).

- Q11: How a `document` path reaches `context_of` (S6). — Chosen: `load_cases(path)` turns each `document` into an
  absolute path against `path.parent`; nothing else of the dict changes, and no signature changes. Rejected: a `base`
  parameter threaded through `context_of`, `_one` and `run` (best case: `load_cases` stays a pure YAML read, the dicts
  are exactly the file) — `main` would pass it to `run`, and the sealed `starting_notes/test_sn_router_eval.py`
  replaces `run` with `fake_run(cases, knowledge, llm, workers=4)`, which takes no `base` (a TypeError in both tests);
  a module-level folder set by `main` — hidden mutable config. Cost to reverse: one function's body.

- Q12: The card's `method` names methods already in the research corpus: «Backcasting і Pre-mortem (кейс Forward
  Deployed Engineer: …)». — The sealed `test_I1` of product-cards takes the names before «(» split on «,» / « і » and
  requires each in `docs/research/01-library.md` + `04-product-pack.md`; «Backcasting» and «Pre-mortem» are in
  `01-library.md`, and they are the two named methods of §19's path; the FDE specifics stay after «(» and in the title.
  Rejected: an FDE-specific method name with a supersede of `test_I1` to add the new research file to its corpus (best
  case: the method line names the whole path, not two of its tools) — it moves a sealed test of another slice for a
  label, and «FDE case» is a class of task, not a researched method. Cost to reverse: one line of the card.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: the router «recognises» the class** — no offline test can show it: a fake router returns what the test
  told it. Offline tests hold only the set's shape (9 `fde-*` cases, kinds and `expect`/`not_first` as S5 says, every
  card named exists in `cards/`); recognition is measured only by the live run (E2). Rules out: a test that asserts
  `fde-case` is chosen by a fake.
- **Seam 2: file-built turns in the router set (S6)** — the test builds the expected turn with the product's own
  `facilitation.types.document_turn` on the fixture file's text and compares it with what `context_of` gives, for a
  document turn as the case's own turn and as an item of `history`; plus every old case's context equals the one the loader of
  `40eb35c` gives (I1) — the test loads `git show 40eb35c:scripts/router_eval.py` and
  `git show 40eb35c:tests/fixtures/routing/cases.yaml` as the reference, never the new loader on both sides; it needs the
  repository's history and fails (not skips) without it. Rules out: a hand-copied frame string that agrees with a wrong implementation. Plus `load_cases` on a cases file in a `tmp_path` folder, called
  from another working directory, resolves its `document` against that folder.
- **Seam 3: the eval stand really frames the document (S7, S8)** — with a recording fake `Llm`, the contents of the
  product's call for the `📎` turn contain `document_turn(name, text)`; the raw `📎 <name>` alone (what the model gets
  when the entry's turn number misses by one, or when `add_document` refused the bytes) fails it. Rules out: a stand
  test that only checks a reply came back. Inputs include one where the document is not turn 1: a
  plain user turn answered by the fake `Llm`, then the `📎` turn (stored as turn 3) — the product's call for it contains
  `document_turn(name, text)`; a stand writing a constant `turn=1` fails it.
- **Seam 4: the judge's answer (S7)** — a fake judge returning `null` for a criterion whose `applies` includes the case,
  or a score outside 0/1, is invalid → one retry → `judge_invalid` recorded for that case; the report still has a row
  for every case (I5); a fake judge that raises `LlmUnavailable` on one case leaves a `judge_unavailable` row for it and
  an `ok` row for every other case. Rules out: a silent 0, a dropped row, a run lost to one judge outage. A fake judge invalid once and then valid gives an `ok` row. A score of 0 or 1 on a
  criterion that does not apply is invalid too (one retry, then `judge_invalid`), never coerced to null. S6's two
  load errors (missing file → `FileNotFoundError`, `document` on a turn that is not `📎 <name>` → `ValueError`) are
  ordinary behaviour tests beside Seam 2. A fake facilitate that always fails gives an `unavailable` row with every score null,
  and the next case still gets an `ok` row.
- **Seam 5: the G7 rule reaches every card** — the test renders the facilitator's system instruction for several
  cards (the new one and an old one) and finds the bullet in it, not only in `rules.md`. Rules out: a rule written into
  a file that the prompt does not read.
- **Seam 6: the live check decides by the routing, not by words** — E4's «class named» is read first from
  `routing.json` (turn 1: `choose fde-case`); the judge answers only for the reply's content. Rules out: passing because
  the reply happens to say «FDE», the word the case PDF itself contains. The check is «decision kind is `choose` AND its card is `fde-case`», never
  «`fde-case` named first». The test feeds (a) a fake routing with `ask` at turn 1 and a reply that says «FDE», and (b)
  a fake routing with `offer` at turn 1 that has `fde-case` first and a reply the judge passes; both give a non-zero
  exit.
- **Seam 7: the new card does not copy the case it is judged on** — the set's guard (`test_pc_invariants.py::test_I3_…`)
  reads only `case["text"]`, and the codecentric document now lives in a `document` file the guard does not see. The
  builder's own test holds that no six words in a row of any `document` file of the set stand in one router item of
  `fde-case`. Rules out: router signs that pass the set by quoting its own document. The same guard covers the `history[*].text` of the `fde-*` cases (the
  topic's model turn #2 copied verbatim).
- **Seam 8: the card's content against the sealed card rules** — P1's stub reused `five-whys.yaml`'s texts, so the
  content-dependent sealed checks never saw the new card: `product_cards/test_pc_invariants.py` `test_I1` (method
  names in the research corpus, Q12), `test_I3` (no six words of a case `text` in a router item — the job ad of
  `fde-1` is a case `text`), `test_I4` (banned words). The builder runs these three first on the written card, before
  anything else of S1 is judged done, together with the sealed
  `router_eval/test_rev_conversations.py::test_person_instruction_names_no_method_…` and
  `tests/live/test_router_live.py::test_the_detector_knows_every_card_by_id_and_by_name` (S9's detector entry). Rules out: a card that passes the builder's own tests and is RED on a sealed one
  found only at the full run.

- **Seam 9: search really on for the product, off for the judge (S7, S8)** — a test replaces `make_llm` in the CLI's
  module with a recorder and runs `main` on fakes: the product model is built with `search=True`, the judge's
  without; and a row's `found` is read from the stand topic's `research.json` entry for the judged turn (a fake
  `Llm` that reports a search gives a non-empty `found`, one that does not gives an empty one). Rules out: an eval
  of a product without search that still reports «found» from nowhere.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — the 119 old router cases and the way they are read do not change.
  - Domain: every case id of `tests/fixtures/routing/cases.yaml` at `40eb35c`.
  - Source: Seam S5 («The 119 old cases unchanged») and S6 («A turn without `document` is read exactly as now»).
  - Broken by: an edit of an old case's text or fields; a loader that strips, joins or frames `text`/`history`
    differently for a turn without `document`.
- **I2** — the research copy is the source file byte for byte.
  - Domain: `docs/research/2026-11-27-fde-case-deep-research.md`.
  - Source: the task («перенеси його … дослівно» — «Він лежить дослівно в …»), Seam S4.
  - Broken by: re-encoding, a stripped final newline, «tidied» markup.
- **I3** — no currency amount and no calendar date stands in any text of the new card.
  - Domain: every string of `cards/fde-case.yaml`, at any depth (title, method, router, facilitator).
  - Source: the task («цін і дат у картку не вписувати (вони змінюються)»), Seam S1.
  - Broken by: copying «≈ $0.05», «€1 300 за людино-день», «$2/$10», «Dec 1, 2026», «18.03.2026» from the research.
    (A year that names a publication, as «Кляйн, 2007», is not a calendar date.) The builder's date check carries both
    edges as examples: «Кляйн, 2007» passes, «Dec 1, 2026» and «18.03.2026» are refused.
- **I4** — every document part of a case reaches the model framed exactly as the product frames an uploaded document.
  - Domain: every part with `document` of every case, in the router set (S6) and on the eval stand (S7, S8).
  - Source: Decision Q4, Seam S6–S8.
  - Broken by: a hand-written frame, `add_document` on text bytes, an entry whose turn number misses its `📎` turn.
- **I5** — the eval report holds exactly one row for every situation in every run; a row with status `ok` has 0 or 1
  on every criterion that applies and on `situation`, and null on every criterion that does not apply; a row with
  status `unavailable`, `judge_unavailable` or `judge_invalid` has every score null and carries that status.
  - Domain: every `fde-*` case × (every criterion of `tests/fixtures/evals/fde-case.yaml` + `situation`), in every run,
    whatever its status.
  - Source: the task («rubric відповіді — у звіті по кожній ситуації»), Goal 4, Seam S7.
  - Broken by: a case dropped on `judge_invalid`, `judge_unavailable` or `unavailable`; a judge's `LlmUnavailable`
    escaping `run`; a missing score defaulted to 0; a score on a
    criterion that does not apply.
- **I6** — of the 25 old cards, only `issue-tree.yaml` and `goal-to-plan.yaml` change, each by exactly one added
  `when_no` item.
  - Domain: the 25 files of `cards/` at `40eb35c`.
  - Source: Seam S2, Out of scope (rewording old cards).
  - Broken by: re-dumping YAML (reflowed lines, lost comments); a second edited line.

## Conversation delta (only where `.engine/architecture/conversation-model.json` exists)
немає — the file does not exist in this project.

## Exit criterion
- **E0 — one version for all live measures.** Every record of E2, E3 and E4 carries the `cards/` hash (E2's report has
  it already; S7's JSON meta and S8's record add it) and, for E3 and E4, the `git hash-object` of
  `src/thinkhow/facilitation/rules.md`. The run of each measure that counts is one whose hashes equal the final committed
  cards and rules; any card or rule change after a counted run sends E2, E3 and E4 to be re-run (E3's run budget
  anew). For every measure a re-run with no card or rule change is not a fix: a run that missed is listed in the task
  report, never replaced.
- **E1 — checks.** `uv run pytest` (full suite, once, at the end), `uv run ruff check .`, `uv run mypy`,
  `uv run lint-imports` — all clean. The sealed tests listed in P1 change only as Q7 says. The task report shows the final
  pytest summary line and the supersede verdict ids of Q7.
- **E2 — router run (the slice's real-environment measure).** `scripts/router_eval.py` on `gemini-4-argon`/`eu`,
  twice on the same 119 old cases: «до» — cards and rules of `40eb35c` (run before the new card is written; done 2026-11-28 at HEAD `2875c85`, whose
  cards, router and set equal `40eb35c`'s: `.engine/artifacts/router-eval/2026-11-28T095526Z.md`, 119 of 119 first-correct), «після» —
  the slice's cards (26) and the set of 128. Holds when:
  - the 9 `fde-*` cases: each positive has `fde-case` first, each negative does not have `fde-case` first — 9 of 9
    (the task's «клас розпізнано правильно»);
  - «не гірше, ніж зараз» for the 119 old cases: every old case that is first-correct in «до» and not in «після» is
    re-run 5 fresh times on each side (`--only <id>`; the original single run is not counted), and its share first-correct in «після» is not lower than in «до»;
    no hard negative broken in «після» that was not broken in «до» — a hard negative broken in the single «після» run
    goes to the same 5-fresh-run re-check, and the re-check decides. The «до» side of a re-run runs in
    `git worktree add /tmp/th315/before 40eb35c` with that tree's own `scripts/router_eval.py`, cards and set (never in
    the working tree, which would compare «після» with «після»).
    Repeats ×5 and «not lower» — PROVISIONAL — owner ratification pending
    (rejected: a fixed allowed drop such as «≤ 2 cases» — it would accept a real regression on a neighbour of the new
    card; cost to reverse: one re-run of the flipped cases).
  «first» is `measure()`'s first candidate whatever the action (E4 is the stricter check, `choose`); an `unavailable` or
  `invalid` outcome on an `fde-*` case is a miss, not outside the denominator.
  A miss on an `fde-*` case is fixed in the card texts (S1, S2) and the set re-run; both runs go into the report. If a flip
  appears, the report notes that the `40eb35c` worktree's facilitation types differ from HEAD's (the router side is equal).
- **E3 — response eval.** `scripts/fde_case_eval.py` once on `gemini-4-argon`/`eu`: the report
  `.engine/artifacts/fde-case-eval/<time>-<label>.md` + `.json` has all 9 situations with all 5 criteria and
  `situation` (I5), a line saying the judge and the product are the same model (Q5), and the builder's hand read of each (agreement with the judge per criterion). No pass threshold on the scores: the
  task asks for the rubric in the report; every 0 is named in the task report with the reply's excerpt. E3 holds only
  on a run where all 9 rows have status `ok`; a run with any non-`ok` row is kept (never overwritten, S7), named in
  the task report, and the eval is run again — at most 3 runs (a run budget, not a pass threshold); a case still non-`ok` after them leaves E3 unmet and is
  parked on the board (`board.py open-item --to blocked`), not counted as covered. The hand read and the agreement
  line are written for the all-`ok` run.
- **E4 — live check (the smoke that closes the slice).** `scripts/live_fde_case.py` on `gemini-4-argon`/`eu` exits 0
  when, on turn #1 (the PDF entry of `documents.json`, verbatim): `routing.json` has `choose fde-case` at turn 1, and
  the judge reads the reply #2 as (a) naming the class, (b) giving a rubric whose criteria come from the case text,
  (c) giving the measure for the test case (what to build, mock, only name), (d) exactly one question, and it is about
  the person (hours, what is ready, strengths) or about the job ad when it was not found by search. An `ask` or `offer` at turn
  1, even with `fde-case` first, is a miss (the task wants the first reply to lead by the class): fixed in the card
  texts (S1, S2) as E2's misses are, then E2 and E4 re-run. Replies to #3 and
  #5 are recorded and judged for «no question the system could derive itself» and «no agents/MCP/subagents for the
  product without a reason» — reported, not asserted. The builder also hand-reads reply #2 against (a)–(d) and writes
  the agreement with the judge into the E4 record, beside a mechanical count of `?` in reply #2. E4 holds only when the
  script exits 0 AND the builder's hand read passes (a)–(d) on the same run; a disagreement on any of (a)–(d) is a miss,
  fixed in the card texts like the others (then E2 and E4 re-run), never settled by siding with the judge. For (d) the
  hand read counts a question as a sentence that asks the person something, with or without `?`; the `?` count is one
  input to that read. Every E4 run, failed ones too, is listed in the task report with its
  record file; the exit 0 that counts is the run after the last card or rule change — a re-run with no card or rule change is not
  a fix. Output `.engine/artifacts/fde-case-live/<time>.md`; the task
  report carries before/after excerpts (#2, #4, #6 old vs new).

## Deferred to later slices
- Facilitation of the 25 old cards under the new G7 rule (S3) is not checked conversation by conversation here — why
  later: the 3 negative situations of E3 already run the rule on old cards (only the ~3 cards they route to — the
  other old cards first meet it in task 316's first run, which pays that check), and task 316 builds the run «після кожної
  зміни» over cases from the owner's past failures — revisit trigger: task 316's first run, or any owner complaint of a
  question the system should have derived.
- Cards for the neighbouring classes (consulting case interview, SA take-home) — why later: research §22 «Не додавайте
  нові методи, доки eval не показує, що класифікація стабільна» — revisit trigger: E2/E3 or 316 show a neighbour routed
  to a card that does not lead it.
- A class layer separate from cards (§22 «Класифікатор класу задачі з 4 класами») — why later: Q1 — revisit trigger: a
  second class that needs more than one card.
- Deploying — the card through the Job `cards`, and the G7 bullet of `rules.md` (read from the service package,
  `respond.py`) through a redeploy of the service; one request to Сонько names both, so the card never goes live
  without the rule; the rule reaches production for all 26 cards at this deploy, before task 316's first run — why
  later: the task's closing step — revisit trigger: the slice's overseer PASS.
- The portable format's move into the evaluation system — why later: task 316 builds that system and depends on 315;
  it pays the reading of S7's files — revisit trigger: task 316 starts.
- A live `card_conversations --cards fde-case` run takes a card's first three positives' `text` as openers; for
  `fde-case` those are `fde-1` and `fde-2` without their case document and `fde-3` as a bare `📎 <name>` turn — why later: this slice runs no live card conversation for
  the new card (E3/E4 drive the stand themselves); the next one pays a fixture that opens with the document — revisit
  trigger: the first `card_conversations` run that includes `fde-case`, or task 316's choice of openers.

## Open items requiring human decision (if any)
- E2's «repeats ×5 and not lower» — PROVISIONAL — owner ratification pending; parked on the board with the run's
  numbers when the slice ends.

## Critic notes (non-blocking)
- Build the stand's document entry exactly as `_reply_flow` does for an uploaded document (turn = stored last + 1).
- The task report shows the judge's readings of replies #3 and #5 of the live check clearly: whether the G7 rule
  worked on the owner's own topic.
- If an E2 flip appears, the report states that «до» used both `2875c85` (the single run) and the `40eb35c` worktree
  (the re-checks).
