# QA Acceptance Report — EXPIM Prototype (Wave 2)

- **Дата проверки:** 2026-12-22
- **Проверяющий:** суб-агент `qa-verification`
- **Окружение:** Windows / PowerShell, Docker Compose (`db` localhost:5433, `api` localhost:8000, `web` localhost:8080), Python venv `.\.venv\Scripts\python.exe`, Node/Vite для `frontend/`.
- **Зона изменений:** только `tests/e2e/test_acceptance.py` и `docs/qa-report.md`. Исходный код, конфигурация, миграции, контракты и `raw_tz` не изменялись.
- **Общий вердикт:** **PASS WITH ISSUES** (функциональные критерии и контракт выполнены; найдены только LOW-замечания по эксплуатации и гигиене документации).

---

## 1. Автоматические тесты

Команда:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Результат: **24 passed in 51.02s**, пропущенных/упавших/зависших тестов нет.

Детализация прогона (`--override-ini addopts="" -ra`):

| Набор | Тестов | Результат |
|---|---:|---|
| `tests/analytics/test_product_detail.py` | 2 | passed |
| `tests/analytics/test_products_list_and_dates.py` | 2 | passed |
| `tests/analytics/test_products_metrics.py` | 6 | passed |
| `tests/e2e/test_acceptance.py` (добавлен в рамках QA) | 2 | passed |
| `tests/ingestion/test_api.py` | 4 | passed |
| `tests/ingestion/test_sync_service.py` | 6 | passed |
| `tests/integration/test_flow.py` | 1 | passed |
| `tests/test_health.py` | 1 | passed |

Добавленный приёмочный тест `tests/e2e/test_acceptance.py` проверяет через `api_client`/`db_session`:
- контрактные поля и типы `POST /api/v1/integrations/sync`, `GET /api/v1/sync-runs`, `GET /api/v1/products`, `GET /api/v1/analytics/products`, `GET /api/v1/analytics/products/{id}`;
- идемпотентность повторного sync с тем же `as_of` (число товаров, аналитических строк и сами метрики не меняются);
- бизнес-инварианты по всем 12 товарам: `net_revenue = gross - returns`, `contribution_profit = net_revenue - cogs - fees`, `units_sold_net = units_sold_gross - units_returned`, формулы `margin_pct`, `return_rate_pct`, `turnover_days`;
- сумму `fee_breakdown` = `summary.marketplace_fees_minor`, отсутствие категории `payout` в `fee_breakdown`;
- независимую сверку с БД: payout-операции имеют `affects_pnl=false` и `listing_id IS NULL`, а сумма комиссий API совпадает с суммой только P&L-операций с привязкой к листингу; дополнительно проверяется, что payout с привязкой к листингу (синтетическая строка в тесте) не меняет расходы товара;
- наличие убыточного товара (`contribution_profit_minor < 0`, `margin_pct < 0`) и товара с высоким return rate;
- коды ошибок `400` (`{"detail": "date_from must be <= date_to"}`) и `404` (`{"detail": "Product not found"}`).

---

## 2. Сборка фронтенда

Команды (в `frontend/`):

```powershell
npm run typecheck
npm run build
```

Результат: **успешно, без ошибок**.
- `tsc --noEmit` — без ошибок.
- `vite build` — `459 modules transformed`, собраны `dist/index.html`, `dist/assets/index-BYI3Huke.css` (19.12 kB), `dist/assets/index-B9sL71zN.js` (174.78 kB), `dist/assets/ProductDetail-D20PSDRt.js` (438.92 kB).

---

## 3. Запущенный стек, smoke и прокси

### `docker compose ps`

| Сервис | State | Health |
|---|---|---|
| `db` | running | healthy |
| `api` | running | **healthcheck отсутствует** (см. дефект QA-01) |
| `web` | running | healthy |

### HTTP-проверки

