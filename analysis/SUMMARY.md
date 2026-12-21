# Findings validity review — OpenF1 2024

**Status:** revised, computed against loaded OpenF1 data. Snapshot files: `findings-bahrain-2024.json` (full Bahrain Findings payload) and `findings-robustness-check.json` (five qualifying pairs and five tyre-race summaries). The last strategy validation was requested on the 2024 Bahrain session; its 20-race corpus is sampled across the 2024 calendar. Sample sizes are still small for broad generalization.

## Executive verdict

- **Strongest result:** the previous qualifying segment spikes are materially reduced by normalizing each driver's integrated cumulative distance to a common 0–1 lap fraction. The largest segment in Bahrain falls to 0.269 s (from the previously observed ±0.7–0.9 s cancelling neighbors). This is a meaningful alignment correction, not evidence that the resulting phase attribution is exact: residuals remain, and the approach has no GPS-map matching or repeated-lap uncertainty.
- **Qualifying phase result: weak/moderately stable descriptively.** The largest absolute phase is unchanged across 15/25/40 bins in 4 of 5 tested driver pairs. Japan changes from braking at 15 bins to acceleration at 25/40. Acceleration is largest in 4/5 pairs, braking in 1/5. This is a small, selected set, including one race-session pair, not a population-level claim.
- **Tyre compound result: mostly inconclusive.** Raising the minimum to 12 laps and excluding negative fitted slopes substantially reduces the comparison sample. Bahrain, Saudi Arabia, Japan and Italy do not establish a compound difference (or do not have enough independent stints). Australia has a bootstrap contrast at the 0.02–0.04 s/lap fuel assumptions, but the interval includes zero at 0.06; it is therefore assumption-sensitive, not a robust general finding.
- **Strategy result: descriptive only.** 9 of 20 races pass the dry/status filters; 4/9 agree with the winner's stop count or the field mode (44.4%, Wilson 95% CI 18.9%–73.3%). It meets the mechanical minimum of 8 races, but uncertainty is wide and this one-season, 2024 validation is not independent evidence across seasons.
- **Observed data artefacts corrected:** OpenF1's prior lap loader assigned `TrackStatus="1"` to every lap; that manufactured a green-flag record and caused a zero exclusion count. It now joins track-status and race-control events to lap time intervals and leaves status missing when not observed. `CHEQUERED FLAG` was also accidentally parsed as a red flag by a substring match; that false positive is fixed with word-boundary matching.

## 1. Qualifying attribution

### Method changes

Each car's cumulative distance (integrated from that driver's speed/time samples) is independently mapped to the same normalized lap fraction, `[0,1]`. Lap-time deltas are interpolated at shared segment boundaries. This addresses different integrated-distance scales and the visible pairwise spikes without asserting that coordinates are precisely registered to one track reference. If corner distance is available, it is scaled to the same normalized axis; otherwise equal-distance mini-sectors are used. The official lap gap is **not** forced to equal the telemetry segment total; the residual remains explicit.

For each pair, the calculation is repeated at 15, 25 and 40 segments. “Stable” below means only that the largest absolute phase remains the same for those three binnings.

| Session / pair (Driver 1 vs 2) | Official gap (s) | Aligned segment sum (s) | Residual (s) | Largest phase | 15/25/40 stable? |
|---|---:|---:|---:|---|---|
| Bahrain Q, VER–SAR | -1.591 | -1.921 | +0.330 | Acceleration | Yes |
| Saudi Q, VER–PER | -0.335 | -0.480 | +0.145 | Acceleration | Yes |
| Australia Race, VER–LEC | +3.302 | +3.200 | +0.102 | Acceleration | Yes |
| Japan Q, VER–PER | -0.066 | -0.321 | +0.255 | Acceleration at 25/40; braking at 15 | **No** |
| Italy Q, LEC–PIA | +0.025 | +0.080 | -0.055 | Braking | Yes |

All five were computable. Acceleration is the largest absolute phase in four; braking is largest in Italy. Four of five retain the same largest phase under the segment-count sensitivity. The Japanese pair is explicitly bin-sensitive. The selected pairs are not random; these counts should not be treated as an inferential proportion.

### Signed and absolute phase shares

