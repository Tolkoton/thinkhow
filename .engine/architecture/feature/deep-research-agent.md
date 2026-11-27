# Feature deep-research-agent (ADR-0007) — one slice

Задача: `tasks/done/314-real-deep-research/task.md` (слова власника 2026-11-18, сесія Thinkhow; печатка контракту на
його «так» 2026-11-27). Будова — ADR-0007 (`docs/adr/0007-deep-research-gemini-agent.md`), spike
`.engine/artifacts/spikes/deep-research-agent-2026-11-18/README.md`. Функція з одного slice-а: його заплановано
окремим `/plan-slice`, без розкладу на кілька, бо всі частини (агент, згода, запуск, доставка, сторінка) мають один
наскрізний доказ — живий прогін. Цей запис — рамка функції для task board; рішення і шви — у контракті slice-а.

## Goal
Глибоке дослідження в темі робить справжній агент Gemini Deep Research: план для згоди складає сам агент, після «так»
розмова йде далі, а звіт із джерелами з'являється в темі відповіддю системи, щойно готовий, і лишається там після
повернення; перезапуск Cloud Run дослідження не губить. Замінює глибокий цикл функції research-in-conversation
(S3: власний «план → 2–4 пошуки → звіт»); швидкий пошук у відповіді не змінюється.

## Acceptance criteria (owner-ratified — «Готово, коли» задачі 314)
- AC1. Тести зелені.
- AC2. Живий прогін на справжньому агенті: тема → план від Deep Research і питання згоди → «так» → розмова йде далі,
  поки дослідження триває → звіт із джерелами з'являється в темі; після перезавантаження і повернення він на місці.
  У звіті задачі — уривки, час і ціна.

## Slices (DAG)
| # | Slice | Contract | Depends on | Status |
|---|---|---|---|---|
| 1 | deep-research-agent | `.engine/slices/deep-research-agent.md` (sealed) | — | DONE 2026-11-27, overseer PASS |

## Evidence
- AC1: `uv run pytest -q` — 1767 passed; `uv run mypy src`, `uv run ruff check src tests scripts` — чисто.
- AC2: `scripts/live_deep_research.py` → `.engine/artifacts/314/live-deep-research.txt` — усі кроки (1)–(8) PASS.

## Deferred
- Секрет `gemini-api-key` у Cloud Run `thinkhow` — крок Сонька після слова власника (текст запиту — звіт задачі 314).
- Решта — розділ «Deferred to later slices» контракту.