- `GET http://localhost:8000/healthz` → `200 {"status":"ok"}`.
- `GET http://localhost:8000/docs` и `/openapi.json` → `200`.
- `GET http://localhost:8080/` → `200 text/html`, `index.html` отдаётся Nginx, кодировка UTF-8, title `EXPIM · Аналитика эффективности товаров`; совпадает с локальной production-сборкой `frontend/dist/index.html`.
- `GET http://localhost:8080/api/v1/analytics/products?limit=1` → `200`, JSON от API через Nginx proxy.
- `GET http://localhost:8080/api/v1/products` → `200`, `total: 12`; `GET /api/v1/sync-runs?limit=1` через proxy → `200`.
- Ассеты через Nginx:
  - `/assets/index-B9sL71zN.js` → `200 application/javascript`, `Cache-Control: max-age=31536000, public, immutable`, совпадает с локальным `dist`;
  - `/assets/index-BYI3Huke.css` → `200 text/css`, `Cache-Control: max-age=31536000, public, immutable`, совпадает с локальным `dist`;
  - `/favicon.svg` → `200 image/svg+xml`.
- SPA fallback: `GET /some/route` → `200` (отдаётся `index.html`).

### Smoke-проверка

Команда:

```powershell
.\.venv\Scripts\python.exe scripts\smoke.py --as-of 2026-12-22
```

Результат: **SMOKE OK**.
- `POST /api/v1/integrations/sync` → `200`, оба маркетплейса `completed`, все ключи `stats` присутствуют и целочисленны;
- `/products` → `total: 12`; `/analytics/products` → `12` товаров, `total: 12`;
- detail top-товара: `daily=15`, `by_marketplace=2`, `fee_breakdown=6`;
- `/sync-runs` → `200`; повторный sync → `200`, `analytics total before/after: 12 12`.

---

## 4. Проверка контракта API (живые ответы)

Сверка с `docs/contracts/api.md`:

- **`POST /api/v1/integrations/sync`**: `200`, поля `status`, `as_of`, `runs`; в каждом run — `sync_run_id`, `account_id`, `marketplace`, `status`, `stats`, `error_text`; все 10 ключей `stats` — положительные `int`; `error_text: null`; пустое тело и `{}` принимаются; `marketplace=ozon` синхронизирует только Ozon; невалидный `marketplace`/`as_of` → `422`; повторный sync с тем же `as_of` не создаёт дублей доменных строк.
- **`GET /api/v1/sync-runs`**: `200`, `items` + `total`; элементы содержат `id`, `account_id`, `account_name`, `marketplace`, `status`, `started_at`, `finished_at`, `error_text`, `stats`; timestamps ISO-8601 UTC (с `Z`), порядок `started_at DESC`; `limit > 100` → `422`.
- **`GET /api/v1/products`**: `200`, `items` + `total` (`total: 12`); поля товара `id`, `internal_sku`, `name`, `brand`, `category`, `status`, `listings`; поля листинга `id`, `account_id`, `marketplace`, `external_sku`, `status`; пагинация `limit/offset` корректна (страницы не пересекаются); `limit=501` → `422`.
- **`GET /api/v1/analytics/products`**: `200`, `period`, `currency: "RUB"`, `items`, `total`; все 19 полей элемента присутствуют; денежные поля — целые minor units, проценты — числа, `turnover_days` — число/null; значения по умолчанию периода `2026-11-23..2026-12-22`; пагинация `limit=5&offset=5` сохраняет `total: 12`; сортировки `desc/asc` по всем 7 разрешённым полям корректны, `null` в `turnover_days` всегда в конце; фильтры `marketplace=ozon|wb` и `account_id` работают; невалидные `sort`, `marketplace`, `account_id`, `limit=0`, `limit=501`, `offset=-1` → `422`.
- **`GET /api/v1/analytics/products/{id}`**: `200`, `product`, `period`, `currency`, `summary`, `by_marketplace`, `daily`, `fee_breakdown`; `summary` совпадает с элементом списка по всем метрикам; `by_marketplace` содержит поля контракта и формулы по каждому аккаунту; `daily` отсортирован по возрастанию дат, без дублей, формулы по дням выполнены; `fee_breakdown` содержит `category` и `amount_minor`; невалидный UUID → `422`.
- **Ошибки:** `date_from > date_to` для списка и детализации → `400 {"detail": "date_from must be <= date_to"}`; неизвестный `product_id` → `404 {"detail": "Product not found"}`; FastAPI validation → `422`.