For Bahrain VER–SAR, absolute shares are acceleration 60.6%, braking 33.4%, cornering 5.9%. Net-signed shares are acceleration 68.8%, braking 37.9%, cornering -6.7%. Signed shares divide each phase's signed delta by the **net** segment sum; negative means that phase offsets the net loss. These can exceed 100% in magnitude or be negative when phases cancel. Absolute shares instead divide magnitudes by the sum of all phase magnitudes and therefore sum to 100%, but hide direction/cancellation. In Saudi, acceleration's signed share is 176.3% because braking and cornering offset it; absolute acceleration share is 69.8%.

### Caveat

Rescaled cumulative distance is a better shared coordinate than raw driver-specific distance, but it is not a GPS nearest-point registration. The selected telemetry laps may have different line choices, sampling gaps, and integrated-speed error. Residuals (0.055–0.330 s in this set) show the decomposition is not an exact reconstruction of official lap timing. Phase labels inherit the documented brake/throttle/speed-derivative thresholds.

## 2. Tyre degradation

### Method changes

- Named minimum: `MIN_STINT_LAPS = 12` clean laps with at least three distinct tyre ages.
- Negative per-stint slopes are explicitly labelled **“likely confounded by track evolution, fuel and pace management”** and excluded from degradation comparisons and strategy training rates.
- Fuel correction sensitivity reruns the compound bootstrap at 0.02, 0.03, 0.04 and 0.06 s per tyre-age lap.
- A pooled OLS control includes tyre age, global lap number, and driver/compound fixed effects. Lap number is only a proxy for track evolution; it is an associational sensitivity, not a causal estimate. If age and lap number are rank-deficient, the control is reported unavailable.

| 2024 race (not Monaco) | Fitted stints | Positive candidate stints | Negative/confounded | Track-status SC/red-flag laps excluded | Compound comparison at 0.03 s/lap |
|---|---:|---:|---:|---:|---|
| Bahrain | 47 | 43 | 4 | 0 | Hard − Soft: +0.002 s/lap, 95% CI [-0.037, +0.036], n=34/9 — no clear difference |
| Saudi Arabia | 22 | 5 | 17 | 40 | Not estimable at 0.03: insufficient positive-slope compound groups |
| Australia | 37 | 25 | 12 | 42 | Hard − Medium: -0.030 s/lap, 95% CI [-0.058, -0.007], n=22/3 |
| Japan | 2 | 2 | 0 | 626 | Not estimable; status exclusions leave too few 12-lap stints |
| Italy | 41 | 29 | 12 | 0 | Hard − Medium: -0.020 s/lap, 95% CI [-0.119, +0.054], n=23/6 — no clear difference |

Across these five different circuits, 45/139 fitted stints have negative fuel-corrected slopes and are no longer treated as tyre degradation. (The five per-race fitted-stint totals sum to 149.) Saudi's high negative-slope fraction makes that sample especially confounded. Japan's 626 SC/red-flag laps are excluded from the clean-lap fit; only two qualifying stints remain.

#### Fuel sensitivity of the compound contrast

- **Bahrain (Hard − Soft):** +0.002 [−0.037, +0.036] at 0.02; +0.002 [−0.037, +0.036] at 0.03; +0.012 [−0.026, +0.049] at 0.04; +0.030 [−0.009, +0.071] at 0.06. Every interval includes zero: no clear difference across this range.
- **Australia (Hard − Medium):** -0.027 [−0.056, −0.004] at 0.02; -0.030 [−0.058, −0.007] at 0.03; -0.036 [−0.064, −0.014] at 0.04; -0.019 [−0.060, +0.029] at 0.06. The bootstrap interval excludes zero only through 0.04, then includes zero at 0.06. This is a fuel-assumption-sensitive single-race comparison with only 3 Medium stints in the base fit; do not generalize it.
- **Saudi:** not estimable at 0.02–0.04; a 0.06 comparison is possible only after more stints pass the non-negative-slope filter, so group composition changes with correction. Treat that as a sensitivity warning, not a stable effect.
- **Japan:** insufficient positive candidate stints at all four assumptions.
- **Italy:** interval includes zero at all four assumptions.

The controlled lap-number regression returns positive tyre-age coefficients in the four full-rank races, but it is only a proxy control and the per-race coefficient varies substantially (Bahrain ~0.169, Saudi ~0.069, Australia ~0.075, Italy ~0.093 s/lap; Japan is rank-deficient). This large divergence from ordinary per-stint slopes exposes confounding/model sensitivity; it is not a new “true” degradation rate. No broad compound ranking survives as a strong conclusion.

## 3. Strategy validation and race-condition exclusions

