# Completion report

## Active data provider

OpenF1 is the default provider, selected by `DATA_SOURCE = "openf1"` in `src/config.py`; FastF1 remains an optional backend. The dashboard's OpenF1 path requires no credentials and limits seasons to 2023 onward. The HTTP client uses URL-keyed disk caching, Streamlit caching, timeouts, a 2.05-second inter-request interval (under the documented 3/sec and 30/min free limits), and bounded retry/backoff for 429 and 5xx responses.

## Monaco 2024 validation (VER vs LEC)

| Session | VER fastest | LEC fastest | Lap |
| --- | ---: | ---: | --- |
| Qualifying | 1:10.567 | 1:10.270 | VER 24; LEC 25 |
| Race | 1:14.569 | 1:15.162 | VER 58; LEC 71 |

OpenF1 session keys: 9519 (Qualifying), 9523 (Race). The Streamlit app was exercised against both sessions with VER and LEC selected; each rendered the above lap times with no runtime exceptions. Selected fastest-lap telemetry contained 267/270 samples in Qualifying and 278/274 in Race (VER/LEC). Integrated totals were 3242.2/3261.0 m and 3256.3/3252.1 m respectively; the app rescales each selected pair to a common distance for comparison.

Tyre data mapping showed all-soft qualifying runs with distinct run/stint numbers preserved. Race mapping showed VER MEDIUM laps 1–51 then HARD 52–78, and LEC's main recorded stint HARD 1–78. API discrepancies handled: some `/stints` rows have `lap_end=0` and are ignored; Monaco's `/pit` returned a lap-1 pre-start pit-lane visit with `lane_duration=2372.6s`, which is excluded from pit-stop mapping. OpenF1 doesn't provide FastF1's deleted/accuracy/track-status fields or corner numbers, so safe defaults are used and corner markers are skipped. Car/location sampling is about 3.7 Hz.

## Verification

- `python -m compileall -q app.py src tests` passed.
- `python -m pytest -q`: **17 passed** (mocked HTTP and synthetic data; tests do not call OpenF1).
- Streamlit `AppTest`: Monaco Qualifying and Race rendered with VER/LEC; **zero runtime exceptions**.

## Remaining simplifications

- Full-field race replay remains a labeled placeholder; fastest-lap replay has a time slider rather than reliable continuous Plotly Play/Pause.
- Lap story doesn't cross-highlight map/telemetry interactively; some decorative drawing/count-up animations are omitted.
- OpenF1 cannot supply corner annotations, FastF1 validity flags, or high-rate telemetry precision. Tyre regression's 0.03 s/lap fuel adjustment remains approximate.
- Historical availability, fields and public rate limits are controlled by OpenF1 and may change.
