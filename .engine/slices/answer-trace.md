# Slice answer-trace — planning artifact

Task: `tasks/doing/316-evaluation-tracing-google.md` (клас 3, конвеєр, без нагляду). Driven mode: slice 1 feature-а
`.engine/architecture/feature/eval-tracing.md`; рамку взято звідти й з ADR-0008, не спитано.

## Goal
Кожна відповідь ThinkHow (`/reply`, `/retry`, документ теми) має один trace OpenTelemetry у Cloud Trace проєкту
`pocket-lawyer-431614`, і від розмови можна дійти до trace й назад.

Вимірна ціль:
1. Один trace на відповідь: корінь `reply` і всередині нього — `route` (рішення роутера), `lead` (картка веде), по
   одному span `llm` на кожен виклик моделі з атрибутом `thinkhow.kind` (= поле `kind` рядка `llm_call`: назва схеми
   або `search`), `research.start` (старт глибокого дослідження). Усі spans однієї відповіді мають один trace id.
2. Від trace до розмови: корінь несе `thinkhow.topic_id`, `thinkhow.turn` (номер репліки людини, на яку відповідь),
   `thinkhow.routing` (= `users/<uid>/<topic_id>/routing.json`); span `route` — `thinkhow.decision.kind`,
   `thinkhow.decision.card_id`, `thinkhow.decision.candidates`.
3. Від розмови до trace: кожне нове рішення роутера, записане в `routing.json` цією відповіддю, має `trace_id` (32
   hex) цього trace; кожен рядок `llm_call` у межах відповіді має `trace_id` і поля Cloud Logging
   `logging.googleapis.com/trace` (`projects/<project>/traces/<id>`) та `logging.googleapis.com/spanId`.
4. Жива перевірка: відповідь на справжній моделі з tracing у Cloud Trace (локальний стенд, той самий код, що на
   Cloud Run) → trace читається з Cloud Trace API, має spans з п. 1 і атрибути з п. 2, а `trace_id` у `routing.json`
   стенду дорівнює id цього trace.

## Premise verified
- P1: OTLP/HTTP-експорт OpenTelemetry SDK у `https://telemetry.googleapis.com/v1/traces` з токеном Google і
  заголовком `x-goog-user-project` записує trace, який читає Cloud Trace API v1 (`…/traces/<id>`), з батьківством
  spans і атрибутами як labels — verified 2026-11-30: `.engine/artifacts/spikes/eval-tracing-otlp-2026-11-30.{py,txt}`
  (trace `af32186e…`: `reply` → `router`, label `llm.kind`). Перший експорт у проєкт — 404 «_Trace bucket not found»
  на читанні, наступні — 200 (bucket створився); тепер створено.
- P1b: не-рядкові атрибути приходять у labels Cloud Trace v1 рядками за правилом: int → десятковий рядок (`1` →
  «1»), bool → «true»/«false», `list[str]` → компактний JSON-масив з порядком (`["fde-case","issue-tree"]`) —
  verified 2026-11-30 тим самим spike-ом (trace `03495130…`, розділ P1b у `.txt`). Spike слав статичний `Authorization: Bearer`;
  `AuthorizedSession` (оновлює токен, потрібне на Cloud Run з токеном на 1 год) приймається `OTLPSpanExporter(session=…)`
  за сигнатурою — живцем це підтверджує лише smoke (Exit criterion).
- P2: права. ADC сервера (`sonny-subscriber@`) — `PERMISSION_DENIED cloudtrace.traces.patch` (spike); `thinkhow-web@`
  має лише `roles/aiplatform.user`. Ролі `roles/telemetry.tracesWriter` (обидва) і `roles/cloudtrace.user`
  (`sonny-subscriber@`) — запит Сонькові `~/sonko/requests/2026-11-30-thinkhow-trace-roles.md` (2026-11-30). Без них
  експорт падає у фоні, відповідь не змінюється (I1). Ролі видано: `~/sonko/done/2026-11-30-thinkhow-trace-roles.md`
  («Дата виконання: 2026-11-30 23:05 UTC», `roles/telemetry.tracesWriter` для обох, `roles/cloudtrace.user`).