Race status is assigned from OpenF1 track-status and race-control events at their recorded timestamps, then joined to lap intervals. Tyre-cleaning excludes laps whose joined status contains codes 4–7 (safety car, red flag, VSC and VSC-ending). The observed verification is concrete: Bahrain has zero such laps, consistent with its loaded status timeline; Saudi excludes 40, Australia 42, Japan 626, and Monaco 790. A zero is therefore race-specific, not a missing unconditional exclusion rule. Red-flagged or wet/mixed-weather races are removed from the validation denominator; races must also have observable status/weather and at least 90% clear/green lap status.

For the Bahrain 2024 request, 20 2024 race meetings were inspected; 9 were eligible dry, mostly-green holdouts. Leave-one-race-out uses only other eligible races to fit each fold. Agreement is with the winner's stop count **or** the most common field stop count. Result: **4/9 (44.4%)**, Wilson 95% interval **[18.9%, 73.3%]**. The interval is wide; this meets the eight-race floor but is not strong predictive evidence.

Eligible races (agreement; safety-car tag; green-status share): Bahrain (no; no; 96.4%), Saudi Arabia (yes; yes; 90.9%), Emilia Romagna (yes; no; 100%), Hungary (no; no; 98.5%), Belgium (no; no; 97.8%), Netherlands (no; no; 100%), Italy (yes; no; 100%), Azerbaijan (yes; yes; 92.5%), Las Vegas (no; no; 100%). Safety-car races remain separately tagged; they pass the user's “mostly green” rule but should be interpreted cautiously.

Excluded races and observed reasons: Australia (89.8% green, below 90% threshold); Japan (red flag and 23.0% green); China (47.4% green); Monaco (red flag and 32.8% green); Canada (mixed weather and 77.0% green); Spain (mixed weather); Austria (mixed weather); United States (85.8% green); Mexico (88.6% green); São Paulo (red flag, mixed weather, 72.3% green); Abu Dhabi (87.8% green). Red-flagged and mixed-weather entries are listed, not silently folded into the agreement denominator.

### Limitation

OpenF1 status feed values are event- and timing-derived; our per-lap interval join can mark any lap overlapping a neutralization as excluded. Lap interval boundaries are approximate from lap-start timestamps and durations. Strategy is still a simplified one-/two-stop time objective with fixed 22 s pit loss, fitted linear wear, no compound baseline-pace differences, traffic or undercut. It has not been independently tuned on multiple seasons.

## Which earlier conclusions changed?

1. **Bahrain qualifying:** earlier raw-distance attribution had segment sum -1.619 s, residual +0.028 s, and conspicuous cancelling segment pairs around ±0.7–0.9 s. After per-trace normalized-distance alignment, segment sum is -1.921 s and residual +0.330 s; largest absolute segment is 0.269 s, largest phase remains acceleration at all three bin counts. The smaller spike pattern supports the alignment fix, but the larger residual weakens any claim that segments quantitatively reconstruct the official gap.
2. **Bahrain compounds:** the earlier six-lap fit compared 37 Hard vs 25 Soft stints and reported a much more negative contrast (-0.054 s/lap; interval included zero). The 12-lap, non-negative-slope fit compares 34 vs 9 and is near zero (+0.002; interval includes zero). The qualitative conclusion remains **no clear difference**, but the old point estimate and apparent breadth of support were not robust to eligibility/confounding rules.
3. **Strategy:** earlier small-corpus agreement results (for example 1/3 in Bahrain's adjacent-race set) are superseded by a calendar-spread 20-race candidate set and explicit status/weather filtering. The filtered 4/9 agreement is still uncertain (wide interval) but reaches the eight-race floor. Previously zero SC/red-flag exclusions reflected fabricated all-green `TrackStatus`, not verified clean conditions; that has been corrected.

## Strengths, weak points and artefacts

**Strengths:** identical-lap alignment test gives zero in every segment despite different distance scales; phase sensitivity is reported; negative tyre slopes are not called degradation; fuel sensitivity and a lap-number control are visible; SC/red-flag exclusion tests and observed counts now exercise the actual status path; strategy reports Wilson uncertainty and lists excluded races.

**Weak/inconclusive:** one selected lap per driver for qualifying; only five selected driver pairs; compound comparisons have few independent stints and remain fuel-sensitive; track evolution is only approximated by lap number; the strategy validation is one season and only 9 eligible folds.

**Data artefacts corrected:** the loader's hardcoded green status, chequered-flag substring being misread as red, raw driver-specific integrated distance, and silent zero neutralization exclusions. None of these corrections makes the remaining observational estimates causal.