---

## 5. Бизнес-инварианты на живых данных

Проверено на dev-БД `expim` (порт 5433) и живом API за период `2026-11-23..2026-12-22`:

- **Инварианты по всем 12 товарам:** нарушений нет:
  - `net_revenue_minor = gross_revenue_minor - returns_minor`;
  - `contribution_profit_minor = net_revenue_minor - cogs_minor - marketplace_fees_minor`;
  - `units_sold_net = units_sold_gross - units_returned`;
  - `margin_pct`, `return_rate_pct`, `turnover_days` соответствуют определениям контракта.
- **`fee_breakdown`:** сумма `fee_breakdown` равна `summary.marketplace_fees_minor` у всех 12 товаров; независимая SQL-сверка по `finance_operations` (`affects_pnl = true`, `category <> 'payout'`, `listing_id IS NOT NULL`) совпала с API по каждому товару.
- **Payout:** в БД 6 payout-операций на сумму `4 000 000` коп. (`-sum = 4 000 000`), все с `affects_pnl = false` и `listing_id IS NULL`; в `fee_breakdown` категория `payout` отсутствует; API-сумма расходов равна сумме без payout. Синтетический payout с привязкой к листингу в e2e-тесте также не попал в расходы.
- **Идемпотентность:** повторный sync с тем же `as_of` не изменил число товаров (12), листингов (16), аналитических строк (12) и сами метрики; доменные таблицы не получили дублей.
- **Аномалии датасета:**
  - убыточный товар: `SKU-012`, `Contribution profit = -73 237` коп., `margin_pct = -53.42`;
  - высокий return rate: `SKU-003` — 43.48%, `SKU-010` — 40.0%, `SKU-011` — 40.0%, `SKU-009` — 25.0%;
  - товары с `turnover_days = null` в текущем датасете отсутствуют (все 12 имеют продажи net > 0), логика `null` проверена в существующих unit-тестах.

**Наблюдение (не дефект по контракту):** сумма `daily[].cogs_minor` по дням может отличаться от `summary.cogs_minor` на 1–3 копейки (и, соответственно, сумма `daily[].contribution_profit_minor` — от `summary`) у 7 из 12 товаров из-за независимого округления дневного COGS. Контракт явно определяет расчёт COGS по дням на дневных net-единицах с тем же average cost, поэтому расхождение ожидаемо; при желании можно добавить согласование последнего дня/округления в аналитике.

---

## 6. Дашборд / production-сборка

- В `frontend/.env.development` `VITE_USE_MOCKS=true` (только dev), в production-сборке переменная не задана → `USE_MOCKS = false`, клиент обращается к `/api/v1`.
- В собранном `dist/assets/index-B9sL71zN.js`:
  - присутствует строка `/api/v1`;
  - отсутствуют `VITE_USE_MOCKS`, мок-идентификаторы (`11111111-1111-4111-8111-111111111101`) и мок-функции (tree-shaken);
  - нет `lorem`, `TODO`, `FIXME`.
- Nginx корректно отдаёт `index.html`, JS/CSS-ассеты и проксирует `/api/` на API.
- UI-исходники (`frontend/src`) не содержат TODO/FIXME/lorem ipsum; встречающиеся `placeholder-box` — это CSS-класс для пустых состояний («Нет данных…»), а не заглушки контента.

---

## 7. Документация и гигиена

- Команды из `README.md` и `AGENTS.md` соответствуют фактическому окружению:
  - команды из `frontend/README.md` (`npm run typecheck`, `npm run build`) совпадают с `frontend/package.json` и проверены;
  - `.\.venv\Scripts\python.exe -m pytest -q` — работает (24 passed);
  - `.\.venv\Scripts\python.exe scripts\smoke.py` — работает;
  - стек поднят на портах `8080/8000/5433`, API docs на `/docs`.
  - `docker compose run --rm api pytest` не запускался: образ API собран до добавления `tests/e2e`, пересборка контейнеров в рамках QA запрещена; локальный `pytest` и контракт контейнера проверены.
