# Deploy discovery (read from code, not assumed)

Repo state inspected: `main` @ ba5c24e.

## Layout
- Backend: `api/` (`main.py`, `cache.py`, `demo.py`, `live.py`, `live_routes.py`), `analysis/`, `src/`, `shared/analysis-sections.json`, `requirements.txt`, `render.yaml` at repo root.
- Frontend: `web/` (Next.js 15, React 19, TypeScript, Tailwind 4).
- Workflows: `.github/workflows/ci.yml`, `pages.yml` (static export, no backend).
- Tests: `tests/` (pytest, 8 files). `web/` has a vitest script but no test files.

## Backend
- Entry: `uvicorn api.main:app --host 0.0.0.0 --port $PORT`; health endpoint `/health` exists.
- Env vars read: `CORS_ORIGINS`, `DATA_SOURCE` (default `openf1`), `OPENF1_USERNAME` / `OPENF1_PASSWORD` (optional paid live source; secrets), `APEX_CACHE_DIR` (added in this change).
- No precomputed outputs exist in the repo, so no static fallback data could be produced without inventing numbers.

## Frontend
- Calls the backend with same-origin `/api/*` and `/live/*`, rewritten in `web/next.config.ts` to the server-side env var `API_URL` (the repo's existing name; the task text called it `BACKEND_URL`).
- Live panel opens a WebSocket to `/live/...`; Vercel rewrites are not expected to proxy WebSocket upgrades, so `NEXT_PUBLIC_LIVE_WS_URL` was added as an override (to be verified after deploy).

## Gaps found
- `npm test` failed with "No test files found" (would fail CI).
- Python tests for team crests shell out to Node and need `web/node_modules`; CI backend job did not install it.
- CORS default was `*`; cache directory was relative and not configurable.
- `.gitignore` did not cover `.env*`.
