# 761 — the flaky test test_du_catchup_smoke: report

## Що змінилось для власника
- The failure was **not reproduced**. 52 runs of the same breakage («the server's 413 carrying other words») under four
  kinds of load hit the 413 substitution every time. So no cause was found, and there was nothing to fix: no test,
  smoke or product code changed.
- The tests and google-auth are not connected. In task 425 the same test file passed with google-auth 2.63.1 too
  (`tasks/done/425-maintain-2026-11-26/report.md`, line 28). Next maintenance can offer google-auth 2.63.1 again.
- **The main finding:** the cause of the 2026-11-27 failure cannot be recovered now. The text of the failed assertion
  held the smoke's own output, which says where it stopped, and the board runner kept none of it.
  `.engine/maintain/update-result.md` lines 10–12 show only two lines of the gate's summary. I wrote this up for the
  engine: `.engine/to-engine/update-deps-rollback-loses-test-output.md`. It asks the engine to keep the full test
  output on every roll-back. I also messaged the Engine session `engine-a7`. You only need to copy the file into the
  engine's inbox.

## Демонстрація на хвилину
```
uv run pytest -q tests/contract/document_upload/test_du_catchup_smoke.py -k document_too_large_shows -p no:randomly
# 1 passed in 37.43s
```
What I ran (a throwaway script outside the repository; each run is the helper's `run_smoke({"on_status": 413, "html": OTHER_WORDS})`
from `tests/contract/document_upload/du_catchup_smoke_run.py`, and counts whether the record `rewritten` /
`status 413` appears):

| Load | Runs (parallel) | 413 substituted |
|---|---|---|
| none besides the runs | 12 (6) | 12 |
| 12 CPU-burning processes on 8 cores | 8 (4) | 8 |
| beside the full suite with `-n auto` (`1998 passed in 396.84s`) | 16 (3) | 16 |
| none besides the runs | 16 (8) | 16 |

All four counted batches: 52 of 52.

## Що зроблено і що ні — по пунктах задачі
- *Reproduce: many runs, under the full suite's load, `-n auto`.* Done, see the table. Not reproduced.
- *Find the condition under which the 413 substitution does not happen.* Not found. This is the most likely explanation
  I have, and it is unproven: `_rewritten` fails whenever the smoke stops BEFORE its last step, «the topic's limit». The
  413 is substituted at that step (`scripts/smoke_test_document_upload.py`, function `refusals`). Earlier, the smoke
  waits with fixed timeouts: 20 s for a model answer (`upload`) and 15 s for each message (`shows`). It also takes a
  port by bind-and-release (`free_port` in `scripts/smoke_test_voice_dictation.py`). Under heavy load, either can stop
  the smoke early. The test's message names only the missing 413, not the earlier stop.
- *Remove the cause through the path for sealed tests.* Not done: no cause was found. Changing a sealed test or the
  smoke's timeouts on a guess would hide the next failure without explaining it.

## Відкладене
- One run in my first batch (16 runs, 8 in parallel) did not end within the helper's 480 s and was killed by its
  `timeout`. A crash in that harness lost the output of the whole batch, so I do not know what hung. The rerun of the
  same batch (16 runs, 8 in parallel, with output kept) had no hang: 16 of 16. A later batch of 24 runs, 8 in parallel,
  was stopped by the session's time limit, and its results were lost when the machine restarted. If such a hang ever
  appears in the gate, it shows as a `TimeoutExpired` in `run_smoke`, not as this test's `AssertionError`.
- If the failure comes back after the engine change, the kept output answers the question. Then this becomes a normal
  /bugfix.

## Витрати
No extra Claude sessions. About 70 smoke runs (52 counted + the lost batches) and one full suite run, all local.

## Commit-и
The commit that moves this task to `done/` (the report, the engine note and the reader's ledger). No code commits.

## Рішення, які я ухвалив сам
1. **No change to code or tests without a reproduced cause.** Raising the smoke's timeouts or changing the sealed
   `_rewritten` check would have been guesses. The task asks to remove the cause, and a guess would also hide the
   evidence next time. Easy to revisit: if the kept output names a cause, the fix is a small /bugfix.
2. **The fix that matters goes to the engine, not to ThinkHow.** The lost output is a gap in the board runner's
   `owner_action.py update-deps`, and the engine's code is not edited in this project.
3. **The paid overseer audit (`Аудит потрібен: так`) was not run.** It checks the overseer's own scenarios, and this
   task changed neither the overseer nor any working code. The report is checked by `reader`, as rule 6 says for a
   task without working code (the same reasoning as task 756).
