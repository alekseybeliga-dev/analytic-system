# Requests from ingestion-mocks

> STATUS: RESOLVED in orchestrator O2 (`pyproject.toml` now sets both fixture and test loop scope to `session`).

## 1. pytest-asyncio loop scope in shared config (non-blocking)

**Target:** `pyproject.toml` (`[tool.pytest.ini_options]`) — frozen shared area.

**Problem:** With `pytest-asyncio 1.5.0` and current config
`asyncio_default_fixture_loop_scope = "session"` (without
`asyncio_default_test_loop_scope`), test functions run in a function-scoped event
loop while async fixture teardown (`db_session`, `api_client`) runs in the
session-scoped loop. Any test that opens a DB connection through `db_session`
and then reaches fixture teardown can fail with
`RuntimeError: Event loop is closed` on `await session.rollback()` in
`tests/conftest.py`, because asyncpg connections are bound to the test loop.

**Required change:** align test loop scope with the fixture loop scope:

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "session"
asyncio_default_test_loop_scope = "session"
```

**Workaround currently used in `tests/ingestion`:** each DB-touching test calls
`await db_session.close()` before returning, so fixture teardown has nothing to
roll back on a foreign loop.

**Blocking:** no.
