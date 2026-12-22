# EXPIM · Frontend (аналитический дашборд)

SPA на React + TypeScript + Vite для модуля «Аналитика эффективности товаров»
(Ozon и Wildberries). Контракт API — `../docs/contracts/api.md`.

## Команды

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 (Vite proxy /api -> http://localhost:8000)
npm run build      # tsc --noEmit + vite build -> dist/
npm run preview    # локальный предпросмотр production-сборки
npm run typecheck  # только проверка типов
```

## Переменные окружения

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `/api/v1` | Базовый URL API |
| `VITE_USE_MOCKS` | `false` (prod) / `true` (dev, `.env.development`) | Локальные детерминированные моки из `src/mock/` |

Production-сборка по умолчанию обращается к реальному `/api/v1`. Чтобы в dev
работать с настоящим backend: `VITE_USE_MOCKS=false npm run dev` (PowerShell:
`$env:VITE_USE_MOCKS='false'; npm run dev`).

## Docker

`Dockerfile` — multi-stage: `node:24-alpine` собирает `dist/`, `nginx:alpine`
раздаёт статику и проксирует `/api/` на `http://api:8000` (конфиг — `nginx.conf`).
Сервис `web` описан в корневом `docker-compose.yml` (порт `8080:80`).

## Структура

- `src/api/` — типы контракта, HTTP-клиент, ошибки;
- `src/mock/` — локальные моки, повторяющие контракт (список, детализация, sync);
- `src/components/` — шапка, фильтры, KPI, таблица товаров, детализация с Recharts;
- `src/utils/` — форматирование (₽ из копеек, проценты, оборачиваемость) и даты (МСК);
- `src/App.tsx` — состояние фильтров/сортировки, загрузка, синхронизация, hash-роут `#/product/{id}`.
