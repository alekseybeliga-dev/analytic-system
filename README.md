# EXPIM · Прототип аналитики эффективности товаров

Прототип модуля **«Аналитика эффективности товаров»** внутренней системы управленческой аналитики для продавца на Ozon и Wildberries.

Модуль отвечает на вопросы: какие товары зарабатывают, какие убыточны, какую долю выручки съедают возвраты и комиссии маркетплейсов, где заморожены деньги в остатках.

## Инструкция по развёртыванию (Windows 11 / PowerShell)

Проверено на текущей ОС: **Windows 11 Pro, PowerShell 5.1, Docker Desktop 29.10.1 / Docker Compose v5.8.1**.

### Требования

- Windows 10/11 x64 и PowerShell 5.1+.
- Запущенный **Docker Desktop for Windows** с Linux-контейнерами. Проверка:
  ```powershell
  docker info
  docker compose version
  ```
  `docker info` должен показать сведения о сервере без ошибки подключения к Docker API.
- Свободные порты на хосте: **8080** (дашборд), **8000** (API), **5433** (PostgreSQL).
- Node.js, Python и Git для запуска через Docker **не требуются** — они нужны только для локальной разработки.

### 1. Перейти в каталог проекта

```powershell
cd D:\Work\expim_qualify
```

### 2. Проверить, что Docker Desktop запущен

```powershell
docker info
docker compose version
```

Если `docker info` возвращает ошибку подключения к Docker API — запустите Docker Desktop, дождитесь сообщения о готовности движка и повторите команду.

### 3. Проверить занятость портов (рекомендуется)

```powershell
Get-NetTCPConnection -State Listen -LocalPort 8000,8080,5433 -ErrorAction SilentlyContinue
```

Пустой вывод означает, что порты свободны. Если порт занят, остановите конфликтующий процесс либо измените левую часть соответствующего проброса `ports` в `docker-compose.yml` (например, `8080:80` → `8081:80`). Порт `5433` используется прототипом, чтобы не конфликтовать с часто занятым `5432`.

### 4. Собрать и запустить стек

```powershell
docker compose up -d --build --wait
docker compose ps
```

Первая сборка занимает несколько минут. Команда `--wait` дожидается готовности сервисов. Ожидаемый результат `docker compose ps` — три сервиса в состоянии `Up ... (healthy)`:
- `db` — PostgreSQL 16;
- `api` — FastAPI; при старте автоматически выполняет `alembic upgrade head` и идемпотентный `python -m app.cli sync-mock` (мок-данные Ozon/WB за последние 45 дней);
- `web` — Nginx с production-сборкой дашборда и проксированием `/api/` на `api:8000`.

Повторный запуск безопасен: миграции и мок-синхронизация идемпотентны и не создают дублей.

### 5. Проверить работоспособность

```powershell
# 1) healthcheck API (должно вывести ok)
(Invoke-RestMethod http://localhost:8000/healthz).status

# 2) аналитика доступна и содержит 12 демо-товаров
(Invoke-RestMethod http://localhost:8000/api/v1/analytics/products).total

# 3) дашборд отдаётся Nginx
(Invoke-WebRequest http://localhost:8080/ -UseBasicParsing).StatusCode

# 4) API доступно через прокси дашборда
(Invoke-RestMethod http://localhost:8080/api/v1/products).total

# 5) открыть дашборд и Swagger UI в браузере
Start-Process http://localhost:8080
Start-Process http://localhost:8000/docs
```

Ожидаемые результаты по порядку: `ok`, `12`, `200`, `12`, затем открываются дашборд и документация API.

Дополнительно можно запустить black-box smoke-проверку (нужен локальный Python-venv из раздела «Локальная разработка»):

```powershell
.\.venv\Scripts\python.exe scripts\smoke.py
```

### 6. Полезные команды

```powershell
# логи
docker compose logs -f api
docker compose logs -f web

# остановить и удалить контейнеры (данные БД сохраняются в volume)
docker compose down

# снова запустить без пересборки
docker compose up -d --wait

# полный сброс: удалить контейнеры И данные БД, затем пересоздать с мок-данными
docker compose down -v
docker compose up -d --build --wait
```

