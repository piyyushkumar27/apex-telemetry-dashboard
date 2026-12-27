# Apex Telemetry Dashboard

An unofficial F1 telemetry dashboard. Pulls historical session data from the OpenF1 API and lets you compare drivers lap by lap, estimate tyre degradation, and check pit-strategy assumptions.

**Live:** https://apex-telemetry-dashboard.vercel.app
The backend runs on a free Render instance that sleeps after ~15 minutes idle. The page still renders immediately: the API wakes through a cold-start gateway and the frontend serves a checked-in snapshot until it answers (see *Keep-alive and free-tier caveats* below).

> Not affiliated with Formula 1 or any team. Team crests are original SVGs, not official logos.

## Screenshots

![Lap comparison: compact driver comparison cards above speed, throttle and brake traces for two drivers](docs/screenshots/lap-compare.png)
*Lap comparison — compact driver comparison cards (crest, code, team, lap time and signed delta) above the speed, throttle and brake traces, with the track map alongside.*

![Race Engineer replay: synchronized traces with the track map showing both cars](docs/screenshots/replay-map.png)
*Race Engineer replay — synchronized traces on one timeline, with the track map showing both cars at the playhead.*

![Analysis: tyre degradation per driver and compound with the fuel-correction assumption stated](docs/screenshots/analysis.png)
*Analysis — tyre degradation per driver and compound, with the 0.03 s/lap fuel-correction assumption surfaced next to the slopes rather than hidden.*

## What it does

- **Qualifying gap attribution** — aligns two drivers' laps on normalised distance and splits the gap into braking, cornering, and acceleration segments.
- **Tyre degradation** — linear regression per driver per stint with an approximate fuel-burn correction (fixed 0.03 s/lap heuristic, shown as an assumption in the UI) and bootstrap confidence intervals. A stint needs >=12 clean laps and >=3 distinct tyre ages; group comparisons need >=3 stints per group. Results that are likely confounded are flagged.
- **Pit strategy check** — compares one-stop and two-stop plans against a fixed pit-loss model. Output is relative time, not absolute race time; traffic and undercuts are not modelled.
- **Fuel-correction sensitivity** — tyre slopes are plotted across the existing 0.02/0.03/0.04/0.06 s/lap sweep, with sign flips and interval changes flagged; the 0.03 s/lap headline is unchanged.
- **Residual display** — qualifying attribution shows official gap, explained segments and the unexplained residual as its own block, with the residual as a share of the official gap.
- **Evidence labels** — every analysis panel is stamped Measured, Statistical test or Modeled, so the class of claim is visible before the number.
- **Simulated live mode** — replays a historical session over WebSocket. Labelled SIMULATED LIVE in the UI; not real-time F1 data.

## Stack

- **Backend:** FastAPI, OpenF1 client with a 2.05 s rate-limit interval, TTL cache with disk snapshots
- **Frontend (`web/`):** Next.js (App Router), TypeScript, Tailwind CSS 4, Framer Motion, custom SVG/canvas telemetry plots
- **Deploy:** Render (backend) + Vercel (frontend). The browser calls `/api/*` on the Vercel origin; Next.js rewrites it to the Render backend.

## Design notes

