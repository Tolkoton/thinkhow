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
| 2 | eval-set | `.engine/slices/eval-set.md` | 1 | planned |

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
(заповнюється наприкінці)

## Deferred
(заповнюється наприкінці)