### 7. Диагностика

| Проблема | Решение |
|---|---|
| `docker info` не подключается к Docker API | Запустить Docker Desktop и дождаться готовности движка; убедиться, что используются Linux-контейнеры |
| `Bind for 0.0.0.0:... failed: port is already allocated` | Освободить порт 8000/8080/5433 или изменить host-порт в `docker-compose.yml`, затем повторить `docker compose up -d --build --wait` |
| `api` не стал `healthy` | Посмотреть `docker compose logs api` — чаще всего это ошибка миграции или занятость порта |
| Дашборд открылся, но нет данных | Выполнить `docker compose logs api` (синхронизация при старте) или `Invoke-RestMethod -Method Post http://localhost:8000/api/v1/integrations/sync -ContentType 'application/json' -Body '{}'` |
| Нужно начать с чистых данных | `docker compose down -v; docker compose up -d --build --wait` |

### Адреса после запуска

- Дашборд: http://localhost:8080
- Swagger UI: http://localhost:8000/docs
- Healthcheck: http://localhost:8000/healthz
- PostgreSQL для подключения с хоста: `localhost:5433`, БД `expim`, пользователь/пароль `expim` / `expim`

---

## Локальная разработка и тесты (необязательно, без Docker для API/UI)

### Backend вручную

```powershell
# однократная подготовка окружения
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# поднять только PostgreSQL
docker compose up -d db --wait

# миграции и мок-данные
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.cli sync-mock --as-of 2026-12-22

# запустить API
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Frontend для разработки

```powershell
cd frontend
npm install
npm run dev   # http://localhost:5173; в dev по умолчанию включены локальные моки

# работа с реальным backend (Vite проксирует /api на http://localhost:8000):
$env:VITE_USE_MOCKS='false'; npm run dev
```

Production-сборка (`npm run build`) всегда обращается к реальному `/api/v1`; моки в `src/mock/` используются только при `VITE_USE_MOCKS=true`.

### Тесты

```powershell
# локально (нужен PostgreSQL на localhost:5433)
.\.venv\Scripts\python.exe -m pytest -q

# внутри контейнера API (БД проверяется через сервис db)
docker compose run --rm api python -m pytest -q
```

Тесты используют отдельную БД `expim_test` и фикстуры из `tests/conftest.py`; два прогона pytest одновременно запускать нельзя (они очищают общую тестовую БД).

## Выбор модуля

Реализован модуль **«Аналитика эффективности товаров»** как вертикальный срез через продажи, закупочную себестоимость, комиссии/логистику маркетплейсов, возвраты и остатки.

Почему он приоритетен:
- закрывает главный управленческий вопрос — прибыльность SKU и эффективность ассортимента;
- объединяет данные будущих модулей (продажи, закупки, склад, финансы) и задаёт единый контур данных;
- даёт основу для автоматизации (алерты по остаткам/марже) и ИИ-ассистентов;
- остальные модули зависят от стабильного потока продаж и себестоимости, поэтому строятся следующими этапами.

## Архитектура

Модульный монолит FastAPI + PostgreSQL, отдельный SPA-дашборд, контракт API как источник истины.

```text
React SPA (TS/Vite) ──/api/v1──▶ Nginx ──▶ FastAPI (модульный монолит)
                                             ├── /api/v1/integrations/sync
                                             ├── /api/v1/sync-runs
                                             ├── /api/v1/products
                                             └── /api/v1/analytics/products[/{id}]
                                                        │ SQLAlchemy async
                                                        ▼
                                                  PostgreSQL 16
                                                  ├── raw_marketplace_events (JSONB)
                                                  ├── доменные таблицы
                                                  └── SQL-агрегации аналитики
```

Поток загрузки:

```text
MockOzonAdapter / MockWbAdapter
  → raw_marketplace_events (payload JSONB, checksum, processed_at)
  → нормализация и idempotent upsert в доменные таблицы
  → аналитические SQL-запросы
  → REST API → дашборд
