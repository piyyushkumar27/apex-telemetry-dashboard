# Apex Telemetry

## Live Demo

- **Frontend (Vercel):** https://apex-telemetry-dashboard.vercel.app
- **Backend API (Render health check):** https://apex-telemetry-api.onrender.com/health

*The backend runs on Render's free tier and sleeps after about 15 minutes idle, so the first load can take 30–60 seconds to wake.*

## Statistical Findings analysis

Open **Analysis → Findings** for data-backed qualifying-gap attribution, tyre-degradation estimates and leave-one-race-out pit-strategy checks. Heavy computations are cached for 24 hours; a cold first load may take a while because the historical OpenF1 endpoint is rate-paced. Use the Markdown and PDF buttons to export the currently selected event/session and driver pair.

**Methods/assumptions:** qualifying telemetry is divided at recorded corner-distance markers when present, otherwise into 25 equal-distance sectors. A sample is classified as braking when Brake > 0, or throttle ≤10% with deceleration ≤−1.5 km/h/s; acceleration is throttle ≥70% with acceleration ≥+1.5 km/h/s; other samples with channels are cornering. Segment deltas are not rescaled to official lap time; the residual is shown. This is a one-lap-per-driver descriptive decomposition, not inferential evidence.

Tyre fits use clean laps, a +0.030 s per tyre-age lap fuel-burn benefit correction, OLS per driver/stint, t-based 95% slope intervals, and 2,000-replicate stint-level percentile bootstraps for group differences. Stints need at least 12 clean laps; negative fitted slopes are flagged as likely confounded by track evolution, fuel and pace management and are omitted from degradation comparisons. Compound contrasts are rerun at 0.02, 0.03, 0.04 and 0.06 s/lap fuel assumptions, alongside a lap-number track-evolution control. Strategy validation reads race-control/track-status and weather records, excludes red-flag, wet/mixed-weather and status-unverified/non-mostly-green events, tags safety-car races, and marks fewer than eight eligible held-out races as inconclusive. The one/two-stop model uses a fixed 22 s pit-loss default (editable via the API), equal compound baseline pace, and linear wear; traffic and undercuts remain unmodeled. These assumptions and sample counts appear in the page, exports and `analysis/SUMMARY.md`.

## Generated team crests and identity

Team emblems are original, deterministic SVG patterns generated from the displayed team name and normalized colour. They are not official team logos; team names are used only to identify data. This is an unofficial project, not affiliated with Formula 1, any team, or any manufacturer. Crests can be downloaded as SVG or 3840 px PNG from the Teams view.

## Simulated Live mode

The default stream is historical replay and requires no account or payment. Start the API as usual, select a year, event and session, then connect a WebSocket at `/live/{session}?mode=replay&year=2025&event=Australian%20Grand%20Prix&speed=1` (use `speed=1`, `2` or `5`). Replay is deliberately labelled **SIMULATED LIVE (replay of …)**; it is not current race data. Replay events are assembled from historical OpenF1 car telemetry, laps, positions and weather when those records are available. Missing channels are omitted/null rather than invented. The API retains a rolling ten-minute buffer for reconnect catch-up; pass `after_id` to resume from the last event received. Each browser receives a bounded queue, and slow clients may lose old samples (reported by `dropped_for_client`).

## Optional real-time OpenF1 source

