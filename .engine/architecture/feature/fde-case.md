# Feature fde-case (клас «FDE case») — one slice

Задача: `tasks/done/315-fde-case-class/task.md` (слова власника 2026-11-27, сесія Thinkhow; «А — продовжити» і «далі —
довести задачу до кінця», 2026-11-28). Дослідження: `docs/research/2026-11-27-fde-case-deep-research.md` (§4–§8,
§17–§20). Функція з одного slice-а: його заплановано окремим `/plan-slice` без розкладу на кілька, бо всі частини
(картка, правило G7, ситуації роутера, eval відповідей, живий прогін) мають один наскрізний доказ — живі виміри
E2–E4 на тій самій ревізії карток і правил. Цей запис — рамка функції для task board; рішення і шви — у контракті
slice-а.

## Goal
ThinkHow розпізнає тестове завдання на Forward Deployed Engineer як окремий клас і веде його своєю карткою
`cards/fde-case.yaml` (rubric із вагами → історія пітчу → міра демо → eval і pre-mortem → план і бюджет → репетиція),
а не Issue Tree чи GROW, що не вдались у темі `t-b221c6e5024a`; правило для всіх карток у `rules.md`: що можна
вивести з наданого чи знайти пошуком, система виводить сама, питає лише те, що змінить план і знає тільки людина.

## Acceptance criteria (owner-ratified — «Готово, коли» задачі 315)
- AC1. Тести зелені.
- AC2. Eval: 8 ситуацій §20 — клас розпізнано правильно; rubric відповіді — у звіті по кожній ситуації.
- AC3. Жива перевірка на справжній моделі: репліки #1 (PDF із `documents.json`), #3 і #5 теми `t-b221c6e5024a`
  дослівно → перша відповідь називає клас, дає виведену rubric і міру для тестового кейсу й ставить одне питання про
  людину; у звіті — уривки до/після.

## Slices (DAG)
| # | Slice | Contract | Depends on | Status |
|---|---|---|---|---|
| 1 | fde-case | `.engine/slices/fde-case.md` (sealed) | — | DONE 2026-11-30, overseer PASS 20261130T223953Z-0d08d4 |

## Evidence
- AC1: `uv run pytest -q` — 1810 passed; `uv run ruff check .`, `uv run mypy`, `PYTHONPATH=src uv run lint-imports` —
  чисто.
- AC2: роутер `.engine/artifacts/router-eval/2026-11-30T222344Z.md` — 128/128 першими, 9/9 ситуацій FDE; eval
  відповідей `.engine/artifacts/fde-case-eval/2026-11-30T223100Z-другий-картка-v2.md` — 9 рядків `ok`, оцінки за
  кожним критерієм і ручне читання (згода 50 з 51).
- AC3: `scripts/live_fde_case.py` → exit 0, `.engine/artifacts/fde-case-live/2026-11-30T221859Z.md` (routing turn 1
  `choose fde-case`, суддя і ручне читання (a)–(d) — 1); уривки до/після — `tasks/done/315-fde-case-class/report.md`.

## Deferred
- Правило «×5 і не нижче» прогону роутера — PROVISIONAL, питання власникові
  `tasks/blocked/762-open-item-fde-case-e2-repeats.md`.
- Решта — розділ «Deferred to later slices» контракту.
