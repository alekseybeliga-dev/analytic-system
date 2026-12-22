# Wave 1 Ownership and Overlap Rules

Repository: `D:\Work\expim_qualify`.

## Frozen shared files (orchestrator only)

```text
docker-compose.yml
.env.example
requirements.txt
pyproject.toml
Dockerfile
alembic.ini
alembic/**
app/main.py
app/core/**
app/models/**
app/api/v1/router.py
tests/conftest.py
README.md
AGENTS.md
docs/contracts/**
```

Sub-agents must not edit these files. They may import from them.

## Ownership

### ingestion-mocks

```text
app/integrations/**
app/modules/marketplaces/**
app/cli.py
app/api/v1/integrations.py
app/api/v1/products.py
fixtures/mock_marketplaces/**
tests/ingestion/**
```

### analytics-api

```text
app/modules/analytics/**
app/schemas/analytics.py
app/api/v1/analytics.py
tests/analytics/**
```

### frontend-dashboard

```text
frontend/**
```

### qa-verification (Wave 2 only)

```text
tests/e2e/**
docs/qa-report.md
```

## Overlap protocol

1. If a sub-agent needs a change in a file it does not own, it must NOT edit that file.
2. It writes a request to `docs/requests/<agent-name>.md` (create the file if needed) containing:
   - target file/area;
   - required change and why;
   - proposed code/interface;
   - whether it blocks current work.
3. If not blocked, continue with a stub/mock/local implementation and mention the request in the final report.
4. If blocked, finish all unaffected work and return the report with the blocker.
5. Backend dependencies in root `requirements.txt` are requested via the orchestrator; frontend may add
   packages in `frontend/package.json` directly.
6. Schema changes/migrations are always done by the orchestrator. Sub-agents use the existing models as-is.
7. The API contract in `docs/contracts/api.md` is the source of truth. Do not change response/request
   shapes unilaterally; request a contract change via the request file.
8. Do not run global formatters over files outside your ownership. Do not revert changes outside your area.
9. Do not run git commit/push/branch operations.
10. Do not touch `raw_tz` or `AGENTS.md`.
11. Tests: root `tests/conftest.py` is owned by the orchestrator. Each agent can add files under its
    own `tests/<area>/` directory and use fixtures `test_engine`, `session_factory`, `db_session`,
    `api_client` from the root conftest.
12. If you see unexpected edits in your ownership area from another agent, do not overwrite blindly;
    note them in the final report.
