# 764 — звіт: test, що шле POST /reply через web app і перевіряє trace

## Що змінилось для власника
Для людини в розмові нічого не змінилось: production code той самий. З'явився test, який не дасть тихо зламати
tracing відповіді у web layer. Відповідь стрімить `_Finishing`: worker thread під копією context-у запиту. Якщо хтось
замінить це на звичайний `StreamingResponse` (Starlette тоді гонить generator через `iterate_in_threadpool`, кожен
chunk в іншому context-і), `routing.json` запишеться без `trace_id`. Sealed contract tests цього не бачать: вони
викликають `workspace.reply` напряму. Новий test — бачить.

## Демонстрація на хвилину
`uv run pytest tests/contract/answer_trace/test_at_web_reply.py -q` → 1 passed.
Test (`tests/contract/answer_trace/test_at_web_reply.py`) шле `POST /topics/{uid}/{topic_id}/reply` через `create_app`
і `TestClient` з `InMemorySpanExporter`. Він перевіряє: 200 і `event: answered`; один корінь `reply` без батька;
`route` і `lead` — його діти; усі spans в одному trace; рішення в `routing.json` має `trace_id` цього trace (рядок 80).

Перевірено, що test ловить поломку (mutation, потім відкочено, `git status` чистий): `_stream` повертав
`StreamingResponse(_sse(events), media_type="text/event-stream", headers=headers)` замість `_Finishing(...)` →
новий test падає на :80 з `KeyError: 'trace_id'` (OpenTelemetry пише «Failed to detach context»), а
`uv run pytest tests/contract/answer_trace -q` → 1 failed, 36 passed: усі sealed tests лишаються зеленими.

## Витрати
Додаткових сесій не було. Один overseer (PASS, 20261203T093621Z-121a70).

## Commit-и
6fa28ac (test), далі commit закриття задачі.

## Перевірка
Повний набір: `uv run pytest -q` → 1999 passed in 391.18s. ruff check, ruff format --check, mypy на файлі — чисто.

## Відкладене
За цієї mutation перевірки батьків (`route`/`lead` — діти `reply`) лишились зеленими; поломку ловить саме перевірка
`trace_id` у `routing.json`. Overseer у devil's advocate зауважив: інша поломка могла б загубити span лише для `lead`
після того, як рішення вже записане з правильним `trace_id`, і тоді test би її не помітив. Такої поломки в коді немає
і жодна mutation її не показала, тому я лишив як є.

## Рішення, які я ухвалив сам
- Test — новим файлом поруч, а не в `test_at_answer.py`, як вказує задача: п'ять файлів answer-trace sealed
  (`.claude/state/testing/seals/answer-trace.json`), зміна в них зламала б печатку.
- Mutation для червоного прогону — звичайний `StreamingResponse` Starlette: це і є `iterate_in_threadpool` на кожен
  chunk, той приклад, який називає задача.
- Identity в test-і — `FixedIdentity` з id Alice, без підробки IAP token: test перевіряє tracing, а не вхід.
