# Places

A self-hosted places app: a FastAPI + SQLite backend that also serves the React UI, with sign-in through Zitadel (OIDC).
Sign-in and the app shell are in place; there are no place features yet.

## Quick start

Needs a uv that satisfies `required-version` in `pyproject.toml`, and Node 24. The dev container has both.

```bash
uv sync --group dev && uv tool run prek install
cp .env.example .env       # set SESSION_SECRET_KEY, and DEV_AUTH_BYPASS=true to sign in without Zitadel
uv run alembic upgrade head
uv run uvicorn places.main:app --reload          # backend on :8000

cd frontend && npm ci && npm run dev             # UI on :5173, proxies /api and /auth to :8000
```

With `DEV_AUTH_BYPASS=true`, open <http://localhost:5173/auth/dev-login> to sign in as a demo user.

See [docs/development.md](docs/development.md) for checks, end-to-end tests, migrations and the generated API client.
The settings are documented in `src/places/config.py`.

## Releases

release-please opens a release PR from the conventional commits on `main`. Merging it creates the GitHub release, which
publishes `ghcr.io/stkr22/places`. The repository needs the secrets `APP_ID` and `APP_PRIVATE_KEY`. Run
`alembic upgrade head` from the image before starting a new version.