```

### Стек и обоснование

| Слой | Технология | Почему |
|---|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 async, Alembic | Быстрый вертикальный срез, строгие контракты/OpenAPI, сильная экосистема для будущих интеграций, аналитики и AI-модулей |
| БД | PostgreSQL 16 | Транзакции, ограничения целостности, JSONB для сырого слоя, SQL-агрегации/оконные функции; партиционирование и реплики — путь роста |
| Frontend | React, TypeScript, Vite, Recharts | Независимый SPA-интерфейс, быстрая сборка, графики |
| Инфраструктура | Docker Compose | Воспроизводимый запуск, базовая инфраструктура для API/БД/веба |
| Тесты | pytest, pytest-asyncio, httpx | Проверка формул, API и идемпотентности загрузки |

Путь масштабирования: stateless API за балансировщиком; PgBouncer, индексы и партиционирование высоконагруженных таблиц; материализованные представления/инкрементальные витрины; фоновые воркеры и Redis для синхронизации и кэша; ClickHouse для тяжёлой аналитики при росте объёмов; вынесение горячих интеграций в отдельный сервис при необходимости. Микросервисы и очередь не добавлялись в 60-минутный прототип намеренно.

## Модель данных

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ MARKETPLACE_ACCOUNTS : owns
    ORGANIZATIONS ||--o{ PRODUCTS : owns
    MARKETPLACE_ACCOUNTS ||--o{ PRODUCT_LISTINGS : exposes
    PRODUCTS ||--o{ PRODUCT_LISTINGS : listed_as

    MARKETPLACE_ACCOUNTS ||--o{ RAW_MARKETPLACE_EVENTS : ingests
    MARKETPLACE_ACCOUNTS ||--o{ SYNC_RUNS : runs

    MARKETPLACE_ACCOUNTS ||--o{ SALES_ORDERS : receives
    SALES_ORDERS ||--o{ SALES_ORDER_ITEMS : contains
    PRODUCT_LISTINGS ||--o{ SALES_ORDER_ITEMS : sold_as
    SALES_ORDER_ITEMS ||--o{ SALES_RETURNS : returned_by

    MARKETPLACE_ACCOUNTS ||--o{ FINANCE_OPERATIONS : posts
    SALES_ORDERS ||--o{ FINANCE_OPERATIONS : attributed_to
    PRODUCT_LISTINGS ||--o{ FINANCE_OPERATIONS : attributed_to

    SUPPLIERS ||--o{ PURCHASE_RECEIPTS : supplies
    PURCHASE_RECEIPTS ||--o{ PURCHASE_RECEIPT_LINES : contains
    PRODUCTS ||--o{ PURCHASE_RECEIPT_LINES : purchased_as

    WAREHOUSES ||--o{ STOCK_SNAPSHOTS : stores
    PRODUCT_LISTINGS ||--o{ STOCK_SNAPSHOTS : stocked_as
```

Основные таблицы:
- `organizations`, `marketplace_accounts` — компания и аккаунты Ozon/WB;
- `products`, `product_listings` — единый мастер товара и привязка к листингам площадок;
- `raw_marketplace_events`, `sync_runs` — сырой слой с checksum и история синхронизаций;
- `sales_orders`, `sales_order_items`, `sales_returns` — продажи и возвраты;
- `finance_operations` — комиссии, логистика, эквайринг, реклама, хранение, штрафы, компенсации, выплаты (`affects_pnl = false`);
- `suppliers`, `purchase_receipts`, `purchase_receipt_lines` — закупочная себестоимость;
- `warehouses`, `stock_snapshots` — остатки на дату.

Деньги хранятся в минорных единицах (`BIGINT`, копейки) + `currency`. События датируются `business_date` в часовом поясе аккаунта (`Europe/Moscow`). Идемпотентность обеспечивается внешними ключами и checksum сырых событий.

## Метрики

