# Feature eval-tracing (evaluation-система на Google) — two slices

Задача: `tasks/doing/316-evaluation-tracing-google.md` (слова власника 2026-11-27, сесія Thinkhow: «…якісь типу
траси, якийсь потрохи eval датасет…»; «Добре, по трейсінгу давай почнемо з гугла.»). Рішення: ADR-0008
(`docs/adr/0008-evaluation-google-traces-cases.md`). Spike: `.engine/artifacts/spikes/eval-tracing-*-2026-11-30.*`.

## Goal
Від будь-якої відповіді ThinkHow можна дійти до її trace у Cloud Trace і назад до `routing.json`; набір випадків із
реальних провалів проганяється однією командою на поточному коді, суддя оцінює кожну відповідь за rubric, і прогін
каже, чи стало гірше, ніж у попередньому.

## Acceptance criteria («Готово, коли» задачі 316)
- AC1. Тести зелені; ADR записано.
- AC2. Жива відповідь на сервері має trace у Cloud Trace, і від нього видно `routing.json` цієї репліки.
- AC3. Прогін набору дає звіт з оцінкою кожного випадку і порівнянням із попереднім; у звіті задачі — цей звіт і ціна
  одного прогону.

## Slices (DAG)
| # | Slice | Contract | Depends on | Status |
|---|---|---|---|---|
| 1 | answer-trace | `.engine/slices/answer-trace.md` (sealed) | — | DONE 2026-11-30, overseer PASS 20261130T235143Z-b0bfff |
| 2 | eval-set | `.engine/slices/eval-set.md` (sealed) | 1 | DONE 2026-12-01 (overseer: див. звіт задачі) |

Що робить кожен: answer-trace — один trace на відповідь, id у `routing.json` і `llm_call`; eval-set — випадки,
прогін із суддею, порівняння з попереднім.

Чому два: slice 1 — робочий код продукту (`src/`), його доказ — trace живої відповіді; slice 2 — інструмент розробки
(`scripts/`, `tests/fixtures/evals/`), його доказ — звіт прогону. Різні шви, різні живі докази; зв'язок між ними —
лише id trace, який прогін бере з `routing.json` стенду.

## Build parameters
- Проєкт `pocket-lawyer-431614`; traces — OTLP у `telemetry.googleapis.com`; суддя — evaluation service, endpoint
  `global`, autorater `gemini-4-argon` (ADR-0008).
- Дані розмов власника — у випадках і в traces (власник 2026-11-18: «цей проект не має обмежень по GDPR»).
- «Не гірше» — жоден випадок не втрачає оцінку, яку мав у попередньому прогоні (критерій 1 → 0, клас правильний →
  неправильний); порогів у відсотках немає.

## Evidence
- AC1: `uv run pytest -q` (повний набір, звіт задачі); ruff, mypy, lint-imports — чисто; ADR-0008.
- AC2: локально — `.engine/artifacts/answer-trace-live/2026-11-30T234913Z.md` (exit 0: trace у Cloud Trace,
  `routing.json` ↔ trace в обидва боки). **На сервері — очікує** розгортання «316 → done» і першої відповіді власника
  (`tasks/proposed/765-open-item-trace-server-check-316.md`).
- AC3: `.engine/artifacts/eval-runs/2026-12-01T001953Z-перший.md` (exit 0, ≈ $3.16) і
  `.engine/artifacts/eval-runs/2026-12-01T003736Z-другий.md` (база — прогін 1, exit 0, ≈ $3.25); ручне читання
  прогону 1 — `2026-12-01T001953Z-перший-ручне-читання.md` (згода 62 з 62).
  Прогін 3 на остаточному коді — `2026-12-01T013438Z-третій.md` (база — прогін 2, **exit 1**: fde-n1 і fde-n3
  situation, підтверджені повтором, на незмінному продукті; ручне читання поруч; пропозиція
  `tasks/proposed/767-open-item-eval-situation-repeats.md`), ≈ $3.47.

## Deferred
Перенесено з контрактів slice-ів (там — ціна чекання й повні тригери).
- **Серверний доказ AC2** — після розгортання «316 → done» і першої відповіді власника: `PYTHONPATH=src uv run python
  scripts/live_answer_trace.py --server --since <час розгортання>`; пункт `proposed/` «Серверна перевірка trace (316)».
- `traceparent` запиту Cloud Run як батько кореня `reply` — тригер: повільна відповідь, яку span `reply` не пояснює.
- Trace доставки глибокого дослідження і Job навчання — тригер: зламана доставка без причини в лозі.
- Об'єднати набір роутера (128) з набором evals — тригер: третій набір або ситуація, яку правлять у двох місцях.
- Перенести `scripts/fde_case_eval.py` і `fde-case.yaml` на новий набір — тригер: перша зміна критерію 315 в одному
  з двох місць.
- Міграція схеми звіту evals — тригер: перша зміна `meta.schema`.
- Vertex AI Experiments / Langfuse — тригер: власник хоче переглядати багато розмов в інтерфейсі.
- Ціна прогону за сторінкою Vertex / рахунком — тригер: перший місячний рахунок із прогонами.
- Окрема оцінка кожної відповіді розмови — тригер: провал неостанньої відповіді, якого набір не впіймав.
