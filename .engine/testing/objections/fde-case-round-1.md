# Objection package — fde-case, round 1 (task 315)

One disputed test. Everything else of the six sealed files is green on the implementation.

## 1. `tests/contract/fde_case/test_fc_disputed_q1_eval_stand.py::test_an_invalid_judge_answer_is_retried_once_then_recorded_judge_invalid`

Fails: `AssertionError: ('fde-a', {'fde-a': 4, 'oth-d': 2})` at `assert judge.counts[cid] == 2`.

Contract line: Seam 4 — «a fake judge returning `null` for a criterion whose `applies` includes the case, or a score
outside 0/1, is invalid → one retry → `judge_invalid` recorded for that case». The implementation does exactly that:
every case is judged twice and recorded `judge_invalid` (the statuses and null scores of all three rows pass).

Why the test is wrong: the cases `fde-a` (`doc_alone()`) and `fde-b` (`doc_third()`) have the SAME own turn — `📎 Кейс.pdf`
with `docs/case.txt`, so the model reads both as `document_turn("Кейс.pdf", DOC_TEXT)`. `fc_fakes.marking_stream` builds
`own` from the three cases and marks a reply with `ids[0]` of every case whose own turn equals the person's turn, so
`fde-b`'s reply carries `[[fde-a]]`, not `[[fde-b]]`. `fc_fakes.Judge` names the case only by that mark, so both of
`fde-b`'s judge calls are counted under `fde-a` (2 + 2 = 4) and `bad["fde-a"]` is answered for `fde-b` too. No
implementation can give `counts["fde-a"] == 2` here: the judge must see the judged reply, and that reply carries the
other case's mark. (If the stand added its own `[[fde-b]]` to the judge's prompt, the fake would see two ids and fail
its own `assert len(seen) == 1`.)

Asked: make the two document cases distinguishable to the fake — e.g. give `doc_third()` its own document
(`docs/case-b.txt` with a different text, written by `loaded()`), or `marking_stream` mark by the topic rather than by
the turn text — and keep the assertions (two judge calls per case, `judge_invalid`, null scores) as they are.
