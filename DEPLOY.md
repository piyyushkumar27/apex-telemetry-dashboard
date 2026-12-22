# Deploying Apex Telemetry (Render backend + Vercel frontend)

Time needed: about 30 minutes. No code changes are needed; you only enter settings in the dashboards.

Architecture: the browser talks only to the Vercel site. Next.js rewrites `/api/*` and `/live/*` to the Render backend (`web/next.config.ts`), so CORS is not required in production. The backend serves OpenF1 historical data (2023 onwards); live mode is a clearly labelled **SIMULATED LIVE** replay.

## Part A: Backend on Render

1. Render dashboard → **New** → **Blueprint** (recommended) → connect `piyyushkumar27/apex-telemetry-dashboard` → it reads `render.yaml` at the repo root. *(Or **New → Web Service** and enter the values below by hand.)*
2. Root directory: leave empty (the backend is at the repo root).
3. Build command: `pip install -r requirements.txt`
4. Start command: `uvicorn api.main:app --host 0.0.0.0 --port $PORT`
5. Environment variables (all non-secret; the blueprint already sets them):

   | Name | Value | Notes |
   | --- | --- | --- |
   | `PYTHON_VERSION` | `3.13.4` | |
   | `DATA_SOURCE` | `openf1` | no account needed |
   | `APEX_CACHE_DIR` | `/tmp/apex-cache` | Render's disk is ephemeral |
   | `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | not needed in production (see above) |

   **Do not add `OPENF1_USERNAME` or `OPENF1_PASSWORD`.** Those switch on the optional paid real-time source. They must stay unset on the deployed service.
6. Health check path: `/health`
7. Deploy, then copy the service URL (for example `https://apex-telemetry-api.onrender.com`).
   Open `<that URL>/health` in a browser; it should return a small JSON body.

## Part B: Frontend on Vercel

1. Vercel dashboard → **Add New… → Project** → import the same repository.
2. **Root Directory:** `web`
3. Framework preset: Next.js (auto-detected). Build command and output: leave the defaults.
4. Environment variables:
   - `API_URL` = the Render URL from Part A (for example `https://apex-telemetry-api.onrender.com`). Server-side only, not exposed to the browser.
   - `NEXT_PUBLIC_LIVE_WS_URL` = the same host with `wss://` (for example `wss://apex-telemetry-api.onrender.com`). This is public and not a secret. It is needed because Vercel rewrites do not proxy WebSocket connections (the replay panel uses a WebSocket). If you skip it, everything except the replay/live panel still works.
5. Deploy and copy the Vercel URL.

> The repo also has `pages.yml` (GitHub Pages static export). A static export has no backend, so API calls fail there. Use the Vercel site as the real deployment, and consider disabling the Pages workflow.

## Part C: Wire up

1. GitHub → repository **Settings → Secrets and variables → Actions → New repository secret**:
   name `RENDER_BACKEND_URL`, value = the Render URL (no `/health`, no trailing slash needed).
2. **Actions → keep-alive → Run workflow** once. The log should say "Backend is up."
   The schedule then pings every ~14 minutes. Limits: GitHub can delay scheduled runs, and it disables scheduled workflows on public repos after 60 days without repo activity; re-enable it if that happens.
3. Open the Vercel URL in a fresh incognito window.

## Part D: Post-deploy checklist

- [ ] Live frontend loads and shows a chart within ~60 s on first visit
- [ ] One lap comparison works end-to-end
- [ ] One tyre-degradation chart works end-to-end
- [ ] The "Waking the analysis backend" banner appears when the backend is asleep (wait 20 minutes with keep-alive off, or suspend the Render service, then reload)
- [ ] The "SIMULATED LIVE" label is visible on the replay feature, and the replay panel connects (needs `NEXT_PUBLIC_LIVE_WS_URL`)
- [ ] No secret in the client bundle: after a local `npm run build`, run
      `grep -rIl "OPENF1_PASSWORD\|OPENF1_USERNAME" web/.next` (should print nothing)
- [ ] The paid real-time source is OFF: `<Render URL>/live/status` reports it as not configured

## Known limits and TODOs

- **Static fallback data: not included.** The repo contains no exported computed outputs (only screenshots), and none were invented. To add it later, save real API responses for 2 or 3 sessions under `web/public/fallback/` and render them while the API is waking.
- **Cold start:** Render's free tier sleeps after about 15 minutes idle and takes 30 to 60 s to wake. The frontend shows a banner, times out after 75 s and retries gateway and network errors up to 4 times. If Vercel's proxy times out first, you will see a 504 and the retry takes over; check this once on a cold backend.
- **Rate limits:** the backend calls OpenF1's free API at most once per ~2.05 s. A public site can exhaust this under heavy use; caches help but are per-instance and reset on restart.
- **Debt not fixed here:** API paths such as `/analysis/*` are public and unauthenticated.