- P3: Cloud Run сервісу `thinkhow` без `--no-cpu-throttling` (анотації ревізії: лише `startup-cpu-boost`, перевірено
  `gcloud run services describe` 2026-11-30): CPU є лише поки запит відкритий, тож spans треба відправити до кінця
  відповіді (Q4).
- P4: `_Finishing` (`web/server.py`) проганяє весь генератор відповіді в одному потоці (`context.run`), тож поточний
  контекст OpenTelemetry (contextvars) живе між `yield` генератора — перевірено читанням коду; тест Seam 2.

## Out of scope (deliberately)
- Набір випадків, прогін, суддя — slice `eval-set`.
- Trace сторінок, голосу (`/voice`, `/speak`), Job навчання — не відповіді в розмові; доставки глибокого дослідження
  (`deliver_research`) — хід без виклику моделі й рішення роутера («Deferred»); власник просив trace відповіді.
- Зв'язок із trace запиту Cloud Run (`traceparent` від балансувальника): корінь — наш `reply`; приєднання до запиту —
  «Deferred to later slices», з тригером.
- Вибірка (sampling): кожна відповідь записується (одна людина-дві, ціна мізерна).
- Права в Google — Сонько (P2); розгортання — `scripts/auto_deploy.py` після «→ done».

## Seam (contract)
- **`thinkhow.platform.trace`** (новий модуль, лише OpenTelemetry і google-auth):
  - `configure(settings: Settings, exporter: SpanExporter | None = None) -> None` — один раз у composition root:
    `settings.trace` вимкнено → no-op tracer; інакше `TracerProvider(resource={service.name: "thinkhow",
    gcp.project_id})` + `BatchSpanProcessor(exporter)`; процесор — завжди `BatchSpanProcessor` (і з
    переданим експортером: тести йдуть тим самим шляхом, що й Cloud Run, і перед перевіркою викликають `flush()` або
    читають після кінця відповіді, бо `_answer` сам робить flush); `exporter=None` → OTLP/HTTP у
    `https://telemetry.googleapis.com/v1/traces` з `google.auth.transport.requests.AuthorizedSession(ADC)` і
    `x-goog-user-project: settings.project`; якщо ADC не знайдено (`google.auth.default()` кидає), `configure` пише
    рядок логу `trace_unavailable` і лишає no-op — ніколи не кидає (Seam 4c перевіряє і цей шлях); таймаут експортера 3 с на запит (щоб
    фоновий експорт, що висить, не тримав замок експорту довше). Тести дають `InMemorySpanExporter`. Провайдер — змінна модуля, не
    глобальний провайдер OpenTelemetry (тести переналаштовують).
  - `root(name: str, **attributes) -> ContextManager[Span]` — єдиний, хто починає trace: новий корінь (без батька,
    навіть коли поточний span є). Лише `workspace._answer` його викликає.
  - `span(name: str, **attributes: str | int | bool | list[str] | None) -> ContextManager[Span]` — лише дитина: коли
    поточного span-а, що записується, немає, — неробочий span (нічого не записує, нового trace не починає). Тож виклик
    моделі поза відповіддю (стенд роутера, Job навчання) trace не має і його `llm_call` полів trace не має.
    None-атрибути і порожні списки не пишуться (label відсутній; `choose` може мати `candidates: []`, `route.py:62`).
  - До `configure` і після `reset()` — no-op: `root`/`span` неробочі, `trace_id()` None, `log_fields()` `{}`.
  - `reset() -> None` — назад у no-op; старий провайдер закривається (`shutdown`) так само в daemon-потоці з
    `join` до 3 с, тож експортер, що висить, не тримає teardown (тести: fixture скидає після кожного тесту, бо pytest-xdist жене багато тестів в
    одному процесі).
  - `trace_id() -> str | None` — 32 hex поточного trace, None поза span-ом або коли tracing вимкнено.
  - `log_fields() -> dict[str, str]` — `trace_id` (32 hex), `logging.googleapis.com/trace`,
    `logging.googleapis.com/spanId` (16 малих hex, `format(span_id, "016x")` — форма, яку чекає Cloud Logging; Cloud
    Trace v1 показує той самий id десятковим) поточного span-а; `{}` поза span-ом.
  - `flush(timeout_s: float = 3.0) -> None` — `force_flush` провайдера в окремому daemon-потоці і `join(timeout_s)`;
    ніколи не кидає і повертається не пізніше ніж за `timeout_s` (+ запас). Бо в OpenTelemetry SDK 1.45.1
    `BatchSpanProcessor.force_flush` свого таймауту не має (`timeout_millis` не використовується, експорт іде в потоці
    викликача — `opentelemetry/sdk/_shared_internal/__init__.py:231-237`, issue 4568), тож межу дає лише наш join.
    Spans, чий експорт не встиг за межу, втрачено (Cloud Run заморожує CPU після запиту, P3) — для tracing прийнято, I1
    тримається.
