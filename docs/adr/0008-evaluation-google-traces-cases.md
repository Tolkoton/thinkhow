# ADR-0008: Evaluation-система на Google — OpenTelemetry traces у Cloud Trace, випадки файлами, суддя — Gen AI evaluation service

## Status

ACCEPTED 2026-11-30. Почати traces з Google — рішення власника (задача 316, 2026-11-27, сесія Thinkhow): «Добре, по
трейсінгу давай почнемо з гугла.» Що з поради Claude береться, що ні, і будова — рішення архітектора (Claude,
задача 316) [не слова власника]. Двосторонні двері: кожну частину можна замінити окремо (нижче — «Як повернути»).

Date: 2026-11-30

## Context and Problem Statement

З кожною задачею в ThinkHow більше класів задач і карток (26 після задачі 315), і роутер чи картка «де-не-де падатиме»
(власник, 2026-11-27). Що вже є: `routing.json` на кожну репліку, рядок `llm_call` у Cloud Logging, набір роутера
`scripts/router_eval.py` і разові eval задач (`scripts/fde_case_eval.py`). Чого бракує: (1) одного trace на відповідь
(роутер → картка → виклики моделі → пошук), зв'язаного з `routing.json`; (2) набору випадків із реальних провалів з
очікуваним класом, карткою і rubric відповіді; (3) однієї команди, що ганяє набір на поточному коді, судить за rubric
і порівнює з попереднім прогоном («не гірше»).

## Decision Drivers

- C1 (Google, Європа), P5 (найпростіша форма, найменше нових частин), P3 (вдосконалення понад приватність; власник
  2026-11-18: «цей проект не має обмежень по GDPR»), P4 (якість ведення понад ціну).
