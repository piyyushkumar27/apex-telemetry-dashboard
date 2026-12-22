# Deploy summary

## Files changed and why
- `render.yaml`: kept build/start/health check; added `DATA_SOURCE`, `APEX_CACHE_DIR`, `CORS_ORIGINS` (localhost only). `OPENF1_USERNAME` / `OPENF1_PASSWORD` are deliberately not defined.
- `api/main.py`: `CORS_ORIGINS` default changed from `*` to localhost origins.
- `api/cache.py`, `src/data_openf1.py`: cache dir configurable via `APEX_CACHE_DIR` (default unchanged: `cache/`). Analysis logic untouched.
- `web/next.config.ts`: `API_URL` normalised (trailing slash), warning on Vercel when unset.
- `web/src/app/page.tsx`: fetch wrapper with 75 s timeout, up to 4 attempts with backoff, wake-up events.
- `web/src/app/wake-banner.tsx` (new), `layout.tsx`: "Waking the analysis backend" banner.
- `web/src/app/live-panel.tsx`: optional `NEXT_PUBLIC_LIVE_WS_URL` override for the WebSocket.
- `web/.env.example`, `.gitignore`: documented env vars; ignore `.env*`, `web/.vercel`, `web/out`.
- `web/package.json`: `npm test` uses `--passWithNoTests` (no web tests exist).
- `.github/workflows/ci.yml`: backend job installs Node deps (crest tests need them).
- `.github/workflows/keep-alive.yml` (new): every 14 min plus manual; uses the `RENDER_BACKEND_URL` secret, exits 0 if unset.
- `DEPLOY.md`, `DEPLOY_DISCOVERY.md`, `DEPLOY_SUMMARY.md`, `README.md` (Deployment section only).

## Commands run (exit codes)
- `python -m pytest -q`: 0 (46 passed)
- `npm ci`: 0; `npm run lint`: 0; `npm test`: 0; `npm run build`: 0
- YAML parse of `render.yaml` and all workflows: ok
- grep of `web/.next` for `OPENF1_USERNAME`/`OPENF1_PASSWORD`: no matches; `.env` is git-ignored.

## TODOs / not done
- Static fallback data: not created (the repo has no precomputed outputs; none invented).
- Live URLs in README: `TODO: add live URLs after deploy`.
- Verify after deploy: WebSocket through Vercel, and the 504 behaviour on a cold backend.
- `pages.yml` static export has no backend; consider disabling it.
- Could not create Render/Vercel accounts or deploy.
- Changes are not pushed (see below).

## Confirmations
No analysis logic (resampling, OLS tyre fits, fuel correction, lap comparison, pit strategy) or computed result was changed. No secrets or `.env` files added. The paid live source stays off and the SIMULATED LIVE label is untouched.
