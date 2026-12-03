# 764 — Брак тесту (overseer): a test that POSTs /reply through create_app/TestClient with an InMemorySpanExporter and asserts route and lead spans are children of the reply root and that routing.json gets that trace_id

Залежить від: —
Потрібна присутність власника: ні
Режим: соло
Аудит потрібен: так
Додаткові сесії: ні
Відкритий пункт: test-gap-a-test-that-posts-reply-through-create-app-testclient-with-a-25ed0f6e

## Рішення власника
Слова власника (2026-12-03, сесія Thinkhow; записано Claude зі слів власника): «Продовжуй» — на повідомлення Claude,
де серед наступних кроків було «Взяти пропозиції з дошки. Їх 15, зокрема прогалини в тестах, `google-auth` і
`playwright`, які не оновились». Без 743 (власник 2026-11-11: «тут ні») і 749 (резервна копія — «поки що це не
потрібно»); вибір решти — Claude [не слова власника].

## Що сталося
Overseer прийняв юніт `answer-trace|316-evaluation-tracing-google|unit 1` (PASS, запит `20261130T235143Z-b0bfff`) і знайшов брак тесту: a change to _Finishing/_sse that resumes the generator across threads or contexts (e.g. iterate_in_threadpool per chunk) loses the current span after the first yield: route/lead become no-op spans and trace_id is None, while every contract test still passes because they call workspace.reply directly Де: `tests/contract/answer_trace/test_at_answer.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-30T23:53:05Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «a test that POSTs /reply through create_app/TestClient with an InMemorySpanExporter and asserts route and lead spans are children of the reply root and that routing.json gets that trace_id»: тест червоніє на тому, що описано вище (a change to _Finishing/_sse that resumes the generator across threads or contexts (e.g. iterate_in_threadpool per chunk) loses the current span after the first yield: route/lead become no-op spans and trace_id is None, while every contract test still passes because they call workspace.reply directly), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