Real-time access is a separate, paid OpenF1 sponsorship feature; the OpenF1 site currently lists personal-use sponsorship at €9.90/month. Check [OpenF1's access/pricing page](https://openf1.org/) and [official docs](https://openf1.org/docs/) for current terms and pricing. Historical API access remains available without sponsorship (subject to OpenF1 limits). Configure credentials only in the API process environment; never commit them or expose them to the browser:

```sh
export OPENF1_USERNAME='your OpenF1 account username'
export OPENF1_PASSWORD='your OpenF1 account password'
```

Install `requirements.txt` (including `paho-mqtt`) and restart the API. The backend exchanges those values for a short-lived OAuth2 token and connects to OpenF1's authenticated MQTT feed; secrets and tokens stay server-side. Use `/live/status` to check configuration. If either variable is absent, genuine live mode is disabled and reports “live source not configured”; replay remains available. Select mode `live` with the OpenF1 numeric session key, for example `/live/XXXX?mode=live&year=2025&event=Australian%20Grand%20Prix`. A `LIVE` provenance label is valid only while real OpenF1 samples are flowing. OpenF1 data is provided under its own terms and is generally delayed; respect its published rate limits and usage restrictions.
 — modern web rebuild

Apex is an **unofficial** fan-made motorsport telemetry visualization, not affiliated with Formula 1, any team, or any manufacturer. Historical data is provided by OpenF1.

This rebuild separates the product into a Next.js/TypeScript frontend and a FastAPI backend. The existing Python domain logic in `src/` (OpenF1 loading, telemetry resampling/comparison, tyre strategy, insights and replay) remains the source of the calculations; `api/` exposes it as JSON.

## Repository map

- `api/main.py` — FastAPI JSON API and serializers.
- `api/cache.py` — thread-safe in-memory TTL cache plus atomic on-disk snapshots.
- `src/data_openf1.py`, `src/telemetry.py`, `src/tyres.py`, `src/insights.py`, `src/replay.py` — retained data/domain logic.
- `web/` — Next.js App Router, TypeScript, Tailwind CSS 4 design tokens/utilities, Framer Motion, custom SVG telemetry plots and canvas circuit renderer.
- `legacy_streamlit/app.py` — previous Streamlit UI archived for reference; it is no longer the app entry point.

## Run locally

Python 3.11+ and Node.js 20+ are recommended.

```bash
python -m venv .venv
source .venv/bin/activate                 # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

In a second terminal:

```bash
cd web
npm ci
cp .env.example .env.local               # Windows: copy .env.example .env.local
npm run dev
```

Open `http://localhost:3000`; OpenAPI/Swagger is at `http://localhost:8000/docs`.

The Next.js rewrite sends browser `/api/*` requests to the backend using `API_URL`. This avoids hard-coded browser `localhost` calls and allows the same UI to run locally and on Vercel.

## API endpoints

- `GET /health`
- `GET /schedule?year=2024`
- `GET /sessions?year=2024&event=Monaco%20Grand%20Prix`
- `GET /drivers?year=2024&event=...&session=Qualifying`
- `GET /lap-comparison?year=...&event=...&session=...&driver1=...&driver2=...&points=600`
- `GET /tyres`, `GET /pit-stops`, `GET /track`, `GET /replay`, `GET /insights`
- `GET /analysis/{multi-driver|race-pace|qualifying-race|strategy|sector|weather|results|teams}`

Telemetry responses are resampled and distance-aligned to at most 600 samples per selected driver. Comparison card gaps are nonnegative time behind the fastest selected lap; delta is separately labelled `+ = Driver 1 behind`.

## Tests and build checks

```bash
PYTHONPATH=. pytest -q
cd web && npm test && npx tsc --noEmit && npm run build
```

API endpoint tests use FastAPI's TestClient and mocked session/telemetry data; they do not make live OpenF1 calls. OpenF1 loader tests remain in the suite. GitHub Actions runs the backend test suite on Python 3.11/3.13 and the frontend Vitest, TypeScript lint, and production build on Node 20 for each push and pull request.

GitHub Actions checks the code; it does not host the live site. For a public deployment, follow the Render backend and Vercel frontend steps below. Set the Vercel project's Root Directory to `web`, and set `API_URL` to the deployed Render API origin.

## Deploy

### Backend — Render

1. Push this repository to a Git provider and create a Render **Blueprint** from `render.yaml`, or create a Python Web Service with the same commands.
2. Build command: `pip install -r requirements.txt`
3. Start command: `uvicorn api.main:app --host 0.0.0.0 --port $PORT`
4. Set `CORS_ORIGINS` to the frontend origin(s) if calling the API directly from a browser. The included Next.js server rewrite normally proxies API calls, so the browser uses a same-origin `/api` URL.
5. Copy the deployed API origin, such as `https://apex-telemetry-api.onrender.com`.

### Frontend — Vercel

1. Import the repo into Vercel and set **Root Directory** to `web`.
2. Add environment variable `API_URL=https://<your-render-service>.onrender.com` for Production and Preview deployments as appropriate.
3. Deploy. `next.config.ts` rewrites `/api/:path*` to that server-side destination.

`web/.env.example` contains the local equivalent. Do not put private keys or user data in frontend environment variables; this project uses public historical OpenF1 data and requires no account credentials.

## Free-host caveats (read before sharing a public demo)

- Render's free web services spin down after 15 minutes without inbound traffic; the next request can take about a minute to wake. Their local filesystem is ephemeral, so the API's disk cache is an optimization, **not durable storage**, on that plan. Render documents 750 free instance-hours per workspace per month and notes free services can be restarted/suspended under limits. Check the current plan page before deploying because quotas change: [Render free services](https://render.com/docs/free).
- Vercel Hobby is free for personal use, but has usage ceilings and function duration/bandwidth limits. The frontend is statically generated and forwards `/api` to Render; the backend's OpenF1 calls and cold starts still determine data latency. Verify current quotas before a public or commercial launch: [Vercel Hobby](https://vercel.com/docs/plans/hobby) and [Vercel function limits](https://vercel.com/docs/functions/limitations).
- OpenF1 rate limits and historical availability apply upstream. API caching reduces repeat requests, but the first uncached session/driver can take longer and may return a designed error state if the upstream service is unavailable.
- Free tiers are appropriate for a portfolio/demo, not a latency or uptime guarantee. For a production experience, use an always-on backend and durable cache/database.

## CREDITS

- **Apex racing-line emblem** — original project artwork, authored in-repository for Apex Telemetry (`web/public/apex-emblem.svg`, with a 3840×3840 PNG export). No third-party logo or image assets are used in the project.
- **Car visual** — intentionally omitted. The former code-built model and Three.js dependencies have been removed; no car model is shown pending a properly licensed asset.
- **Typography** — Archivo Variable and Inter Variable via `@fontsource-variable`, distributed under the SIL Open Font License; bundled locally so the app preview does not depend on external font CDNs.
- **Historical session data** — OpenF1, used as a data source; no official F1/team/manufacturer affiliation is implied.

## Scope notes

The rebuild now includes the dark editorial design system, team identities and filters, a shared replay timeline, a data-driven circuit hero, tyres/pits, track, analysis, teams, and scroll-linked lap story. The former procedural car and airflow graphics were removed; no car model is displayed pending a properly licensed asset. Dense telemetry is rendered with custom SVG/canvas rather than stock chart widgets. No DRS value is rendered when the source channel is absent. Tyre degradation retains the domain layer's approximate fuel-mass correction heuristic (0.03 s/lap), disclosed in the UI as an assumption. The strategy simulator is a rough estimate, accepts explicitly illustrative pit-lap/loss assumptions, and is absent when the session lacks enough usable regression data. Insights remain conservative when timing/position samples are sparse.

`npm audit` currently reports one moderate Next.js advisory and one high PostCSS advisory in the maintained Next.js dependency chain. The available suggested remediation requires a major Next.js upgrade; this rebuild did not apply a breaking forced upgrade. Re-check and update dependencies before public production deployment.

## Deployment

The backend (FastAPI) runs on Render and the frontend (`web/`, Next.js) on Vercel. Step-by-step instructions are in [DEPLOY.md](DEPLOY.md).

Live URLs: `TODO: add live URLs after deploy`

The replay feature is a **SIMULATED LIVE** replay of historical data. The optional paid real-time OpenF1 source is off by default and must not be enabled in the deployed config.
