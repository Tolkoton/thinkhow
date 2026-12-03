# 765 — Серверна перевірка trace (316)

Залежить від: —
Потрібна присутність власника: ні
Режим: соло
Аудит потрібен: так
Додаткові сесії: ні
Відкритий пункт: trace-server-check-316

## Рішення власника
Слова власника (2026-12-03, сесія Thinkhow; записано Claude зі слів власника): «Продовжуй» — на повідомлення Claude,
де серед наступних кроків було «Взяти пропозиції з дошки. Їх 15, зокрема прогалини в тестах, `google-auth` і
`playwright`, які не оновились». Без 743 (власник 2026-11-11: «тут ні») і 749 (резервна копія — «поки що це не
потрібно»); вибір решти — Claude [не слова власника].

## Що сталося
Задача 316 дала кожній відповіді trace у Cloud Trace (slice answer-trace); локально перевірено (.engine/artifacts/answer-trace-live/2026-11-30T234913Z.md, exit 0). На сервері перевірити можна лише після того, як auto_deploy.py викладе commit «board: 316-evaluation-tracing-google → done» (рядок deployed у ~/.local/state/thinkhow-deploy/journal.log) і власник дасть першу відповідь у ThinkHow після цього.

- Записано: 2026-12-01T00:20:14Z, агент
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
PYTHONPATH=src uv run python scripts/live_answer_trace.py --server --since <час рядка deployed>; exit 0 — AC2 задачі 316 доведено (запис .engine/artifacts/answer-trace-live/<час>-server.md), exit 3 — живої відповіді ще немає, exit 1/2 — розібрати за записом.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
1. Перевірку зроблено 2026-12-03 о 09:38 UTC: `PYTHONPATH=src uv run python scripts/live_answer_trace.py --server --since 2026-12-01T02:28:02Z` → exit 3, «no live answer with a trace yet» (запис `.engine/artifacts/answer-trace-live/2026-12-03T093824Z-server.md`). Commit задачі 316 викладено 2026-12-01T02:28:02Z (`~/.local/state/thinkhow-deploy/journal.log`, рядок `deployed dffc74e … 316-evaluation-tracing-google … revision=thinkhow-00033-jfx`; нині працює новіша `thinkhow-00034-zfw`). Відтоді в logs сервісу `thinkhow` немає жодного рядка `llm_call` — тобто в ThinkHow ще ніхто не отримав відповіді, а не «відповіді є, але без trace». Без живої відповіді AC2 задачі 316 не перевірити, а писати в ThinkHow від вашого імені я не можу.
   Варіанти: (а) ви пишете одне будь-яке повідомлення в ThinkHow і відповідаєте тут «так» — я запущу ту саму команду й закрию задачу звітом; (б) «закрити без перевірки» — AC2 лишається не доведеним, локальна перевірка (exit 0, `.engine/artifacts/answer-trace-live/2026-11-30T234913Z.md`) стоїть як єдиний доказ.
   Порада: (а) — коштує вам одне повідомлення, а trace на сервері (OTLP exporter, права service account на Cloud Trace) локально не перевіряється.
   Відповідь:
