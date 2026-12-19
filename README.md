# Weather-Aware Truck Routing

A React + Django app that helps a truck driver pick the safest of three routes. For each route it forecasts the weather the truck will meet at every checkpoint, at the time the truck gets there, and applies the load rules for the truck's weight.

- **Live app:** https://weather-aware-truck-routing-henna-delta.vercel.app · **API:** https://truck-routing-api-opal.vercel.app/api/health
- **Walkthrough:** _TBD (Loom)_

Domain vocabulary (Checkpoint, Checkpoint Segment, Risk Miles and so on) is defined in [`CONTEXT.md`](CONTEXT.md). Key decisions are recorded in [`docs/adr/`](docs/adr).

## What it does

1. The driver enters an origin and destination (US address autocomplete), a departure time (local time at the origin), the load weight in lb, and a checkpoint interval of 10, 25 or 50 mi.
2. The backend gets **three Route Options** from Mapbox Directions. When Mapbox returns fewer than three, it forces detours through a via-point ([ADR 0001](docs/adr/0001-mapbox-routing-with-forced-detours.md)).
3. **Checkpoints** are placed at the origin, at every interval, and at the destination. Each checkpoint's **ETA** is the departure time plus the cumulative drive time from Mapbox's per-segment durations, so a slow mountain pass moves later ETAs back.
4. The **hourly forecast** (Open-Meteo) is sampled at each checkpoint for the hour nearest its ETA and classified with the risk table and load rules.
5. Routes are **ranked** and the best one is recommended. The map shows every route coloured by checkpoint risk, the checkpoints with tooltips (ETA, wind/gust, rain, snow, level), and per-route summaries.
6. A **0–48 h heatmap** covers the corridor around all routes, with a slider, play button and layers (risk, wind, rain, snow). A marker shows where the truck is at the selected hour.

## Risk rules, and how the ambiguous parts were read

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | < 25 | 25–34 | 35–44 | 45–54 | ≥ 55 |
| Rain (in/hr) | < 0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | > 3.0 |

- **Band edges.** Each band includes its lower bound. Where the table's ranges overlap (rain 0.25 sits in both Moderate and High), the value goes to the **higher** band. Severe includes its upper edge (rain 1.00, snow 3.0) because No Travel is written as a strict ">".
- **Checkpoint Risk** is the **worst** of the three condition levels. Conditions are not combined, so two Moderates stay Moderate.
- **Wind** means *sustained* 10 m wind, as the table says. Gusts are shown in tooltips but are not classified.
- **Rain** = Open-Meteo `rain` + `showers`. **Snow** = `snowfall`, which is fresh snow depth (not water equivalent), so it matches "in/hr of snow".
- **Load rules** can only *raise* the wind level, and they use strict comparisons:
  - 45–54 mph with **more than** 30,000 lb → No Travel (exactly 30,000 lb stays Severe)
  - 35–44 mph with **more than** 40,000 lb → Severe
  - ≥ 55 mph → No Travel for any load

  Load never affects rain or snow.

All of the above is pinned down by tests in [`backend/trips/tests/test_risk.py`](backend/trips/tests/test_risk.py).

## Recommendation

Each checkpoint stands for a **Checkpoint Segment**: the stretch from the midpoint to the previous checkpoint to the midpoint to the next one. The segments tile the whole route exactly. A route's **Risk Miles** for a level is the total length of its segments at that level. Routes are sorted by:

0. fewest **No Travel** miles. The spec doesn't mention No Travel; it is added because it is strictly worse than Severe.
1. fewest **Severe** miles
2. fewest **High** miles
3. lowest **average risk**: the mile-weighted mean of L=0, M=1, H=2, S=3, NT=4
4. shortest **travel time**

Ties that survive every key keep the provider's order. If *every* route crosses No Travel conditions, the best one is still shown, with a "No safe route, consider delaying departure" warning. Checkpoints outside the forecast horizon are marked *no data*, left out of the score, and reported as a warning.

## Architecture

```
frontend/  Vite + React + TypeScript, MapLibre GL + deck.gl
backend/   Django + DRF, stateless (no database; the cache is optional)
  trips/domain/      pure Python, no Django or HTTP: risk, checkpoints, forecast, ranking, grid, detours
  trips/providers/   Mapbox (routing, geocoding), Open-Meteo (weather), cache wrapper
  trips/services.py  TripPlanner: routes → checkpoints → weather at ETA → risk → recommendation
  trips/views.py     HTTP endpoints
```

