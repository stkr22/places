# Places

A self-hosted places app: a FastAPI + SQLite backend that also serves the React UI, with sign-in through Zitadel (OIDC).

It keeps your favourite places with notes, photos, ratings and a log of visits, on a map and in a list:

- **Find:** search across names, notes and dishes; filter by category, tag, rating, price, liked, still to explore or open now;
  look within the borders of a city, region or country; or ask what you can reach in 20 minutes on foot, by bike, public
  transport or car.
- **Remember:** log a visit in seconds, with or without a rating. Everyone who signs in shares the same places, and each
  person rates for themselves. Mark places as closed, for good or until they open again.
- **Share:** send a place or a whole collection as text with Google Maps and Apple Maps links. Friends need neither this
  app nor an account, and ratings, visits and photos are never included.
- **Navigate:** one tap opens directions in Google Maps.
- **Install:** add it to the home screen of a phone, or install it from a desktop browser. It opens in a window of its
  own; it needs a connection.
- **Agents:** an MCP server at `/mcp`, with tokens created under Settings. Its answers are short enough for small models,
  and with a travel-time server it finds places by the time it takes to get there.
- **Import and export:** starred places, reviews and saved lists from Google Takeout; JSON and GeoJSON out.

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

See [docs/development.md](docs/development.md) for checks, end-to-end tests, migrations and the generated API client, and
[docs/deployment.md](docs/deployment.md) for running it on a cluster with the Helm chart.
The settings are documented in `src/places/config.py`.

## Releases

release-please opens a release PR from the conventional commits on `main`. Merging it creates the GitHub release, which
publishes the image `ghcr.io/stkr22/places` and the chart `oci://ghcr.io/stkr22/charts/places` with the same version.
The repository needs the secrets `APP_ID` and `APP_PRIVATE_KEY`. The chart runs the migrations; without it,
run `alembic upgrade head` from the image before starting a new version.

The release PR runs only the lockfile check, the container build and the chart check (`scope` in
`.github/workflows/ci.yml`), because the code on `main` already passed the full CI. This relies on the ruleset for
`main`: changes only through a PR that is up to date, with `ci-ok` as the required check.
