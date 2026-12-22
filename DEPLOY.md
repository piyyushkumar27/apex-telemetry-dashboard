# Deploy Apex Telemetry (Vercel + Render)

This repository contains a Next.js frontend in `web/` and a FastAPI backend at the repository root. GitHub Actions checks the code; it does not host the site.

## 1. Deploy the API on Render

1. In Render, choose **New → Blueprint** and select this repository and the branch you want to deploy (normally `main`). Render reads the root `render.yaml`.
2. Wait for the `apex-telemetry-api` service to finish deploying. The service must have a public HTTPS URL, for example `https://apex-telemetry-api.onrender.com`.
3. Check `https://YOUR-RENDER-API/health`. It should return JSON containing `"status":"ok"`.
4. Then check `https://YOUR-RENDER-API/schedule?year=2024`. It should return a JSON event list. A 502 here means the API cannot currently fetch from OpenF1; it is separate from the frontend deployment.

## 2. Deploy the frontend on Vercel

1. In Vercel, **Add New → Project** and import this repository.
2. Set **Root Directory** to `web` (leave “Include files outside the root directory” enabled if Vercel displays that option; the frontend does not require it for normal Next builds).
3. Select the Next.js framework preset. Use `npm ci` for install and `npm run build` for build.
4. In **Project Settings → Environment Variables**, add:
   - Name: `API_URL`
   - Value: the Render API origin, e.g. `https://apex-telemetry-api.onrender.com` (no trailing slash and no `/api` path)
   - Apply to Production and Preview as needed.
5. Deploy or redeploy the selected branch. Vercel will rebuild on future pushes to that connected branch.

`web/next.config.ts` proxies browser `/api/*` requests server-side to `API_URL`. The `VERCEL` fallback uses the Render service name in `render.yaml`, but explicitly setting `API_URL` is recommended—especially if your Render URL differs.

## 3. Verify the public site

Open the Vercel deployment. In browser DevTools → Network, confirm `/api/schedule?year=2024` returns HTTP 200 with an `events` array. If `/health` works but `/schedule` returns 502, the deployment wiring is working and the remaining issue is upstream OpenF1 availability/rate limits.

## Free-plan note

Render free web services can sleep when idle and take time to wake. This project does not include a scheduled keep-alive ping: it would only mask the free-plan idle behavior and is not an uptime guarantee. Use an always-on plan if the public demo needs reliable availability.
