# Key Findings — OpenF1 2024

*All numbers below are sourced directly from [`analysis/SUMMARY.md`](analysis/SUMMARY.md) and the exported JSON snapshots in `analysis/`. No invented figures.*

## 1. Normalized-distance alignment fixes qualifying segment spikes (descriptive)
- **Claim:** Mapping each driver's integrated cumulative distance to a shared `[0, 1]` lap fraction eliminates the earlier ±0.7–0.9 s cancelling neighbor spikes.
- **Numbers:** Bahrain Q (`VER` vs `SAR`): official gap **−1.591 s**, aligned segment sum **−1.921 s**, residual **+0.330 s**, largest single segment **0.269 s**. Acceleration is the largest phase in **4 of 5** tested pairs (braking in **1 of 5**, Italy `LEC` vs `PIA`), and the largest phase is stable across 15/25/40 bins in **4 of 5** pairs (Japan `VER` vs `PER` flips from braking at 15 bins to acceleration at 25/40).
- **Source:** `analysis/SUMMARY.md` §1 (`findings-bahrain-2024.json`, `findings-robustness-check.json`).

## 2. Tyre compound differences are mostly inconclusive
- **Claim:** After enforcing a 12-clean-lap minimum (`MIN_STINT_LAPS = 12`) and excluding negative (confounded) fitted slopes, no broad compound ranking survives.
- **Numbers:**
  - **Bahrain (Hard − Soft, 0.03 s/lap fuel assumption):** **+0.002 s/lap**, 95% CI **[−0.037, +0.036]** (`n = 34 / 9`) — no clear difference.
  - **Australia (Hard − Medium, 0.03 s/lap):** **−0.030 s/lap**, 95% CI **[−0.058, −0.007]** (`n = 22 / 3`), but the CI crosses zero at 0.06 s/lap (**[−0.060, +0.029]**) — fuel-assumption sensitive.
  - **Italy (Hard − Medium, 0.03 s/lap):** **−0.020 s/lap**, 95% CI **[−0.119, +0.054]** (`n = 23 / 6`) — no clear difference.
  - **Saudi Arabia & Japan:** not estimable at 0.03 s/lap after status/slope filtering (`626` SC/red-flag laps excluded in Japan).
- **Source:** `analysis/SUMMARY.md` §2 (`findings-robustness-check.json`).

## 3. Leave-one-race-out pit-strategy validation is descriptive only
- **Claim:** Across 20 sampled 2024 races, strict dry/status filtering leaves 9 eligible holdouts — meeting the 8-race floor, but with wide uncertainty.
- **Numbers:** **4 / 9 (44.4%)** agree with the winner's stop count or field mode, Wilson 95% CI **[18.9%, 73.3%]**.
- **Source:** `analysis/SUMMARY.md` §3 (`findings-validation.json`).

## 4. Data artefacts corrected in the pipeline
- **Claim:** Earlier zero safety-car/red-flag exclusions came from a hardcoded green `TrackStatus="1"` bug and a substring match that read `CHEQUERED FLAG` as a red flag.
- **Numbers:** Real timestamp-joined status exclusions: Bahrain `0`, Saudi `40`, Australia `42`, Japan `626`, Monaco `790` laps excluded.
- **Source:** `analysis/SUMMARY.md` Executive verdict & §3.

---

## What this cannot tell you
- **No causal or population-level claims:** qualifying attribution uses one selected lap per driver across five non-random pairs with residuals of **0.055–0.330 s** (no GPS-map registration).
- **No reliable tyre compound ranking:** fuel correction (+0.030 s/lap default) is an assumption, negative slopes are confounded by track evolution/fuel/pace management, and sample sizes shrink sharply after filtering.
- **No strong predictive strategy model:** one-season (2024), 9-race validation uses a fixed **22 s** pit loss, linear wear, equal compound baseline pace, and no traffic or undercut modelling.
- **Not official Formula 1 data:** Apex Telemetry is an unofficial fan-made project using historical OpenF1 data. Replay mode is labelled **SIMULATED LIVE**.
