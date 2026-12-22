# README Rework Summary

## Files changed
- **`README.md`** — rewritten top screen to be findings-first (live links, 3 numbered headline findings with real numbers, embedded screenshot `docs/screenshots/final_hero_1440.png`, 1-line "How it works", and collapsed `<details>` for Methods & limitations, crests, and free-host caveats). Kept `SIMULATED LIVE`, unofficial disclaimer, and replaced deployment links with the real Vercel & Render URLs.
- **`KEY_FINDINGS.md`** — new one-screen findings summary with source links and "What this cannot tell you".
- **`README_REWORK_SUMMARY.md`** — this summary.

## Numbers used & exact sources
Every figure comes verbatim from `analysis/SUMMARY.md`:
- Bahrain Q `VER`–`SAR`: official gap `−1.591 s`, aligned segment sum `−1.921 s`, residual `+0.330 s`, largest segment `0.269 s`, previous cancelling spikes `±0.7–0.9 s` (`analysis/SUMMARY.md` Executive verdict & §1).
- Phase stability: acceleration largest in `4/5` tested pairs, stable across 15/25/40 bins in `4/5` pairs; Japan flips from braking (15 bins) to acceleration (25/40 bins) (`analysis/SUMMARY.md` §1).
- Tyre degradation: `MIN_STINT_LAPS = 12`, fuel correction `+0.030 s/lap`, `2,000`-replicate bootstrap; Bahrain Hard − Soft `+0.002 s/lap` (`[−0.037, +0.036]`, `n=34/9`), Australia Hard − Medium `−0.030 s/lap` (`[−0.058, −0.007]`, `n=22/3`, crosses zero at `0.06` `[−0.060, +0.029]`), Italy Hard − Medium `−0.020 s/lap` (`[−0.119, +0.054]`, `n=23/6`) (`analysis/SUMMARY.md` §2).
- Strategy validation: `4/9` (`44.4%`, Wilson 95% CI `[18.9%, 73.3%]`) across `20` sampled 2024 races; fixed `22 s` pit loss (`analysis/SUMMARY.md` §3).
- Status exclusions: Bahrain `0`, Saudi `40`, Australia `42`, Japan `626`, Monaco `790` laps (`analysis/SUMMARY.md` §3).

## TODOs
- None. All numbers verified directly from `analysis/SUMMARY.md`.

## Confirmation
- **No code, analysis logic, model outputs, or deployed configs were modified.** Documentation only.
