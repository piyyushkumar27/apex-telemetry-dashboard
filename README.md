# Apex Telemetry Dashboard

An unofficial F1 telemetry dashboard. Pulls historical session data from the OpenF1 API and lets you compare drivers lap by lap, estimate tyre degradation, and check pit-strategy assumptions.

**Live:** https://apex-telemetry-dashboard.vercel.app
The backend runs on a free Render instance that sleeps after ~15 minutes idle, so the first load can take 30–60 seconds.

> Not affiliated with Formula 1 or any team. Team crests are original SVGs, not official logos.

## Screenshots

![Lap comparison: synchronised speed, throttle and brake traces for two drivers](docs/screenshots/final_hero_1440.png)
![Gap attribution: faster-driver segments on the track map](docs/screenshots/final_track_1440.png)

## What it does

- **Qualifying gap attribution** — aligns two drivers' laps on normalised distance and splits the gap into braking, cornering, and acceleration segments.
- **Tyre degradation** — linear regression per driver per stint with an approximate fuel-burn correction (fixed 0.03 s/lap heuristic, shown as an assumption in the UI) and bootstrap confidence intervals. A stint needs >=12 clean laps and >=3 distinct tyre ages; group comparisons need >=3 stints per group. Results that are likely confounded are flagged.
- **Pit strategy check** — compares one-stop and two-stop plans against a fixed pit-loss model. Output is relative time, not absolute race time; traffic and undercuts are not modelled.
- **Simulated live mode** — replays a historical session over WebSocket. Labelled SIMULATED LIVE in the UI; not real-time F1 data.

## Stack

- **Backend:** FastAPI, OpenF1 client with a 2.05 s rate-limit interval, TTL cache with disk snapshots
- **Frontend (`web/`):** Next.js (App Router), TypeScript, Tailwind CSS 4, Framer Motion, custom SVG/canvas telemetry plots
- **Deploy:** Render (backend) + Vercel (frontend). The browser calls `/api/*` on the Vercel origin; Next.js rewrites it to the Render backend.

## Design notes

- **Normalised distance, not GPS matching.** Each lap's distance trace is rescaled independently to a shared 0–1 lap fraction before comparison. That is cheap and tolerant of sample gaps, but segment boundaries are approximate: there is no nearest-line track matching, and the bin-count check is a binning sensitivity, not validation.
- **Show the residual instead of forcing a fit.** Segment deltas are not rescaled to the official lap-time gap. Whatever the decomposition misses stays visible as a residual, so the reported gap never looks tighter than the data supports.
- **Fuel is an assumption, so it is labelled and swept.** Tyre fits apply a fixed 0.030 s/lap fuel-burn benefit that is not measured. It is shown in the UI and recomputed at 0.02/0.03/0.04/0.06 s/lap, so a result that only holds at one value is visible as such.
- **Confounded fits are excluded, not smoothed.** Negative tyre-age slopes are tagged as likely confounded by track evolution, fuel and pace management and dropped from comparisons. Minimum sample sizes exist to stop confident-looking nonsense: 12 clean laps per stint, 3 tyre ages, 3 stints per group, and 8 eligible races before the strategy agreement rate is called conclusive.
- **Replay is labelled as replay.** The WebSocket stream is historical playback and says SIMULATED LIVE (replay of …) in both the payload and the UI. Real-time OpenF1 is a separate paid source, off unless credentials are configured.
- **Cold starts are handled in the client.** The free backend sleeps, so the frontend shows a waking banner and retries gateway/network errors rather than failing silently, and the keep-alive workflow reduces rather than removes sleep.
- **Requests are paced and cached.** The OpenF1 client enforces a 2.05 s minimum interval with 24 h TTL caches and disk snapshots, keeping the dashboard inside the free tier instead of hammering the API.
- **Crests are generated, not scraped.** Team emblems are deterministic SVGs derived from the team name and a normalised colour, which avoids redistributing official logos.
- **Same-origin API.** The browser only calls `/api/*` and `/live/*` on its own origin and Next.js rewrites those to the backend, so there is no CORS in production and no credentials in the client bundle.

## Running locally

Requires Python 3.11+ and Node 20+.

