# Presentation Weak Points Summary

## Status of the 5 weak points
1. **README opens with methods/assumptions before any result; no screenshot embedded** — **Resolved** (merged in PR #15). `README.md` now opens with the title, live Vercel & Render links, 3 numbered headline findings with sourced numbers from `analysis/SUMMARY.md`, and an embedded dashboard screenshot (`docs/screenshots/final_hero_1440.png`). Methods, crests, and free-host caveats are collapsed inside `<details>`.
2. **`Live URLs: TODO: add live URLs after deploy` in Deployment section** — **Resolved** (verified via grep: no `Live URLs: TODO` remains in `README.md` or `DEPLOY.md`). Replaced with `https://apex-telemetry-dashboard.vercel.app` and `https://apex-telemetry-api.onrender.com/health`.
3. **Missing `KEY_FINDINGS.md`** — **Resolved** (merged in PR #15). `KEY_FINDINGS.md` provides a one-screen summary of findings with exact sources and "What this cannot tell you", linked from `README.md`.
4. **Cold-start UX live verification** — **TODO (verify in a browser)**: this sandbox restricts outbound internet to GitHub and package registries, so I could not open `https://apex-telemetry-dashboard.vercel.app` or `https://apex-telemetry-api.onrender.com/live/status` directly. Check in a fresh incognito window:
   - [ ] Cold-start banner (`Waking the analysis backend`) appears while Render wakes
   - [ ] A session loads within ~60 s after waking
   - [ ] `SIMULATED LIVE` remains visible on replay
   - [ ] `/live/status` reports the paid live source as off
5. **Polish & car-icon changes status** — **Merged on `main`**:
   - Visual polish pass (`web/src/lib/driverColors.ts`, 3-step cockpit surface system, `tabular-nums` typography, restyled wake banner): PR #14 & PR #16
   - Original generic `CarIcon` SVG component wired into `DriverIdentity`: PR #17 & PR #18

## Numbers used & exact sources
All figures in `README.md` and `KEY_FINDINGS.md` come verbatim from `analysis/SUMMARY.md`:
- Bahrain Q `VER`–`SAR`: official gap `−1.591 s`, aligned segment sum `−1.921 s`, residual `+0.330 s`, largest segment `0.269 s`, prior spikes `±0.7–0.9 s` (`analysis/SUMMARY.md` Executive verdict & §1).
- Phase stability: acceleration largest in `4/5` tested pairs, stable across 15/25/40 bins in `4/5` pairs (`analysis/SUMMARY.md` §1).
- Tyre degradation (`MIN_STINT_LAPS = 12`, `+0.030 s/lap` fuel assumption, `2,000`-replicate bootstrap): Bahrain Hard − Soft `+0.002 s/lap` `[−0.037, +0.036]` (`n=34/9`); Australia Hard − Medium `−0.030 s/lap` `[−0.058, −0.007]` (`n=22/3`, crosses zero at `0.06` `[−0.060, +0.029]`); Italy Hard − Medium `−0.020 s/lap` `[−0.119, +0.054]` (`n=23/6`) (`analysis/SUMMARY.md` §2).
- Strategy validation: `4/9` (`44.4%`, Wilson 95% CI `[18.9%, 73.3%]`) across `20` sampled 2024 races; fixed `22 s` pit loss (`analysis/SUMMARY.md` §3).
- Status exclusions: Bahrain `0`, Saudi `40`, Australia `42`, Japan `626`, Monaco `790` laps (`analysis/SUMMARY.md` §3).

## Confirmation
- **Documentation only in this commit.** No code, analysis logic, API calls, env vars, `next.config.ts` rewrites, or computed values were changed.
