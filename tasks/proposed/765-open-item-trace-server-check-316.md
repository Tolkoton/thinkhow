# 765 — Серверна перевірка trace (316)

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: trace-server-check-316

## Що сталося
Задача 316 дала кожній відповіді trace у Cloud Trace (slice answer-trace); локально перевірено (.engine/artifacts/answer-trace-live/2026-11-30T234913Z.md, exit 0). На сервері перевірити можна лише після того, як auto_deploy.py викладе commit «board: 316-evaluation-tracing-google → done» (рядок deployed у ~/.local/state/thinkhow-deploy/journal.log) і власник дасть першу відповідь у ThinkHow після цього.

- Записано: 2026-12-01T00:20:14Z, агент
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
PYTHONPATH=src uv run python scripts/live_answer_trace.py --server --since <час рядка deployed>; exit 0 — AC2 задачі 316 доведено (запис .engine/artifacts/answer-trace-live/<час>-server.md), exit 3 — живої відповіді ще немає, exit 1/2 — розібрати за записом.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