| Endpoint | Purpose |
|---|---|
| `POST /api/trips` | Plan a trip. Returns routes, checkpoints, risk, ranking, warnings and a `trip_id`: a signed token holding the corridor cells, departure and load, so any instance can serve the heatmap without shared state. It expires after 1 h. |
| `GET /api/trips/<id>/heatmap` | 0–48 h grid for the trip's corridor, fetched after the routes so they appear first. |
| `GET /api/geocode?q=` | US address autocomplete, proxied so the Mapbox token never reaches the browser. |
| `GET /api/health` | Liveness check. |

**Heatmap performance** ([ADR 0002](docs/adr/0002-discrete-risk-grid-heatmap.md)):

- The corridor (±25 mi around every route) is snapped to a 0.25° grid. All 49 hours are computed server-side and sent as base64 `uint8` arrays, hour-major.
- The client decodes them once into typed arrays. Moving the slider just takes a zero-copy `subarray`, deck.gl recolours polygons that are already on the GPU (with a 250 ms colour transition), and no network request is made.
- The cells are drawn as **discrete** squares rather than a blurred density map, because risk is categorical.

**Weather fetching:**

- Points are batched 100 per Open-Meteo request, with up to 4 requests in parallel.
- Each request covers a 4-day window from 00:00 UTC on the departure date. Response time grows steeply with window length: about 30 s for 100 points over 8 days, about 2 s over 3 days.
- Results are cached per grid cell and window for 1 h, in Redis or in local memory.

## Running locally

Requirements: Python 3.13 with [uv](https://docs.astral.sh/uv/), Node 20+ with pnpm, and a Mapbox public token (`pk.…`).

```bash
# API
cd backend
cp .env.example .env          # set MAPBOX_TOKEN
uv sync
uv run python manage.py runserver

# Web (new terminal). Vite proxies /api to :8000.
cd frontend
pnpm install
pnpm dev                      # http://localhost:5173
```

To run the API with Redis instead: `docker compose up` (it reads `backend/.env`).

### Tests and checks

```bash
cd backend  && uv run pytest && uv run ruff check .
cd frontend && pnpm test && pnpm lint && pnpm typecheck
```

- **Backend:** domain unit tests (every threshold edge, every load rule, every ranking key and tie, segment tiling, ETA interpolation), service tests against fake providers (weather is sampled at the ETA, load changes the recommendation, detours, no data), API validation tests, and provider-parsing tests on real-shaped payloads.
- **Frontend:** heatmap decoding, condition bands, and route/segment geometry.

## Deployment

Both halves run on Vercel as two projects from this repo:

- **API:** root directory `backend`. Vercel detects Django from `manage.py` and serves `config.wsgi` as a Python 3.13 function, installing from `uv.lock`. Because the API keeps no state between requests, serverless instances need nothing shared; without `REDIS_URL`, each instance caches weather in its own memory. Vercel's hostnames are added to `ALLOWED_HOSTS` automatically.
- **Web:** root directory `frontend`, with `VITE_API_URL` set to the API origin. `vercel.json` sets long-term caching for hashed assets.

The [`Dockerfile`](backend/Dockerfile) (gunicorn) and [`render.yaml`](render.yaml) are an alternative for a long-running container with Redis. Note that Render now asks for a card even for its free plan.

| Variable | Where | Notes |
|---|---|---|
| `MAPBOX_TOKEN` | API | Directions + Geocoding |
| `DJANGO_SECRET_KEY` | API | Also signs `trip_id`s, so it must be the same on every instance. |
| `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS` | API | Hosts beyond the platform's own; the web app's origin. |
| `REDIS_URL` | API | Optional. Without it, each instance caches in its own memory. |
| `THROTTLE_TRIPS`, `THROTTLE_GEOCODE` | API | Per-IP rate limits. Defaults are `20/min` and `120/min`. |
| `VITE_API_URL` | Web | Production only |

## Known limitations

- **Routes are not truck-legal.** Mapbox uses a car/traffic profile with no bridge-height, weight-limit or hazmat restrictions. Truck routing (for example HERE) would only need a new routing adapter ([ADR 0001](docs/adr/0001-mapbox-routing-with-forced-detours.md)).
- **Driver rest breaks (HOS) are not modelled.** ETA is continuous drive time.
- **Open-Meteo free tier.** It is non-commercial only, and quota is counted per location: about 600 a minute and 10,000 a day. A long trip's heatmap needs about 500 cells, so roughly one *new* long trip per minute can be served from fresh data. Repeat trips come from the cache.
- The forecast is hourly and sampled at the **nearest hour**, with no interpolation. Departure is limited to the next 5 days.
- On long trips, Mapbox often returns fewer than 3 alternatives. The forced detours are real Mapbox routes but are less natural, and they are labelled "Detour".

## Future work

- HOS-aware ETAs (11 h driving, 30 min break)
- Truck routing provider
- Suggesting a departure time that avoids No Travel windows
- Gust-aware option for high-profile trailers
