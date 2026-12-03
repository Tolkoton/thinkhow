# Звіт: 748 — брак тесту: на ході 1, коли router відповідає choose, FIRST_REPLY_LINE рівно раз у кожному виклику

## Що змінилось для власника
- Тепер є тест, який падає, якщо тема, відкрита одразу вибором способу (router відповів `choose` на ході 1),
  отримає рядок «Перша відповідь у темі» двічі в одному виклику моделі — у router-а чи у facilitator-а — або
  не отримає його у facilitator-а взагалі. Раніше тести задачі 728 пробували на ході 1 лише `ask` і fact answer.
- Робочий код не змінено: справжньої вади тест не знайшов.

## Демонстрація на хвилину
`uv run pytest -q tests/contract/router/test_rt_gap_first_reply_of_an_ask_or_answer.py` → `5 passed`.

Новий тест — `test_a_topic_opened_by_a_choose_carries_the_line_once_per_call_and_shows_only_the_facilitator`
у `tests/contract/router/test_rt_gap_first_reply_of_an_ask_or_answer.py`: `respond` на ході 1 з порожньою
історією, router відповідає `choose("alpha")`, facilitator — своєю відповіддю. Тест перевіряє:
- одна routing decision `choose`; рівно один виклик router-а і один виклик facilitator-а (stream);
- `FIRST_REPLY_LINE` трапляється рівно раз у frame router-а і рівно раз у frame facilitator-а;
- текст, який бачить людина (усі `ReplyDelta` разом), — це рівно reply facilitator-а.

Прогони на вадах (кожну внесено тимчасово й повернуто `git checkout`):
- `route._contents` (`src/thinkhow/facilitation/route.py`) додає рядок двічі → `1 failed, 4 passed`: червоний
  лише новий тест (frame router-а); чотири старі тести зелені — саме прогалина, яку назвав overseer.
- `respond._state` (`src/thinkhow/facilitation/respond.py`) для щойно обраної картки на першій відповіді дає
  рядок двічі → `1 failed, 4 passed` («the facilitator's frame carries the line not once»).
- `respond._state` на першій відповіді рядка не дає взагалі → `1 failed, 4 passed` (те саме повідомлення).
- На коді як є: `5 passed`. Швидкий набір: `uv run pytest -q` → `1994 passed in 387.09s`; `uv run ruff check src tests`
  і `uv run mypy src tests` — чисто; `ruff format --check` на зміненому файлі — чисто.

## Витрати
Одна сесія runner-а; додаткових сесій не було.

## Commit-и
`5f29eb2` (тест); далі — commit перенесення задачі в `done/`.

## Відкладене
Немає.

## Рішення, які я ухвалив сам
- Тест додано в той самий файл, де overseer знайшов прогалину, з тими самими fakes (`RouterLlm`, `choose`,
  `fac_answer`), а не в новий файл.
- «Лише reply facilitator-а» перевірено як рівність усього показаного тексту reply facilitator-а: у `choose`
  router не має власного reply, тож будь-який зайвий показаний текст зробить тест червоним.
- Overseer цю зміну не судить: зміна лише в тестах (поза `SOURCE_DIRS="src"`), як і в задачі 745; тому звіт
  читає `reader`.
