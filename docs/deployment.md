# Deployment

The Helm chart in `charts/places` sets up everything described here. The rest of this page says what the app needs, for
checking the chart's values or for writing manifests without it.

## Helm chart

Create a secret `places` with `SESSION_SECRET_KEY` and `OIDC_CLIENT_SECRET` in the namespace first, then:

```yaml
# values.yaml
host: places.example.com
oidc:
  issuerUrl: https://id.example.com
  clientId: "123456789"
route:
  main:
    enabled: true
    parentRefs:
      - name: <gateway>
        namespace: <namespace of the gateway>
```

```bash
helm install places oci://ghcr.io/stkr22/charts/places --namespace places --values values.yaml
```

- The chart is built on the [bjw-s common library](https://bjw-s-labs.github.io/helm-charts/), so all its values work
  here too, such as `ingress`, `networkpolicies` or `persistence.data.storageClass`. More settings of the app go under
  `controllers.main.containers.main.env`.
- With an `ingress` instead of the `route`, block `/metrics` yourself. The route already does.
- Network policies are not included, because they depend on the cluster. The egress each part needs is listed below.
- The worker: create a secret `places-worker` with `PLACES_WORKER_TOKEN` (`openssl rand -hex 32`) and set
  `controllers.worker.enabled: true`. The app reads the same secret, so restart both after creating or changing it.
- `serviceMonitor.main.enabled` and `podMonitor.worker.enabled` need the Prometheus operator.
- Uninstalling keeps the volume. To use an existing one, set `persistence.data.existingClaim`.

## Shape

- One container from `ghcr.io/stkr22/places` (amd64 and arm64), listening on port 8000 as uid and gid 1001. It serves
  the UI, the REST API and the MCP endpoint.
- **One replica with the `Recreate` strategy.** SQLite has a single writer, and two pods on the same volume risk
  corrupting it.
- Run `alembic upgrade head` from the same image, volume and environment before the app starts, for example as an init
  container. It does nothing if the database is current.
- Probes on port 8000: liveness `GET /healthz`, readiness `GET /readyz`, which also checks the database.
- Memory limit: 1 GiB. Large photos are decoded one at a time, but one can briefly need several hundred megabytes.
- Only `/data` has to be writable, besides a `/tmp` for uploads.

## Storage and backup

One persistent volume at `/data`, with `fsGroup: 1001`. It holds `places.db` with its `-wal` and `-shm` files, and
`photos/`.

This data can't be fetched again, so **the volume must be part of a regular backup.** Back up the volume as a whole:
the database without its `-wal` file can lack the latest changes. "Export everything" in the settings is an additional
copy, without the photo files.

## Environment

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | `sqlite+aiosqlite:////data/places.db` (four slashes) |
| `FRONTEND_URL` | `https://<host>` |
| `OIDC_ISSUER_URL` | URL of the Zitadel instance |
| `OIDC_CLIENT_ID` | from the Zitadel application |
| `OIDC_CLIENT_SECRET` | **secret**, from the Zitadel application |
| `OIDC_REDIRECT_URI` | `https://<host>/auth/callback` |
| `SESSION_SECRET_KEY` | **secret**, `openssl rand -hex 32`. Changing it signs everyone out and invalidates all API tokens |
| `PLACES_WORKER_TOKEN` | **secret**, at least 32 characters, the same as for the worker. Only needed with the worker |
| `TRAVEL_TIME_URL` | `http://<service>.<namespace>.svc:<port>/mcp` of travel-time-mcp. Without it, "Nearby" only offers a radius |
| `TRAVEL_TIME_TOKEN` | **secret**, the bearer token of travel-time-mcp |
| `TOP_SPEED_WALK_KMH`, `TOP_SPEED_BIKE_KMH`, `TOP_SPEED_CAR_KMH`, `TOP_SPEED_TRANSIT_KMH` | optional: 8, 40, 150 and 200. Only places that could be in reach at this speed, in a straight line, are sent to travel-time-mcp. Lower values send fewer places, but too low ones hide places that are in reach |
| `GEOCODER_CONTACT` | a URL or an email address. The app looks up addresses at Transitous itself, because travel-time-mcp only takes coordinates, and the borders of cities at Nominatim. Both usage policies ask for a contact; none is sent until this is set |
| `MAP_START_LAT`, `MAP_START_LON`, `MAP_START_ZOOM` | optional: what the map shows before there are any places, such as the home city with zoom 11. Default: all of Europe |

`PHOTO_DIR` and `STATIC_DIR` are set in the image. Leave `DEV_AUTH_BYPASS` unset. All other settings have defaults, see
`src/places/config.py`.

## Zitadel

- A web application with the authorization code flow and the redirect URI from above.
- **Everyone who can sign in to this application sees and edits all places.** Restrict who may use it in Zitadel, by
  checking for an authorization on the project.
- The app does the login itself. Don't put oauth2-proxy in front of it: agents could no longer reach `/mcp`, which
  checks its own API tokens.

## Network

- One HTTPRoute for the host, all paths to port 8000, HTTPS only. Browsers don't share the position over plain HTTP.
- **Don't expose `/metrics`.** It has no login. Exclude the path from the route and let only the metrics scraper reach it
  inside the cluster.
- Allow request bodies of up to 21 MB, for photos. The app itself refuses anything larger, and more than 1 MB on all
  paths except uploads and imports.
- Allow responses that take up to 30 seconds: the first public transport search from a new spot is slow.
- Egress: DNS, Zitadel, travel-time-mcp, `api.transitous.org` and `nominatim.openstreetmap.org` on port 443.
  Map tiles come from `tiles.openfreemap.org`, but the browser fetches those itself.

## Monitoring

`GET /metrics` on port 8000, in Prometheus format:

| Metric | Meaning |
| --- | --- |
| `places_http_requests_total` | requests by method, route and status |
| `places_http_request_seconds` | response time by method and route |
| `places_dependency_failures_total` | failed calls by service: travel times and address lookup |

If a dependency fails, the app keeps working without travel times or without lookup, so this deserves a warning rather than
an alarm.

## The worker

A second Deployment of the same image with the command `python -m places.worker`, one replica and no volume. It fills in
opening hours, cuisine, website and phone from OpenStreetMap, and only talks to the app's API. The app works normally
without it. Apart from the token they share, it must not get the app's secrets or its volume.

| Variable | Value |
| --- | --- |
| `PLACES_URL` | `http://<service>.<namespace>.svc:<port>` of the app |
| `PLACES_WORKER_TOKEN` | **secret**, `openssl rand -hex 32`, the same as for the app. It reaches nothing but the worker's own routes |
| `OVERPASS_URL` | optional: the Overpass server. Public ones are often overloaded, so try another one if errors persist |
| `PROVIDER_CONTACT` | optional: a URL or an email address for the operators of that server. None is sent until this is set |

Egress: DNS, the app, and the public internet on ports 80 and 443 without private address ranges.

Metrics on port 9100 (`METRICS_PORT`): `places_provider_requests_total` by provider and outcome, and
`places_provider_checked_total` by provider and result. After an error the worker waits between a minute and an hour, and
the app keeps the values it has.

## Check after the first deployment

- [ ] Signing in works, and is refused for a Zitadel user without access.
- [ ] `https://<host>/metrics` is not reachable from outside.
- [ ] `/mcp` answers 401 without a token, and works with one created under Settings.
- [ ] "Nearby" by public transport shows travel times.
- [ ] On a phone, "Show my position" works and the map moves smoothly.
- [ ] Some minutes after the worker starts, places show opening hours from OpenStreetMap.
- [ ] A backup restored into an empty volume shows all places, visits and photos.
