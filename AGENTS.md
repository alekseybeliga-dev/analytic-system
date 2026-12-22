# AGENTS.md

## Project
EXPIM prototype — product efficiency analytics for an Ozon/Wildberries seller.
Stack: Python 3.12 + FastAPI + SQLAlchemy 2 async + Alembic + PostgreSQL 16; React + TypeScript + Vite (Recharts); Docker Compose. Module boundaries are described in `README.md`; API contract is `docs/contracts/api.md`.

## Run / verify
- Full stack: `docker compose up --build` → dashboard http://localhost:8080, API http://localhost:8000/docs, PostgreSQL on host port **5433** (5432 is often occupied by a local DB).
- API container entrypoint runs `alembic upgrade head` and idempotent `python -m app.cli sync-mock` before Uvicorn.
- Host Python venv: `.\.venv\Scripts\python.exe` (deps from `requirements.txt`). Start DB first: `docker compose up -d db`.
- Migrate / seed / run API locally:
  `.\.venv\Scripts\python.exe -m alembic upgrade head`
  `.\.venv\Scripts\python.exe -m app.cli sync-mock --as-of 2026-12-22`
  `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000`
- Tests (PostgreSQL only, never SQLite): `.\.venv\Scripts\python.exe -m pytest -q`; in Docker: `docker compose run --rm api python -m pytest -q`.
  Tests TRUNCATE the shared `expim_test` database — do not run two pytest processes concurrently, and set a separate `TEST_DATABASE_URL` if parallel test runs are needed. `pytest-asyncio` uses session-scoped fixture+test loops (`pyproject.toml`); keep both loop-scope options.
- Frontend: `cd frontend; npm install; npm run typecheck; npm run build`; dev server `npm run dev`. **Dev defaults to mocks** (`VITE_USE_MOCKS=true` in `.env.development`); use `VITE_USE_MOCKS=false` (PowerShell: `$env:VITE_USE_MOCKS='false'; npm run dev`) to hit the real local API via Vite proxy. Production build uses real `/api/v1`.
- Smoke against a running stack: `.\.venv\Scripts\python.exe scripts\smoke.py` (sync + analytics + idempotency).

## Data / domain rules
- Amounts are integer minor units (kopecks, `BIGINT`) with `_minor` suffix; never use floats for money. Business dates use `business_date` in `Europe/Moscow`.
- `tzdata` is required on Windows for `ZoneInfo("Europe/Moscow")` — keep it in `requirements.txt`.
- `finance_operations.amount_minor` is signed (expenses negative, compensation positive). Payouts are `category='payout'`, `affects_pnl=false`, `listing_id=NULL` and must never enter margin/P&L. Product-attributable fees require `listing_id`.
- Analytics: `net_revenue = gross - returns`; `contribution_profit = net_revenue - cogs - marketplace_fees`; COGS uses weighted-average `amount_base_minor` from purchase receipt lines; returns are attributed via `listing_id` (fallback through order item). See `docs/contracts/api.md` for exact formulas, rounding, sorting, and response shapes.
- Marketplace sync is idempotent: raw payloads go through `raw_marketplace_events` (checksum uniqueness), normalization upserts by external IDs, purchase receipts by deterministic `document_no`. Mock data is deterministic per `marketplace + calendar date` and anchored by `as_of` (45-day window).
- Schema changes go through SQLAlchemy models + Alembic. `alembic/versions/0001_initial.py` uses `Base.metadata.create_all`; create a normal explicit migration for any follow-up schema change.
- `docs/contracts/api.md` is the source of truth for backend/frontend/tests. If a response shape changes, update backend, frontend types/client, and tests together.
- Keep `raw_tz` unchanged (assignment source of truth).