- **Distance is normalised instead of GPS-matched, because aligning two laps matters more than positional precision.** Each lap's distance trace is rescaled independently to a shared 0–1 lap fraction (`src/telemetry.py`) so laps with different sample counts and gaps can be compared at all. The cost is approximate segment boundaries: there is no nearest-line track matching, and the bin-count check is a binning sensitivity, not validation.
- **The residual is reported instead of rescaling segments to the official gap, because a decomposition that absorbs its own error is not evidence.** Whatever the braking/cornering/acceleration split misses stays visible, so the headline gap cannot look tighter than the data supports.
- **The 0.030 s/lap fuel correction (`FUEL_CORRECTION_S_PER_LAP` in `src/tyres.py`, `FUEL_BURN_BENEFIT_S_PER_LAP` in `src/analysis/findings.py`) is surfaced in the UI as an assumption because fitted tyre slopes are sensitive to it.** It is not measured, so every fit is rerun at 0.02/0.03/0.04/0.06 s/lap; a result that only survives one value shows up as fragile instead of being quietly reported.
- **Confounded fits are excluded rather than smoothed, because negative tyre-age slopes are dominated by track evolution, fuel and pace management rather than degradation.** Excluded stints are listed, not dropped silently. The minimums keep small samples from producing confident-looking results: 12 clean laps per stint and >=3 distinct tyre ages (`MIN_STINT_LAPS` and the `nunique() < 3` age filter in `src/analysis/findings.py`), >=3 stints per group (`MIN_STINTS_PER_GROUP`), and 8 eligible races before the strategy agreement rate is called conclusive (`MIN_RACES_FOR_CONCLUSIVE_AGREEMENT`).
- **Replay is labelled SIMULATED LIVE because a historical replay that reads like a live timing feed would be actively misleading.** The label is in both the payload and the UI (`api/main.py`, `web/src/app/live-panel.tsx`), and the paid real-time source stays off unless credentials are configured.
- **Cold starts are attacked from both ends, because a silent 30–60 s wait looks like a broken app.** On the server, `api/gateway.py` binds the port and answers `/health` in milliseconds, imports the heavy app (pandas/numpy/scipy/scikit-learn) after startup completes, and prewarms the schedule cache in a background task. On the client, `web/src/app/api/[...path]/route.ts` checks `/health` first and serves the checked-in snapshot (`web/public/snapshots/default.json`) with `x-apex-source: snapshot` when the backend is asleep, so the first paint is complete instead of skeleton-shaped. The snapshot is used **only for the session it was captured from**; any other session gets an explicit 503 rather than another session's numbers. `.github/workflows/keep-alive.yml` pings `/health` every 7 minutes to make sleep rarer, and `web/src/app/wake-banner.tsx` is a slim strip in normal flow (not a fixed overlay) that says whether data is waking or from the offline snapshot.
- **OpenF1 calls are paced at 2.05 s and cached for 24 h because the free tier is rate limited and every cache is per-instance.** `MIN_REQUEST_INTERVAL` in `src/data_openf1.py` keeps the client under the published limits, and the 24 h TTLs in `api/main.py` mean a busy dashboard re-reads cache instead of the API.
- **Team crests are generated SVGs rather than scraped logos because redistributing official marks is a licensing problem.** `crestSvg` in `web/src/lib/teamCrest.ts` derives a deterministic emblem from the team name and a normalised colour, so the UI stays team-coded without implying affiliation.
- **The browser only calls its own origin because that removes CORS from production and keeps credentials out of the client bundle.** `/api/*` is a Next.js route handler (`web/src/app/api/[...path]/route.ts`) that proxies to the backend and falls back to the offline snapshot, and `web/next.config.ts` rewrites `/live/*` for the WebSocket, so `API_URL` remains server-side only.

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

- `.github/workflows/keep-alive.yml` pings `$RENDER_BACKEND_URL/health` every 7 minutes (and on manual dispatch) so the free Render instance is less likely to be asleep. `/health` is answered by `api/gateway.py` before the heavy app has finished importing, so the ping is cheap and also triggers the cold start. It exits successfully without pinging when the secret is unset. GitHub can delay scheduled runs (often 5–20 minutes), and disables scheduled workflows on public repos after 60 days without repository activity, so this reduces cold starts but does not remove them. For a tighter interval, point a free external monitor (UptimeRobot, cron-job.org) at `<Render URL>/health` every 5 minutes; no code change is needed.
- **The offline snapshot is a repo file, not cache.** `web/public/snapshots/default.json` holds verbatim API responses for one session (Monaco 2024 Qualifying, VER vs LEC in demo data), captured with `python scripts/build_snapshot.py --base <api>`. Refresh it whenever the payload shape changes: `python scripts/build_snapshot.py --base https://<service>.onrender.com --all-analysis --with-findings`. While the backend is asleep only that session is served; anything else returns 503 with an explicit message instead of stale or invented numbers.
- **Cold-start numbers:** with the gateway, `GET /health` answers in about 1 ms while the app is still compiling imports, and a snapshot-backed `/api/lap-comparison` answers in ~20–60 ms on a warm Next.js process instead of waiting out the 30–60 s Render wake.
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
