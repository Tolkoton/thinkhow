# Testing: what ThinkHow's third testing review (task 755) found in testing.py

Клас: дефект
Залежить від: —
Потрібна присутність власника: ні
Режим: соло
Аудит потрібен: ні
Додаткові сесії: ні

## Що сталося
ThinkHow, task 755 (2026-12-03), the testing review after ten more slices: `tasks/done/755-open-item-testing-review/report.md`
in ThinkHow; the numbers in `numbers.txt` beside it. Eight slices are new since engine task 504's review; two of them ran
under `TESTING_POLICY=risk` (board 214; ThinkHow sets no value, so the default). Four things in `testing.py` do not
match what the ledger shows.

1. **`replay` and `stats` miss the tester's findings made by catch-up.** `replay` counts as «the tester's real findings»
   only rounds that ended `test_right` (ThinkHow: 2 tests on 2 slices). An accepted hand-in on finished code
   (`"expect": "recorded"`) whose tests fail is a finding too, and is not counted. ThinkHow has two in product or
   deliverable code: skel-platform Q8 (2026-10-22T15:47:11Z, an escaped `reply` key gave no deltas) and eval-set
   (2026-12-01T01:29:16Z, `test_es_report.py::test_a_row_carries_the_router_decision_its_check_the_scores_and_the_trace_id`;
   the fix, ThinkHow commit `9e8eeeb`, changed `scripts/eval_run.py` in three places: a report row's `router` was a list,
   `render` crashed on an `offer` row, the fallback was not named «символи / 4»). eval-set is the first slice where the
   risk policy chose the builder; the tester's catch-up came only because O7 fired on an overseer BLOCK #4 that was about
   a `noqa`, not about a missing test (`.claude/state/overseer/verdicts.jsonl`, 2026-12-01T01:16:25Z).
2. **A risk signal fires on a library name again.** answer-trace (2026-11-30) went to the tester with «the contract's
   title, Goal or Seam says «auth»»; the words in its contract are `google-auth`, `AuthorizedSession` and
   `google.auth.default()` (`.engine/slices/answer-trace.md:33`, `:56`, `:62–63`) — the class of false signal 214 already
   removed for `google.auth`.
3. **O8 does not see a deliverable outside `SOURCE_DIRS`.** eval-set's code is `scripts/eval_run.py` and
   `scripts/eval_case_from_topic.py`, named in its Seam. `is_working_code` (proposal 1771) counts only `SOURCE_DIRS="src"`,
   so `changed.code_lines` was 0; the manager had to say by hand that this is «the deliverable itself, not a smoke script».
4. **`review_numbers` puts a BLOCK on #4 that came before the tester under «code that already passed the tester's
   contract tests».** eval-set: the BLOCK at 01:16:25Z, the tester's first hand-in at 01:29:16Z. For the eight slices it
   prints «заблокував за перевіркою №4 — 1»; the true number for code the tester had tested is 0.

The earlier note (`.engine/engine-feedback.md`, 2026-11-10, «the repeat review comes early») came true: task 755 is that
review, over 28 slices, 25 of them already in 504.

## Що зробити
- `replay` / `stats`: count as the tester's findings also accepted `contract` or `block` hand-ins with `expect: recorded`
  and a non-empty `failing`, each attributed to its point; show them apart from `test_right`.
- Risk signals: do not fire «auth» on a package or module name (`google-auth`, `google.auth…`, `AuthorizedSession`).
- O8: a file the slice contract's Seam names as code of the slice counts as working code even outside `SOURCE_DIRS`.
- `review_numbers`: count a verdict on #4 for «code that passed the tester's tests» only when it is later than the
  slice's first accepted tester hand-in.
- Not asked: changing the risk policy itself. One builder slice under it is one data point; ThinkHow's next review
  (after ten more slices) will have more.

## Готово, коли
- Engine test: a ledger with a `recorded` hand-in with one failing test → `replay` lists it as a finding.
- Engine test: a contract whose Seam says only `google.auth.default()` and `AuthorizedSession` → no `risk:access`; one
  that says «sign-in» → still the tester.
- Engine test: a slice whose Seam names `scripts/x.py`, changed and touched by no test → O8 fires; a smoke script not
  named in the Seam → it does not.
- Engine test: BLOCK #4 before the tester's first hand-in → not counted by `review_numbers`; after it → counted.