- **`Settings.trace: bool | None = None`** (`THINKHOW_TRACE`): None → увімкнено поза local, вимкнено в local; явне
  значення перемагає (стенди evals вмикають у local).
- **`platform.log.log_event`** додає `trace.log_fields()` до рядка (поля з викликача перемагають, як і зараз).
- **`platform.llm.VertexLlm`**: кожен з `stream_json`, `generate_json`, `search_text` — у span `llm` з атрибутами
  `thinkhow.kind`, `thinkhow.model`, `thinkhow.search`, а після виклику — `thinkhow.outcome`, `thinkhow.attempts`,
  токени; рядок `llm_call` пишеться всередині span-а (отже несе його поля). `ScriptedLlm` (local) — так само span
  `llm` з `thinkhow.kind`, без мережі.
- **`facilitation.converse._converse`**: виклик роутера і `_decision` — у span `route`; після рішення атрибути
  `thinkhow.decision.kind|card_id|candidates`. **`facilitation.respond.lead`** — увесь хід картки в span `lead` з
  `thinkhow.card_id`. **`facilitation.deep.deep_agreed`**: `researcher.start` — у span `research.start`.
- **`facilitation.types.Decision.trace_id: str | None = None`** — нове поле; старі `routing.json` без нього читаються.
  Запис: ключ `trace_id` пишеться лише коли він не None (виключення саме цього поля, напр.
  `Field(exclude_if=lambda v: v is None)` або серіалізатор моделі); інші None-поля (`profile`, `card_id`, `end`) —
  обов'язкові, лишаються в JSON як `null`. Отже рішення без `trace_id` після перезапису байт-у-байт те саме, що було.
- **`workspace.topics._answer`**: увесь хід відповіді — у кореневому span `reply` (`trace.root`, атрибути Goal 2);
  нові рішення роутера пишуться в `routing.json` з `trace_id` цього span-а (`_write_after_answer`). Закриття кореня і
  `trace.flush()` — у `finally`, що покриває кожен вихід `_answer`: `Answered`, `Failed` (виняток фасилітатора,
  `NoUpdate`, `EmptyReply`, `Superseded`) і закриття генератора (`GeneratorExit`) — spans невдалої відповіді
  відправляються так само.
- **Назви spans (`reply`, `route`, `lead`, `llm`, `research.start`) і атрибути `thinkhow.*` — контракт**, який
  читають slice `eval-set` і `scripts/live_answer_trace.py --server`; зміна назви — зміна цього контракту.
- **composition roots**: `web/app.build_deps` і стенди (`scripts/`) викликають `trace.configure(settings)`.
- **Errors:** жодної нової помилки для викликача: експорт і flush ловлять усе в OpenTelemetry/`flush`; збій експорту —
  рядок у лозі OpenTelemetry, відповідь та сама.
- **Does NOT do:** sampling, trace запиту Cloud Run, trace поза відповіддю, нових прав.

## Decisions (with WHY)
- Q1: OTLP/HTTP у Telemetry API — бо spike P1 і ADR-0008; Google веде з `CloudTraceSpanExporter` на OTLP. Rejected:
  старий експортер (DeprecationWarning у spike), gRPC OTLP (ще одна залежність `grpcio` без потреби).
- Q2: власна тонка обгортка `platform.trace` замість прямого `opentelemetry.trace` у кожному модулі — бо один шов для
  тестів (InMemory), для вимикача і для полів логу; facilitation і workspace не знають OpenTelemetry. Rejected:
  глобальний провайдер OpenTelemetry (`set_tracer_provider` дозволено один раз — тести не переналаштують).
