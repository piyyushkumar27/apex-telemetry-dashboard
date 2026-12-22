# Apex Telemetry

An **unofficial** motorsport telemetry dashboard for exploring qualifying gaps, tyre degradation, and pit strategy using historical OpenF1 data.

- **Live demo (Vercel):** https://apex-telemetry-dashboard.vercel.app
- **API health (Render):** https://apex-telemetry-api.onrender.com/health

*Render's free tier sleeps after ~15 min idle, so the first request can take 30–60 s to wake.*

---

## Headline findings (OpenF1 2024)

1. **Qualifying gap attribution (aligned distance):** Bahrain Q (`VER` vs `SAR`) official gap **−1.591 s**, aligned segment sum **−1.921 s**, residual **+0.330 s**, largest single segment **0.269 s** (down from ±0.7–0.9 s cancelling spikes before normalization). Acceleration is largest in **4/5** tested pairs and stable across 15/25/40 bins in **4/5** pairs.
   *Method:* cumulative distance rescaled to `[0, 1]` lap fraction; one lap per driver (descriptive, no GPS matching).
2. **Tyre degradation (mostly inconclusive):** Bahrain Hard − Soft is **+0.002 s/lap** (95% CI **[−0.037, +0.036]**, `n=34/9`) — no clear difference. Australia Hard − Medium is **−0.030 s/lap** (**[−0.058, −0.007]**, `n=22/3`) at +0.030 s/lap fuel correction, but crosses zero at +0.060 s/lap.
   *Method:* OLS per stint (`MIN_STINT_LAPS = 12`), negative slopes excluded as confounded, 2,000-replicate stint bootstraps.
3. **Leave-one-race-out pit strategy (descriptive only):** **4 / 9 (44.4%)** eligible dry, mostly-green 2024 races agree with the winner's stop count or field mode (Wilson 95% CI **[18.9%, 73.3%]**).
   *Method:* 20 sampled races filtered for status/weather; fixed **22 s** pit loss, linear wear, no traffic or undercuts.

Full numbers, source files, and caveats: **[`KEY_FINDINGS.md`](KEY_FINDINGS.md)** · **[`analysis/SUMMARY.md`](analysis/SUMMARY.md)**.

![Apex Telemetry dashboard hero](docs/screenshots/final_hero_1440.png)

## How it works

`OpenF1 historical API` → `FastAPI` (distance-aligned resampling, OLS/bootstrap, 24 h cache) → `Next.js` server-side `/api/*` rewrite → custom `SVG / Canvas` telemetry plots.

<details>
<summary><strong>Methods & limitations</strong></summary>

### Statistical Findings analysis
Open **Analysis → Findings** for data-backed qualifying-gap attribution, tyre-degradation estimates and leave-one-race-out pit-strategy checks. Heavy computations are cached for 24 hours; a cold first load may take a while because the historical OpenF1 endpoint is rate-paced. Use the Markdown and PDF buttons to export the currently selected event/session and driver pair.

Qualifying telemetry is divided at recorded corner-distance markers when present, otherwise into 25 equal-distance sectors. A sample is classified as braking when `Brake > 0`, or throttle ≤10% with deceleration ≤−1.5 km/h/s; acceleration is throttle ≥70% with acceleration ≥+1.5 km/h/s; other samples with channels are cornering. Segment deltas are not rescaled to official lap time; the residual is shown. This is a one-lap-per-driver descriptive decomposition, not inferential evidence.

Tyre fits use clean laps, a +0.030 s per tyre-age lap fuel-burn benefit correction, OLS per driver/stint, t-based 95% slope intervals, and 2,000-replicate stint-level percentile bootstraps for group differences. Stints need at least 12 clean laps; negative fitted slopes are flagged as likely confounded by track evolution, fuel and pace management and are omitted from degradation comparisons. Compound contrasts are rerun at 0.02, 0.03, 0.04 and 0.06 s/lap fuel assumptions, alongside a lap-number track-evolution control. Strategy validation reads race-control/track-status and weather records, excludes red-flag, wet/mixed-weather and status-unverified/non-mostly-green events, tags safety-car races, and marks fewer than eight eligible held-out races as inconclusive. The one/two-stop model uses a fixed 22 s pit-loss default (editable via the API), equal compound baseline pace, and linear wear; traffic and undercuts remain unmodeled.

### Generated team crests & disclaimer
Team emblems are original, deterministic SVG patterns generated from the displayed team name and normalized colour. They are not official team logos; team names are used only to identify data. This is an **unofficial, not affiliated with Formula 1**, any team, or any manufacturer project. Crests can be downloaded as SVG or 3840 px PNG from the Teams view.

### Free-host caveats
- Render's free web services spin down after ~15 minutes without inbound traffic; the next request can take 30–60 seconds to wake. Local filesystem cache is ephemeral.
- Vercel Hobby has usage ceilings and function duration/bandwidth limits.
- OpenF1 rate limits and historical availability apply upstream.

</details>

## Simulated Live & optional real-time source

The default stream is historical replay and requires no account or payment. Select a year, event, and session, then connect a WebSocket at `/live/{session}?mode=replay&year=2025&event=Australian%20Grand%20Prix&speed=1`. Replay is deliberately labelled **SIMULATED LIVE (replay of …)**; it is not current race data.

Real-time access is a separate, paid OpenF1 sponsorship feature (optional; disabled when `OPENF1_USERNAME` / `OPENF1_PASSWORD` are unset). Never commit credentials or expose them to the browser.

## Deployment

- **Frontend (Vercel):** https://apex-telemetry-dashboard.vercel.app (Root Directory: `web`, env var `API_URL=https://apex-telemetry-api.onrender.com`)
- **Backend API (Render):** https://apex-telemetry-api.onrender.com/health (`render.yaml`)

See [`DEPLOY.md`](DEPLOY.md) for full setup and verification steps.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

In a second terminal:

```bash
cd web
npm ci
cp .env.example .env.local
npm run dev
```

Open `http://localhost:3000`; OpenAPI/Swagger is at `http://localhost:8000/docs`.

## Repository map

- `api/` — FastAPI JSON API, TTL/disk cache, replay/live WebSocket hub.
- `src/` — OpenF1 loading, telemetry resampling, tyres, insights, replay, and `src/analysis/findings.py`.
- `web/` — Next.js App Router, TypeScript, Tailwind CSS 4, Framer Motion, custom SVG/canvas plots.
- `analysis/` — exported JSON snapshots and `SUMMARY.md`.
- `tests/` — backend and team-crest tests.
- `legacy_streamlit/` — archived previous Streamlit UI.

## Credits

- **Apex racing-line emblem** — original project artwork (`web/public/apex-emblem.svg`).
- **Typography** — Archivo Variable & Inter Variable via `@fontsource-variable` (SIL Open Font License).
- **Historical data** — OpenF1 (unofficial fan-made project, not affiliated with Formula 1, any team, or any manufacturer).
