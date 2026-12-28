# Development

## Checks

```bash
uv run ruff check --fix . && uv run ruff format . && uv run ty check
uv run pytest
cd frontend && npm run build      # type-check and build
```

The backend tests use in-memory SQLite and sign in with a real session cookie (`tests/conftest.py`).

## End-to-end tests

Local only, not in CI. Playwright starts its own backend, on a throwaway `places-e2e.db` and `photos-e2e/` with the dev
login enabled, and serves a fresh production build. It uses ports 8010 and 5183, so it neither needs nor touches your dev
servers. Every test runs at desktop and at phone size. The map tiles are blocked and the address lookup is unreachable,
so no test depends on the internet.

```bash
cd frontend
npx playwright install chromium   # first time only
npm run test:e2e
```

If the map stays empty in a headless browser of your own, unset `DISPLAY` and `WAYLAND_DISPLAY`. In a dev container they
point to the desktop's display, on which Chromium finds no WebGL. The Playwright config already does this.

## Try the MCP server

Create a token under Settings and point a client at the backend itself, because Vite doesn't proxy this path:

```bash
claude mcp add --transport http places http://localhost:8000/mcp --header "Authorization: Bearer <token>"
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

## Helm chart

Needs `helm`, which the dev container doesn't have. CI runs the same and checks the result against the Kubernetes schemas:

```bash
helm dependency build charts/places
helm lint --strict charts/places --values charts/places/ci/full-values.yaml
helm template places charts/places --values charts/places/ci/full-values.yaml
```

release-please sets the version of the chart. A new setting of the app needs no change here, unless every installation
has to set it.
