# AGENTS.md

## Project Structure

Self-hosted places app (overview in README.md, workflows in docs/development.md):

- `src/places/` – FastAPI backend: SQLModel (async + aiosqlite), OIDC auth via Zitadel
- `alembic/` – database migrations (SQLite)
- `tests/` – pytest suite against in-memory SQLite (foreign_keys pragma on)
- `frontend/` – React 19 + TypeScript + Vite + Tailwind 4 + TanStack Query 5 SPA; Playwright e2e in `frontend/e2e/`

Project-specific notes:

- Add a domain as one router module in `api/v1/`, with its table in `models/` (import it in `models/__init__.py`, or
  Alembic won't see it), its schemas in `schemas/` and business logic in `services/`. Route handlers stay thin.
- Protected routes use the `CurrentUser` dependency. Cookie-authenticated writes need the `X-Requested-With` header.
- Timestamp columns use `models.base.UTCDateTime`, so values read back are already UTC-aware.
- The ruff `TC` rules are intentionally disabled: FastAPI and SQLModel resolve annotations at runtime.
- Filters are plain Python over the whole collection (`services/catalog.py`, `services/search.py`). REST and MCP share them,
  so a new filter goes there and nowhere else.
- Values from outside sources live in `provider_matches` and `provider_values`, never in `places`: those fields are always
  a person's word, and `hours_checked_on` says how old it is for the hours. Which value counts, and what needs a look
  (`review`), is decided only in `services/catalog.py`.
- `src/places/worker/` runs as a process of its own and only uses the API, never the database or the app's settings.
- What friends receive is built only in `frontend/src/lib/share.ts`. Ratings, visits, photos and app links never go in.
- A write that depends on what is stored calls `db.begin_write` before its first read, or parallel requests undo each other.
  `store_*` functions work within the caller's transaction; their public counterparts commit.
- Forms use `useUnsaved`, and navigate in the callbacks of `mutate()`, which don't run once the user has left.
- MCP tools live in `mcp_server.py`. They never delete, on purpose. Their answers are built in `schemas/agent.py` for small
  models: no empty fields, short ids, ten results at a time. `find_places` takes its filters from `SearchParams`.
- After changing routes or schemas, regenerate the frontend types (docs/development.md).
- Query keys and definitions live in `frontend/src/api/queries.ts`. The React Compiler handles memoization, so skip
  manual `useMemo`/`useCallback`. Colours go through the tokens in `index.css`.
- The uv version is pinned in `pyproject.toml` (twice), `Containerfile` and `.devcontainer/devcontainer.json`; move them together.

## Core Commands

Add a dependency
```bash
uv add 'pydantic~=2.14.3'
```
Apply formatting, check code quality and validate types. Always run after the end of a task.
```bash
uv run ruff check --fix . && uv run ruff format . && uv run ty check
```
Always use uv for any python module/code
```bash
uv run pytest
```
Run after frontend changes
```bash
cd frontend && npm run build && npm run test:e2e
```

## Development Guidelines

- **Code Documentation**: Document the *why*, not the *what*, and check whether documentation needs updating after medium to large changes.
- Validate all external inputs with pydantic or pydantic-settings
- All changes must be tested. If you're not testing your changes, you're not done.
- If **outdated** tests block your implementation suggest changing them.
- Follow existing code style. Check neighboring files for patterns.
- **Never commit to main**: work on a branch and open a pull request.
- **Clear commit messages**: Explain the *why*, use conventional commits, keep the message below 300 characters
