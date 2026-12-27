# Development

## Checks

```bash
uv run ruff check --fix . && uv run ruff format . && uv run ty check
uv run pytest
cd frontend && npm run build      # type-check and build
```

The backend tests use in-memory SQLite and sign in with a real session cookie (`tests/conftest.py`).

## End-to-end tests

Local only, not in CI. Playwright starts its own backend, on a throwaway `places-e2e.db` with the dev login enabled, and
the Vite dev server. Ports 8000 and 5173 must be free: a server already running there is reused.

```bash
cd frontend
npx playwright install chromium   # first time only
npm run test:e2e
```

## Generated API client

`frontend/src/api/types.gen.ts` comes from the backend's OpenAPI schema. Regenerate it after changing routes or schemas:

```bash
SESSION_SECRET_KEY=$(openssl rand -hex 32) uv run python -c "import json; from places.main import app; open('openapi.json','w').write(json.dumps(app.openapi()))"
cd frontend && npm run generate-types
```

## Migrations

```bash
uv run alembic revision --autogenerate -m "..."
uv run alembic upgrade head
uv run alembic check              # models and migrations agree
```

SQLite can't alter columns in place, so `alembic/env.py` turns on batch mode. Alembic loads the app settings, so
`SESSION_SECRET_KEY` must be set.