- Q3: `trace_id` у `routing.json` ставить workspace при записі (`_write_after_answer`) — бо це єдине місце, через
  яке проходить кожне нове рішення відповіді (`route` → `_decision`, `_end_decision` після end картки, шляхи
  deep-offer), і там же корінь, id якого ставиться; одна точка — один тест (Seam 3). Rejected (найкращий вигляд):
  `converse._decision` бере `trace.trace_id()` — дає той самий id без коду у workspace, бо `_decision` виконується
  всередині кореня; але рішень, що будуються не через `_decision` (end картки), кілька, і кожне треба штампувати окремо
  — легко пропустити новий шлях.
- Q4: `flush` (daemon-потік + join 3 с, бо `force_flush` SDK таймауту не має) у `finally` `_answer` (кожен вихід, також `Failed` і закриття генератора), після останньої події — бо CPU Cloud Run є лише в запиті (P3), а `_Finishing`
  дочитує генератор до кінця, тож flush іде після `Answered`, людина вже має відповідь. Rejected: `SimpleSpanProcessor`
  (мережевий виклик на кожен span посеред відповіді), постійний CPU Cloud Run (ціна і зміна розгортання).
- Q5: span `llm` у `VertexLlm`, а не в кожному місці виклику — бо так кожен виклик моделі (роутер, картка, settle,
  пошук, consent, факт) потрапляє в trace з тим самим `kind`, що й у `llm_call`. Тривалість span-а `llm` навколо
  генератора `stream_json` включає час, поки споживач обробляє дельти, — прийнято: точна затримка моделі вже є в
  `llm_call.latency_ms` і `first_chunk_ms`, які span несе атрибутами. Rejected: spans у викликачів (легко
  пропустити новий виклик).
- Q7: відкат на ревізію до цього slice-а: стара `Decision` (`extra="forbid"`) не прочитає `routing.json` з `trace_id`
  — теми, на які відповідали після розгортання, перестануть відповідати на старій ревізії. Прийнято: відкатів ревізій
  ThinkHow не робили; якщо знадобиться — разом із відкатом прибрати ключ `trace_id` з `routing.json` (одна команда по
  bucket). Rejected: тримати id поза `routing.json` (окремий файл) — Goal 3 і власник просять id саме в `routing.json`.
  Revisit trigger: перший відкат ревізії.
- Q6: `Settings.trace` None → за режимом — бо local-стенди тестів не мають прав і мережі, а Cloud Run має писати
  завжди. Rejected: окремий прапорець увімкнення для Cloud Run (ще одна змінна розгортання).

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: один trace на всю відповідь.** Тест через `workspace.reply` на `ScriptedLlm` і `InMemorySpanExporter`:
  усі spans мають один trace id, корінь `reply` без батька; прямі батьки: `route` і `lead` — діти `reply`, `llm`
  роутера — дитина `route`, `llm` картки — дитина `lead`; `lead` має `thinkhow.card_id` = картка, корінь —
  `thinkhow.topic_id`, `thinkhow.turn`, `thinkhow.routing`; кожен дочірній span закінчився не пізніше за корінь
  (`end_time` ≤ кореня — інакше він кінчився б після flush); дві відповіді — два різні trace. Виключає «span кожного виклику — окремий trace» і «spans другої відповіді причеплено до першої».
