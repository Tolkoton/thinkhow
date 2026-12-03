# 768 — Лічильник компонентів: кандидати грудень 2026

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: components-2026-12

## Що сталося
Лічильник компонентів (board 507), вікно 2026-11-04 → 2026-12-04. Нічого не вимкнено: вирішуєте ви. thinkhow, працювали й нічого не спіймали: `complexity_budget.py hook` (запусків 361, спрацювань 0, $0.00); `gate:SHARED TREE NOT SPLIT` (запусків —, спрацювань 1, $0.00). thinkhow, жодного запуску чи спрацювання (33): `overseer_verdict.py guard`, `reader.py guard`, `lesson_queue.py stuck`, `overseer_verdict.py record`, `testing.py record`, `reader.py record`, `gate:CONVERSATION MODEL`, `gate:tools/call`, `gate:tools/list`, `gate:bypass/noqa`, `gate:sketch/reference`, `gate:delete/coverage-unavailable`, `gate:bypass/unparsed`, `gate:GATE ESCALATION`, `gate:tests/unmapped`, `gate:tools/version`, `gate:docs/adr`, `gate:bypass/baseline`, `gate:TOOL VERSION`, `gate:sketch/outside`, `gate:bypass/config`, `gate:INSTALL NOT YET COMMITTED`, `gate:delete/passed`, `gate:simplify/unavailable`, `gate:baseline/stale`, `gate:baseline/exitfirst`, `gate:baseline/unreadable`, `feature-critic`, `journey-critic`, `master-critic`, `mvp-critic`, `simplifier`, `user-walker`. thinkhow: повтор `testing.py guard` ×13 в одній сесії (8774cb25, 2026-11-30) — повідомлення «The agent `slice-tester` is started with exactly this prompt and nothing else: `TESTING_REQUEST 20261130T220529Z-c0a88a`. It reads the request itself; anything added to the prompt would be the builder» не вчить; новий текст має казати, що зробити. thinkhow: повтор `testing.py guard` ×13 в одній сесії (8774cb25, 2026-11-30) — повідомлення «The agent `slice-tester` is started with exactly this prompt and nothing else: `TESTING_REQUEST 20261130T220529Z-c0a88a`. It reads the request itself; anything added to the prompt would be the builder» не вчить; новий текст має казати, що зробити.

- Записано: 2026-12-03T04:28:28Z, агент
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Власник вирішує по кожному: лишити, полегшити, вилучити; для повтору — новий текст повідомлення, що каже, що зробити.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