- `raw_tz` не изменялся (SHA-256 `9DD6682712C34226E131CF8D8DD8F9BEA79DDD10C48DAF84E2B25F2EB0FBEA61`, 1994 байт, 23 строки); в репозитории нет коммитов, поэтому сравнение возможно только по текущему содержимому/неизменности в ходе QA.
- `TODO`/`FIXME`/`XXX`/`HACK`/`lorem` в `app/`, `frontend/src`, `tests/`, `scripts/`, `docs/requests`, `README.md`, `AGENTS.md` не найдены.
- `docs/requests/*` не содержат нерешённых блокеров. Оба запроса фактически уже выполнены в shared-файлах (`tzdata>=2024.1` в `requirements.txt`, оба loop-scope параметра в `pyproject.toml`), но сами файлы запросов не помечены как resolved — см. QA-02.

---

## 8. Найденные дефекты и замечания

### QA-01 (LOW) — У сервиса `api` отсутствует healthcheck в Docker Compose

- **Владелец (предположительно):** orchestrator (`docker-compose.yml` / `Dockerfile` — frozen shared files).
- **Шаги воспроизведения:**
  1. `docker compose ps`
  2. `docker inspect --format "{{.State.Health.Status}}" expim_qualify-api-1` (или аналогичный формат)
- **Ожидаемое:** все три сервиса (`db`, `api`, `web`) отображаются как `Up`/`healthy` (healthcheck для API, например `GET /healthz`).
- **Фактическое:** `db` — healthy, `web` — healthy, `api` — `running`, health status `none` (в `Dockerfile` API и `docker-compose.yml` healthcheck не задан). Функционально API здоров (`/healthz` → 200), но оркестратор/Docker не может автоматически контролировать его готовность.
- **Влияние:** только эксплуатационная наблюдаемость/оркестрация; на функциональность и приёмку API не влияет.

### QA-02 (LOW/гигиена) — `docs/requests/*` не актуализированы после выполнения запросов

- **Владелец (предположительно):** orchestrator / авторы запросов (`docs/requests/analytics-api.md`, `docs/requests/ingestion-mocks.md`).
- **Шаги воспроизведения:**
  1. Открыть `docs/requests/analytics-api.md` и `docs/requests/ingestion-mocks.md`.
  2. Сравнить с `requirements.txt` (строка `tzdata>=2024.1` присутствует) и `pyproject.toml` (`asyncio_default_test_loop_scope = "session"` присутствует).
- **Ожидаемое:** выполненные запросы помечены как resolved/закрыты, либо файлы перенесены в архив.
- **Фактическое:** оба файла по-прежнему описывают «Required change» как актуальное требование, хотя изменения уже внесены; блокеров нет (`Blocks: No`).
- **Влияние:** риск путаницы для следующих агентов; на работу прототипа не влияет.

---

## 9. Итог

| Критерий | Статус |
|---|---|
| Автотесты (`pytest -q`) | PASS — 24 passed, 0 skipped |
| Сборка фронтенда (`typecheck`, `build`) | PASS |
| Запущенный API / Nginx proxy / статика | PASS (замечание QA-01 по healthcheck API) |
| Smoke (`scripts/smoke.py`) | PASS |
| Контракт API (поля, типы, сортировка, пагинация, ошибки) | PASS |
| Бизнес-инварианты, payout exclusion, убыточный/возвратный товары | PASS |
| Production-сборка без моков | PASS |
| Документация и гигиена | PASS WITH LOW ISSUES (QA-02) |
| E2E-тест добавлен и проходит | PASS (`tests/e2e/test_acceptance.py`, 2 теста) |

**Вердикт: PASS WITH ISSUES** — прототип функционально готов к демонстрации и приёмке; открытые замечания имеют низкую критичность и не блокируют работу.