- Spike 2026-11-30 на живих викликах з нашого проєкту `pocket-lawyer-431614`:
  - traces: `.engine/artifacts/spikes/eval-tracing-otlp-2026-11-30.{py,txt}` — OpenTelemetry SDK → OTLP/HTTP у
    `telemetry.googleapis.com/v1/traces`; trace з двома spans (`reply` → `router`, атрибут `llm.kind`) читається з
    Cloud Trace API за ~15 с. Старий експортер `opentelemetry-exporter-gcp-trace` (Cloud Trace API v2) друкує
    `DeprecationWarning` і веде на OTLP — його не беремо. Права: service account ADC сервера отримав
    `PERMISSION_DENIED cloudtrace.traces.patch`; ролі для запису (`roles/telemetry.tracesWriter`) і читання
    (`roles/cloudtrace.user`) — запит Сонькові `~/sonko/requests/2026-11-30-thinkhow-trace-roles.md`.
  - суддя: `.engine/artifacts/spikes/eval-tracing-evalservice-2026-11-30.txt` — `evaluateInstances` (pointwise, наш
    шаблон rubric) з нашого проєкту працює лише на endpoint `global`: `europe-west3` — «Unsupported region for Vertex
    Evaluation Service», `europe-west4` і `us-central1` — 404 на типовому autorater `gemini-3.5-flash`; на `global` з
    `autorater_config.autorater_model = …/gemini-4-argon` — 200 за 3–5 с, оцінка 0/1 і пояснення українською.
  - ціна: окремої ціни сервіс не називає — модельні метрики споживають виклики моделі-судді (документація API:
    https://docs.cloud.google.com/vertex-ai/generative-ai/docs/model-reference/evaluation). `gemini-4-argon` з
    2026-12-01 — $4 / 1M input, $20 / 1M output (сторонні агрегатори; сторінку цін Vertex не перевірено:
    https://cloud.google.com/vertex-ai/generative-ai/pricing). Ціну одного прогону рахує сам прогін (нижче).

## Considered Options

Traces: **A.** OpenTelemetry SDK → OTLP у Telemetry API → Cloud Trace; **B.** старий `CloudTraceSpanExporter`
(Cloud Trace API v2); **C.** Langfuse self-hosted.
Суддя: **D.** Gen AI evaluation service (`evaluateInstances`, наш rubric-шаблон, `gemini-4-argon`); **E.** власний
виклик Gemini-судді (як `fde_case_eval.py`); **F.** Langfuse evaluations.
Набір і порівняння: **G.** випадки YAML-файлами в репозиторії, звіт прогону файлами в `.engine/artifacts/eval-runs/`,
порівняння з попереднім файлом; **H.** набори в GCS/BigQuery і прогони у Vertex AI Experiments.

## Decision Outcome

Беремо **A + D + G**.
- **A.** Один trace на відповідь: корінь `reply` у workspace, усередині — роутер, картка (фасилітатор), кожен виклик
  моделі з його `kind`, пошук і старт глибокого дослідження. Id trace пишеться в кожне рішення роутера в
  `routing.json` і в рядок `llm_call` (разом із полями `logging.googleapis.com/trace`, щоб Cloud Logging сам
  показував посилання на trace); корінь trace несе шлях до `routing.json` цієї теми і номер репліки. Інструментування —
  стандартний OpenTelemetry, тож перехід на інший приймач (Langfuse теж приймає OTLP) — зміна експортера, не коду.
- **D.** Суддя — evaluation service з нашим шаблоном rubric, кожен критерій — окремий pointwise-виклик з оцінкою 0/1 і
  поясненням. Endpoint `global` (у Європі сервіс з нашого проєкту не працює); дані — випадки з розмов власника,
  у межах його слова про GDPR. Модель-суддя — та сама `gemini-4-argon`.
- **G.** Випадок — файл у репозиторії (вхід: репліки й документи теми; очікуване: клас/картка; rubric). Прогін —
  одна команда, звіт `.md` + `.json` поруч із попередніми, порівняння з останнім попереднім прогоном по кожному
  випадку і критерію; гірше — код виходу 1.
- Чому не **B**: застарілий, Google сам веде на OTLP. Чому не **C/F**: Langfuse v3 — web, worker, Postgres,
  ClickHouse (≥ 8 GiB), Redis, S3; на сервері не вміститься, на Cloud Run — керовані бази й постійна ціна; його
  перевага — інтерфейс позначення багатьох розмов, якого нам поки не треба. Чому не **E** як основний: власник
  обрав Google; сервіс бере на себе шаблон судді й розбір відповіді. Чому не **H**: набір із десятка випадків
  читається з git разом із кодом, що його змінює; Experiments і BigQuery додали б частини без нового знання (P5).

### Consequences

- Нові залежності: `opentelemetry-sdk`, `opentelemetry-exporter-otlp-proto-http`.
- Нові права: `roles/telemetry.tracesWriter` для `thinkhow-web@` і `sonny-subscriber@`, `roles/cloudtrace.user`
  для `sonny-subscriber@` (Сонько). Без них відповідь працює як раніше; trace просто не записується.
- Cloud Run без постійного CPU: spans відправляються в межах запиту (flush наприкінці відповіді).
- Endpoint судді `global` — виняток із C1 лише для інструмента розробки, не для відповідей людям.
- Прогін набору — обов'язковий після задач, що змінюють роутер, картки чи промпти (AGENTS.md, «Verifying a change»).

### Як повернути

Traces: вимкнути змінною `THINKHOW_TRACE=false` або змінити експортер. Суддя: замінити клієнт evaluation service
прямим викликом моделі з тим самим шаблоном (формат випадку й звіту не зміниться). Langfuse: якщо знадобиться
інтерфейс позначення багатьох розмов — OTLP-експортер на Langfuse, випадки імпортуються з YAML.

## Доповнення 2026-12-01 — «не гірше» для набору роутера (`scripts/router_eval.py`) після зміни карток

Рішення Claude (задача 762, відкритий пункт `fde-case-e2-repeats`) [не слова власника]: правило трьох питань Stop
hook-а — правило вимірювання, не продукт; оборотне; людина не потрібна. Запис AUTONOMOUS —
`.engine/overseer/escalations.md`, 2026-12-01, «open item 762». Взято з контракту `.engine/slices/fde-case.md`, E2,
де воно стояло як PROVISIONAL.

- Набір роутера ганяють двічі: «до» — на картках і наборі commit-а до зміни (у `git worktree` того commit-а з його
  власним `scripts/router_eval.py`, ніколи в робочому дереві), «після» — на зміненому.
- Стара ситуація, правильна першою в «до» і неправильна в «після», проганяється ще 5 разів з кожного боку
  (`--only <id>`; перший одиночний прогін не рахується). Її частка правильних першими в «після» не має бути нижчою,
  ніж у «до». Так само перевіряється hard negative, зламаний в одиночному «після», але не в «до»: вирішує повтор.
- Відкинуто: фіксований допуск («не більше 2 перевернутих ситуацій») — він пропустив би справжній регрес на сусідній
  картці. Ціна повтору — кілька хвилин.
- Як повернути: змінити цей розділ (і контракт slice-а, що на нього посилається); перевиміряти лише перевернуті ситуації.
