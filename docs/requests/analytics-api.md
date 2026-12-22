# Requests from analytics-api

> STATUS: RESOLVED in orchestrator O2 (`tzdata>=2024.1` added to `requirements.txt`).

## 1. Add `tzdata` dependency to `requirements.txt` (non-blocking after local install)

- **Target file/area:** `requirements.txt` (frozen shared file).
- **Why:** On Windows the standard library has no IANA timezone database, so
  `ZoneInfo("Europe/Moscow")` raises `ZoneInfoNotFoundError`. `app/integrations/timeutils.py`
  (ingestion-mocks) uses `ZoneInfo("Europe/Moscow")` at import time, which breaks importing
  `app.main` and collecting/running all tests. `app/modules/analytics/service.py` has a fixed
  UTC+3 fallback, but the integration module does not.
- **Required change:** add `tzdata>=2024.1` (or equivalent) to `requirements.txt`.
- **Proposed code/interface:** `tzdata>=2024.1` in `requirements.txt`.
- **Blocks current work:** No — locally installed `tzdata` in `.venv` to run tests; repo
  manifest still needs the dependency so fresh environments work.
