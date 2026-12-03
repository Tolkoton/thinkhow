# 759 — звіт: повтор «лише зміни карти» тримає межу 300 с

## Що змінилось для власника
Для людини в розмові нічого не змінилось: production code той самий. З'явився test, який не дасть тихо зламати ось що.
Коли модель повернула відповідь без змін карти, settle.py повторює запит «лише зміни карти». Цей повтор має чекати
модель до 5 хв, як усі виклики без власної межі. Якщо хтось колись дасть схемі повтору межу потоку (3 хв), test упаде.

## Демонстрація на хвилину
`uv run pytest -q tests/platform/test_measured_limits.py -k update_only` → 3 passed. Test
`test_an_update_only_retry_keeps_the_instance_limit_of_five_minutes` (tests/platform/test_measured_limits.py:181)
проганяє `generate_json` через `production_llm(SlowGemini)` для трьох схем повтору: `update_schema(ALPHA)`,
`RoutedFacilitatorUpdateOnly` (`_routed(ALPHA)[1]`) і `FactUpdate`. Виклик триває 250 с, і test чекає, що його не обірвуть.
Перевірено, що test справді ловить поломку (mutation, потім відкочено): `FactUpdate` дали `llm_timeout_s = 180`,
`update_schema` дали `__base__=FactUpdate` → усі три випадки падають з `AssertionError: a 250 s retry was cut at 185 s`.

## Витрати
Додаткових сесій не було. Один overseer (PASS, 20261203T052632Z-eb7ad7).

## Commit-и
77b5d60 (test), далі commit закриття задачі.

## Перевірка
Повний набір: `uv run pytest -q` → 1998 passed in 388.47s. ruff check, ruff format --check, mypy — чисто.

## Відкладене
Overseer помітив вузьку прогалину: test ловить межу нижче 250 с, але не межу між 250 і 300 с (скажімо, 270 с).
Задача боїться саме успадкування 180 с, і 250 с — число з самої задачі, тож я лишив як є.

## Рішення, які я ухвалив сам
- Обрав варіант «прогін SlowGemini на 250 с» з двох, що називає задача, а не `getattr(..., 'llm_timeout_s', None) is None`.
  Цей test перевіряє поведінку (чи виклик справді не обривається), а не те, як вона збудована.
- Fake client отримує другу відповідь (`[LONG_RETRY_S, ANSWER_S]`). Тоді обірваний виклик падає зрозумілим
  повідомленням «cut at 185 s», а не `IndexError`.
