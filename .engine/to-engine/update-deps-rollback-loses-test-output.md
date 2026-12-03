# update-deps: a roll-back keeps only the gate's finding lines, not the failing test's output

Клас: дефект
Залежить від: —
Потрібна присутність власника: ні
Режим: соло
Аудит потрібен: ні
Додаткові сесії: ні

## Що сталося
ThinkHow, task 425 (2026-11-27): `owner_action.py update-deps` rolled back `google-auth[requests]` 2.62.2 → 2.63.1
because `gate.py --layer ci` was red. `.engine/maintain/update-result.md` keeps `tail(gate stdout+stderr, 40)`
(`.claude/unattended/owner_action.py`, `gate_check` and `tail`). That is the gate's summary, two finding lines:

```
block tests/contract/document_upload/test_du_catchup_smoke.py:119 [tests] _ _ _ _ …
block tests/contract/document_upload/test_du_catchup_smoke.py:31 [tests] AssertionError
```

The assertion message held the smoke's own stdout/stderr, which would have shown why the smoke stopped. It was not
saved anywhere: `.claude/state/gate/` keeps `last-report.json` (findings only), and the pytest output is gone.
ThinkHow task 761 then spent about 60 smoke runs (under CPU load, at 8 in parallel, beside a full `-n auto` suite)
trying to reproduce the failure, and could not. With the output it would have been one read.

## Що зробити
When `update_group` rolls back after a red gate, keep the full output of the failing test step (for example
`.engine/maintain/update-output/<package>-<utc>.txt`, or the gate's own full log of the last run) and name the file
in the `СКАСОВАНО` line of `update-result.md`. A file kept per roll-back is enough; nothing else changes.

## Готово, коли
A roll-back after a red test step leaves a file with pytest's full output, and `update-result.md` names it.