```bash
# backend
pip install -r requirements.txt
uvicorn api.main:app --port 8000

# frontend (second terminal)
cd web
npm install
npm run dev
```

Open `http://localhost:3000`. OpenAPI/Swagger is at `http://localhost:8000/docs`.

## Configuration

| Variable | Where | Purpose |
| --- | --- | --- |
| `API_URL` | Vercel project (`web/.env.local` locally) | Backend origin the Next.js server rewrites `/api/*` and `/live/*` to. Server-side only; not exposed to the browser. Defaults to `http://127.0.0.1:8000`. |
| `NEXT_PUBLIC_LIVE_WS_URL` | Vercel project (`web/.env.local` locally) | Public `wss://` backend URL for the replay WebSocket. Vercel rewrites do not proxy WebSocket upgrades, so this has to be set on Vercel; without it everything except the replay panel still works. |
| `RENDER_BACKEND_URL` | GitHub Actions repository secret | Target of the keep-alive workflow (`/health` on this URL). Never hardcoded in the repo. |
| `OPENF1_USERNAME` / `OPENF1_PASSWORD` | unset by default | Optional paid OpenF1 real-time source. Must stay unset on the deployed service and must never be committed. |

## Keep-alive and free-tier caveats

- `.github/workflows/keep-alive.yml` pings `$RENDER_BACKEND_URL/health` every 14 minutes (and on manual dispatch) so the free Render instance is less likely to be asleep. It exits successfully without pinging when the secret is unset. GitHub can delay scheduled runs, and disables scheduled workflows on public repos after 60 days without repository activity, so this reduces cold starts but does not remove them.
- Render's free web services also spin down after ~15 minutes without inbound traffic, and the instance filesystem is ephemeral, so disk cache snapshots are lost on restart.
- The backend calls OpenF1's free API at most once per 2.05 s (under the 3/s and 30/min limits). A busy public site can exhaust that; caches are per-instance.
- **npm audit:** `npm audit` in `web/` currently reports 2 advisories (1 moderate, 1 high) from `postcss` inside the Next.js toolchain. The suggested fix is a major upgrade to `next@16`, which is a breaking change and is deliberately out of scope for this docs pass.

## Repository layout

- `api/` — FastAPI JSON API, TTL/disk cache, replay WebSocket hub.
- `src/` — OpenF1 client, telemetry resampling, tyre fits, insights, replay helpers.
- `web/` — Next.js frontend.
- `analysis/` — exported JSON snapshots and `SUMMARY.md`.
- `tests/` — backend and team-crest tests.
- `docs/screenshots/` — screenshots used by this README.
- `legacy_streamlit/` — archived previous Streamlit UI (see below).

## Further reading

- [`KEY_FINDINGS.md`](KEY_FINDINGS.md) — measured numbers, sample sizes, and caveats.
- [`analysis/SUMMARY.md`](analysis/SUMMARY.md) — exported analysis summary.
- [`DEPLOY.md`](DEPLOY.md) — Render + Vercel setup, secrets, and post-deploy checklist.

## Legacy Streamlit UI

`legacy_streamlit/` holds the earlier Streamlit version of this dashboard and is kept for reference only:

- `legacy_streamlit/app.py` — the single-file Streamlit app, importing the same `src/` modules (OpenF1 client, resampling, tyre fits, replay, insights, theme).
- `legacy_streamlit/.streamlit/config.toml` — its dark theme settings.

It is not part of the Render or Vercel deployment: `render.yaml` starts only the FastAPI app, no workflow references the folder, and `streamlit` / `plotly` are not in `requirements.txt`. Treat it as archived reference code rather than a supported entry point; the maintained UI is `web/`.

## Data and credits

- **Data:** [OpenF1](https://openf1.org) — an unofficial, fan-made project, not affiliated with Formula 1, any team, or any manufacturer. Seasons from 2023 onward are available; the free tier is rate limited and historical data can be incomplete.
- **Team crests:** original, deterministic SVGs generated from the displayed team name and normalised colour (`web/public/apex-emblem.svg` is the project emblem). Not official team logos.
- **Typography:** Archivo Variable and Inter Variable via `@fontsource-variable` (SIL Open Font License).
