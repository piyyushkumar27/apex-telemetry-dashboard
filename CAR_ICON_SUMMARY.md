# Car Icon Summary

## Files changed
- **`web/src/components/CarIcon.tsx`** — original generic top-down open-wheel race car SVG component accepting `color` (defaults to `NEUTRAL_DRIVER_COLOR` from `web/src/lib/driverColors.ts`), `size` (default `20`), `label` (sets `role="img"` + `aria-label`; omits and sets `aria-hidden="true"` when decorative), and `className`.
- **`CAR_ICON_SUMMARY.md`** — this summary.

## Original geometry confirmation
The SVG in `web/src/components/CarIcon.tsx` is original geometric primitives authored in-repo (not a traced or copied team mark, logo, livery, helmet, or likeness).

## Confirmation
- **Presentation only.** No API calls, data fetching, analysis logic, env vars, `next.config.ts` rewrites, or computed values were changed.
- No new dependencies added.
- Cold-start wake banner copy, `SIMULATED LIVE` label, and unofficial disclaimer remain intact.
- Snapshot updates: none required.

## Verification exit codes
- `cd web && npm run lint` (`tsc --noEmit`) → **exit 0**
- `cd web && npm test` (`vitest run --passWithNoTests`) → **exit 0** (no frontend test files present)
