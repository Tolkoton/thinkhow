# Звіт: 753 — брак тесту: перша спроба stream-у дала chunk і впала до тексту відповіді, retry відповів — `first_chunk_ms` від retry

## Що змінилось для власника
- Тепер є тест, який падає, якщо рядок `llm_call` запише `first_chunk_ms` від спроби, що впала, а не від тієї,
  що відповіла. Раніше тест задачі 744 пробував лише спробу, яка зависла до першого chunk-а, тож старе значення
  не записувалось ніколи, і прибраний скид `call.first_chunk_ms = None` цей тест не помічав.
- Робочий код не змінено: справжньої вади тест не знайшов.

## Демонстрація на хвилину
`uv run pytest -q tests/platform/test_llm_call_kind.py` → `4 passed`.

Новий тест — `test_a_first_chunk_of_an_attempt_that_failed_before_the_reply_is_not_the_one_logged` у
`tests/platform/test_llm_call_kind.py`. Fake `TimedGemini` отримав параметр `broken_streams`: такий stream через
2 s надсилає перший chunk (`{"int` — ще не текст відповіді, тож `shown` лишається false і retry дозволено), а тоді
падає з `httpx.ReadTimeout`. Retry думає `think_s=20.0` і відповідає. Тест перевіряє `attempts == 2` і
`first_chunk_ms == 20000` (не 2000 від першої спроби).

Прогони:
- Вада: у `src/thinkhow/platform/llm.py:147` рядок `call.attempts, call.first_chunk_ms = attempt + 1, None` тимчасово
  замінено на `call.attempts = attempt + 1` → `1 failed, 3 passed`, `assert 2000 == 20000`: червоний лише новий тест,
  старий `test_the_time_to_the_first_chunk_is_that_of_the_attempt_that_answered` зелений — саме прогалина, яку
  назвав overseer. Файл повернуто з копії; `git diff src` порожній.
- На коді як є: `4 passed`.
- Швидкий набір: `uv run pytest -m "not live" -q` → `1996 passed in 389.47s`; `uv run ruff check .`,
  `uv run ruff format --check src tests scripts` і `uv run mypy src tests` — чисто.

## Витрати
Одна сесія runner-а; додаткових сесій не було.

## Commit-и
`5001709` (тест); далі — commit перенесення задачі в `done/`.

## Відкладене
Немає.

## Рішення, які я ухвалив сам
- Перша спроба отримує chunk раніше (2 s), ніж retry (20 s): якби обидві думали однаково, старе значення
  збіглося б із правильним і тест не червонів би на ваді.
- Помилка обриву — `httpx.ReadTimeout` (обрив між chunk-ами): `httpx.RemoteProtocolError` спершу не дав retry,
  бо `retryable` його не пропускає; міняти класифікацію помилок задача не просить.
- Тест додано в той самий файл і на тому самому fake, де overseer знайшов прогалину.
- Overseer цю зміну не судить: зміна лише в тестах (поза `SOURCE_DIRS="src"`), як у задачах 745 і 748; тому звіт
  читає `reader`.
- `ruff format --check .` на всьому репозиторії скаржиться на два markdown-файли в `docs/research/` — це не моя
  зміна, їх не чіпав.