- **Чистая выручка** = выручка по неотменённым заказам − возвраты.
- **COGS** = чистые проданные единицы × средневзвешенная закупочная стоимость (по `amount_base_minor` поступлений).
- **Переменные расходы маркетплейса** = комиссии, логистика, эквайринг, реклама, хранение, штрафы и т.п. (по `affects_pnl = true`, с привязкой к листингу; выплаты исключены).
- **Маржинальный вклад** = чистая выручка − COGS − переменные расходы.
- **Маржинальность** = маржинальный вклад / чистая выручка.
- **Return rate** = возвращённые единицы / проданные единицы.
- **Остаток** — последний снимок по каждому складу/листингу на дату окончания периода.
- **Оборачиваемость, дней** = остаток / (чистые продажи в день); `null` при отсутствии продаж.

Это маржинальный вклад до постоянных расходов, а не полная чистая прибыль.

## API

Контракт: [`docs/contracts/api.md`](docs/contracts/api.md). Интерактивная документация: `http://localhost:8000/docs`.

- `GET /healthz`
- `POST /api/v1/integrations/sync` — запуск мок-синхронизации (`marketplace`, `as_of` опционально)
- `GET /api/v1/sync-runs` — история синхронизаций
- `GET /api/v1/products` — каталог товаров и листингов
- `GET /api/v1/analytics/products` — таблица эффективности товаров с фильтрами и сортировкой
- `GET /api/v1/analytics/products/{product_id}` — детализация: динамика по дням, разрез по маркетплейсам, статьи расходов

Smoke-проверка запущенного API:

```bash
.\\.venv\\Scripts\\python.exe scripts/smoke.py
```

## Мок-данные

Детерминированный генератор для Ozon и Wildberries:
- 1 организация, 2 аккаунта, 12 товаров, 16 листингов;
- 45 дней заказов и позиций (часть отменённых), возвраты;
- финансовые операции: комиссии, логистика, эквайринг, реклама, хранение, штрафы, компенсации и выплаты;
- поступления от поставщиков и ежедневные остатки;
- минимум один убыточный товар и товар с высоким уровнем возвратов.

Дата привязки задаётся параметром `as_of` (по умолчанию текущая дата в `Europe/Moscow`). Данные за конкретный день стабильны, повторная синхронизация идемпотентна.

## Ограничения прототипа

- Нет авторизации/RBAC — один пользователь-аналитик.
- Нет реальных API Ozon/WB — только мок-адаптеры и сырой слой, готовый к замене адаптеров.
- Нет фоновых воркеров/очередей: синхронизация запускается вручную/из CLI.
- Расходы, не привязанные к листингу, не распределяются по товарам.
- Остатки — снимки на дату, без складского ledger движений.
- Расчёты — до постоянных расходов; полный P&L, cash flow и сверка выплат не входят в прототип.

## Roadmap развития

1. **Продажи на маркетплейсах** — реальные адаптеры Ozon/WB, курсорная синхронизация, ретраи/rate limiting.
2. **Закупки и поступления** — заказы поставщикам, landed cost, FIFO/средневзвешенная себестоимость, валюты.
3. **Складской и товарный учёт** — ledger движений, FBS/FBO, резервы, перемещения, списания.
4. **Финансовая и управленческая отчётность** — сверка выплат, P&L, cash flow, закрытие периода.
5. **Аналитика эффективности товаров (продуктовая версия)** — ABC/XYZ, промо, out-of-stock, прогноз, сценарии.
6. **Автоматизация бизнес-процессов** — правила, события/outbox, workflow, уведомления.
7. **ИИ-ассистенты и агенты** — семантический слой, tool-calling через API, RAG, права и аудит.

## Структура репозитория

```text
app/
  main.py                 FastAPI-приложение
  core/                   конфиг и подключение к БД
  models/                 SQLAlchemy-модели
  api/v1/                 REST-роутеры
  modules/analytics/      расчёты метрик
  modules/marketplaces/   адаптеры маркетплейсов
  integrations/           мок-интеграции
  schemas/                Pydantic-схемы
  cli.py                  CLI синхронизации
alembic/                  миграции
fixtures/                 мок-данные
frontend/                 React + TS дашборд
tests/                    тесты (analytics, ingestion, e2e)
docs/contracts/           контракт API и правила владения
scripts/smoke.py          smoke-проверка API
```