- **Seam 2: контекст між yield-ами генератора і паралельні відповіді.** (a) Відповідь споживається потоком, як
  `_Finishing` (`copy_context().run` в іншому потоці), — spans усе одно в одному trace і `trace_id` у `routing.json`
  той самий. (b) Дві відповіді двох тем, кожна у своєму потоці під своїм `copy_context().run`, просуваються по черзі
  (бар'єр між їхніми дельтами): два різні trace id, жоден span однієї не має батьком span іншої, `routing.json` і
  рядки `llm_call` кожної теми несуть id саме її trace. Виключає «поточний корінь у змінній модуля».
- **Seam 3: `trace_id` у `routing.json` лише для нових рішень.** Тема з двома відповідями, роутер вирішує на першій і
  на другій: перше рішення зберігає id першого trace, друге — другого; старе рішення без `trace_id` читається і
  переписується без нього. Виключає «перештампувати всі рішення останнім id».
- **Seam 4: збій експорту не чіпає відповідь** (усе — на `BatchSpanProcessor`, як на Cloud Run). (a) Експортер, що
  кидає на `export`; (b) фейковий експортер, що висить довше за межу `flush` (тест дає
  `trace.flush` малу межу або чекає join): `_answer` закінчується, `flush` повертається не пізніше ніж за `timeout_s`
  (+ запас) і нічого не кидає — це перевіряє саме наш daemon-потік з join, не таймаут бібліотеки; відповідь,
  `conversation.md` і `routing.json` такі самі, як без tracing. Виключає flush/експорт, що піднімає виняток у генератор.
  І навпаки: відповідь, що закінчилась `Failed` (фасилітатор кинув виняток), — її spans (`reply` і вже відкриті
  дочірні) експортовано, корінь закрито. Виключає flush лише після `Answered`.
- **Seam 4c: справжній експортер без мережі.** `configure(settings)` з `exporter=None` будує OTLP-експортер з
  endpoint `https://telemetry.googleapis.com/v1/traces`, таймаутом 3 с і заголовком `x-goog-user-project` = проєкт —
  перевірка полів побудованого об'єкта (облікові дані — фейк), без жодного запиту.
- **Seam 4e: `research.start`.** `deep_agreed` (згода на глибоке дослідження) всередині кореня `reply` з фейковим
  `Researcher`: рівно один span `research.start`, у тому самому trace, нащадок `reply`; виняток `researcher.start`
  не змінює поведінки (подія та сама, що без tracing).
- **Seam 4d: атрибути без значення.** Span `route` для рішення з `card_id` None і `candidates: []` не має labels
  `thinkhow.decision.card_id` і `thinkhow.decision.candidates` (не `"[]"`, не `"None"`).
- **Seam 5: span `llm` у `VertexLlm` і поля логу.** `VertexLlm` з фейковим клієнтом (як
  `tests/contract/skel_platform/`) всередині кореня: на кожен з `stream_json`, `generate_json`, `search_text` — рівно
  один span `llm` з `thinkhow.kind` (= `kind` рядка), `thinkhow.model`, `thinkhow.search`, `thinkhow.outcome`,
  `thinkhow.attempts` і токенами (= полям рядка `llm_call`), також для `unavailable`; `logging.googleapis.com/spanId` рядка `llm_call` = id саме цього span-а `llm`, не батька. `llm_call` всередині відповіді має `trace_id` = id trace і
  `logging.googleapis.com/trace` = `projects/pocket-lawyer-431614/traces/<id>`; виклик `VertexLlm` поза відповіддю при
  налаштованому tracing (як стенд роутера) — span-а немає, цих полів немає, нового trace немає.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — Tracing не змінює відповіді: ті самі події, `conversation.md`, `map.json`, `routing.json` (крім поля
  `trace_id`), що й з вимкненим tracing.
  - Domain: будь-яка відповідь `_answer` (reply, retry, документ), tracing увімкнено чи ні, експорт успішний чи ні.
  - Source: Seam (contract) «Errors» — жодної нової помилки для викликача; Goal 1.
  - Broken by: flush чи експорт, що кидає в генератор; span, що ковтає виняток фасилітатора і міняє `Failed`.
- **I2** — Усі spans однієї відповіді мають один trace id, а spans різних відповідей — різні.
  - Domain: будь-яка відповідь з увімкненим tracing, будь-яка кількість викликів моделі в ній, зокрема відповіді, що
    йдуть одночасно в різних потоках одного процесу (`_Finishing`: потік на запит).
  - Source: Goal 1 («Один trace на відповідь»).
  - Broken by: span без поточного батька (новий trace на кожен виклик); корінь, що не закривається між відповідями;
    поточний trace у змінній модуля замість контексту.
- **I3** — Кожне рішення роутера, яке відповідь додає в `routing.json`, має `trace_id` цієї відповіді; рішення,
  записані раніше, не змінюються.
  - Domain: будь-яка відповідь з рішеннями роутера (0, 1 чи 2 — choose після end) і будь-яка попередня історія
    `routing.json` (з `trace_id` чи без).
  - Source: Goal 3.
  - Broken by: штамп усіх рішень останнім id; штамп лише першого нового рішення; `"trace_id": null`, дописаний у
    старі рішення (JSON старого рішення має лишитись байт-у-байт тим самим); `exclude_none` на всьому файлі —
    зникають обов'язкові `profile`/`card_id`/`end`, файл не читається.
- **I4** — Кожен рядок `llm_call`, записаний всередині відповіді, несе `trace_id` її trace; поза span-ом — без
  полів trace.
  - Domain: усі три виклики `VertexLlm` (`stream_json`, `generate_json`, `search_text`), успіх і `unavailable`.
  - Source: Goal 3.
  - Broken by: рядок логу, записаний після виходу зі span-а; поля trace з порожнім id; `VertexLlm` без span-а `llm` —
    поля trace успадковано від батька (`spanId` батька).

## Conversation delta
немає — slice не змінює розмови: ні станів, ні намірів, ні питань (`.engine/architecture/conversation-model.json`
у проєкті немає).

## Exit criterion
- Тести контракту (Seams 1–5, I1–I4) зелені; `uv run pytest -q`, `uv run ruff check .`, `uv run mypy`,
  `PYTHONPATH=src uv run lint-imports` — чисто.
- Живий smoke `PYTHONPATH=src uv run python scripts/live_answer_trace.py`: локальний стенд (local storage, справжній
  Vertex `gemini-4-argon` `eu`, `THINKHOW_TRACE=true`, справжній OTLP-експортер з `AuthorizedSession`) відповідає на
  одну репліку нової теми, перехоплюючи stdout стенду (рядки `llm_call`), → читає trace з Cloud Trace API v1 → exit 0,
  коли:
  (a) у trace є `reply`, `route`, `lead` і ≥ 2 `llm` з `thinkhow.kind`; батьки: `route` і `lead` — діти `reply`, кожен
      `llm` — дитина `route` або `lead`;
  (b) корінь має `thinkhow.topic_id` = тема стенду, `thinkhow.routing` = `users/<uid>/<topic>/routing.json` і
      `thinkhow.turn` = 1; span `route` має `thinkhow.decision.kind`, `thinkhow.decision.card_id`,
      `thinkhow.decision.candidates`, кожен рівний рішенню в `routing.json` стенду за правилом P1b: `turn` — рядок «1»;
      `candidates` — `json.loads(label)` дорівнює впорядкованому списку `card_id` кандидатів з `routing.json`; `kind`,
      `card_id` — рядки, рівні полям рішення; поле `null` або порожній `candidates` у `routing.json` вимагає, щоб label
      не було; label, що не
      розбирається за правилом, — exit 1, не пропуск;
  (c) рішення роутера в `routing.json` стенду має `trace_id` = id trace;
  (d) кожен перехоплений рядок `llm_call` має `trace_id` = id trace і `logging.googleapis.com/trace` =
      `projects/pocket-lawyer-431614/traces/<id>`.
  Репліка стенду — ситуація, на якій роутер одразу обирає картку (`choose`): ситуація `it-1` з
  `tests/fixtures/routing/cases.yaml` — одна репліка без `history`, очікувано `issue-tree` (128/128 першими в задачі
  315), щоб `lead` був; текст ситуації — у записі прогону. Якщо живий роутер на цьому прогоні не обрав картку (`offer`/`ask`), smoke
  виходить з кодом 4 і «router did not choose; rerun» — це не дефект tracing. Запис —
  `.engine/artifacts/answer-trace-live/<час>.md`. Числа тут (до 60 с очікування появи trace, ≥ 2 `llm`,
  `turn` = 1) — бюджет очікування стенду й значення, що випливають із дизайну, не поріг продукту. Smoke чекає ролей P2
  (Сонько); поки їх немає, він виходить з кодом 2 і повідомленням `PERMISSION_DENIED`, а slice не закривається.
- **Серверна перевірка (AC2 feature-а) — не умова закриття slice-а, і ось чому й хто її робить.** Код потрапляє на
  Cloud Run лише через `scripts/auto_deploy.py`, а той бере тільки commit «board: <задача> → done», у якого
  `tasks/doing/` порожня (`auto_deploy.py:5-6`) — тобто після закриття задачі 316; викласти проміжний commit в обхід
  цього правила задача не може. Відповідь на сервері дає лише людина (IAP, `THINKHOW_OWNER_EMAIL`). Тому:
  1. `scripts/live_answer_trace.py --server [--since <час розгортання>]` — знаходить у Cloud Logging перший рядок
     `llm_call` сервісу `thinkhow` з `trace_id` після розгортання, читає trace і `routing.json` з bucket і перевіряє
     (a)-батьківство, (b) і, якщо на тій репліці роутер вирішував, (c); exit 0 / 1 / 3 («ще немає живої відповіді
     після розгортання»). Сам скрипт — частина цього slice-а; його розбір відповіді Cloud Logging і Cloud Trace
     перевірено тестом на записаних відповідях (без мережі).
  2. Задача 316 перед закриттям кладе на дошку пункт `board.py open-item --to proposed` «Серверна перевірка trace
     (316)» з тригером «перший `board: 316-… → done`, розгорнутий `auto_deploy.py` (рядок `deployed` у
     `~/.local/state/thinkhow-deploy/journal.log`), і перша відповідь власника після нього» і командою з п. 1; той
     самий тригер і команда — у звіті задачі й у рядку AC2 feature-артефакту як «очікує». Пропозиція з `proposed/`
     сама не береться: звіт каже прямо, що серверний доказ чекає на першу відповідь власника після розгортання і на
     того, хто запустить команду (власник переносить пункт у `todo/` або сесія Thinkhow запускає її).
  3. Якщо до коміту «→ done» в цій же сесії `--server` ще неможливий — звіт каже це прямо (AC2: код і перевірка
     готові, серверного доказу ще немає), не «зроблено».

## Deferred to later slices
Дім кожного пункту — розділ «Deferred» feature-артефакту `.engine/architecture/feature/eval-tracing.md` (крок
закриття feature-а переносить туди ці рядки; пізнішого slice-а, що їх бере, у DAG немає) і, для AC2, пункт `proposed/`.
- **Серверний доказ AC2** → пункт `proposed/` «Серверна перевірка trace (316)» (Exit criterion, «Серверна
  перевірка»); trigger: рядок `deployed` у `~/.local/state/thinkhow-deploy/journal.log` для commit-а «316 → done» і
  перша відповідь власника після нього.
- **Приєднання до trace запиту Cloud Run (`traceparent`)** — why later: корінь `reply` уже охоплює весь хід відповіді
  в нашому процесі; час балансувальника й IAP поза нашим процесом. Ціна для того, хто прийде: зміниться семантика
  `root()` (корінь матиме батька), запечатану перевірку Seam 1 «корінь `reply` без батька» треба буде замінити
  (supersede), а `trace_id`, уже записані в `routing.json`, лишаться id власних коренів — старі й нові id різні за
  родом. Revisit trigger: власник чи задача повідомляє про повільну відповідь, а тривалість span-а `reply` цієї
  відповіді не пояснює затримку.
- **Trace доставки глибокого дослідження (`deliver_research`) і Job навчання** — why later: доставка пише хід моделі
  в `conversation.md` (`topics.py:364`), але без виклику моделі й без рішення роутера — її trace мав би один span
  `collect`, а саме дослідження йде в Google поза нашим процесом; Job навчання не відповідає в розмові. Ціна для того,
  хто прийде: доставлений хід не має зв'язку `trace_id` з `conversation.md` чи `research.json` — його шукають за
  `research_id` у лозі. Revisit trigger: зламана доставка (`DeepBroken`), причину якої не видно з рядків логу.

## Open items requiring human decision (if any)
- немає (права — технічний крок Сонька за словами задачі).

## Critic notes (non-blocking)
- Phase 2, round 1: відповідь critic-а записано в `critic_rounds.py` у формі, яку скрипт не розібрав (маршрут `pass`
  без заперечень), хоча critic дав CRITIC_REVISE з трьома BLOCKING (llm-span поза відповіддю; flush лише після
  `Answered`; хибне WHY у Q3). Усі три виправлено в контракті (`root`/`span` лише дитина; flush у `finally`; Q3
  переписано), і їх перевірили critic-и наступних фаз і cold-reader, що читав увесь контракт.
- Cold-reader (PASS) дав 5 NOTE; N1–N4 внесено після його PASS як уточнення без зміни рішень: ролі видано (P2), формат
  `spanId` (16 hex), `reset()` закриває старий провайдер з межею, `configure` без ADC — no-op з рядком логу. N5 — для
  закриття feature-а: AC2 лишається «очікує», не «зроблено».
- R3.2 (phase 3): тест 4b дає `flush` малу межу і відпускає фейковий експортер через `Event` у teardown.
