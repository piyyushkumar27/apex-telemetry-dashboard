'use client';
/* Tyre degradation: fitted slope + CI band, per-stint eligibility, and the existing
 * fuel-correction sweep. All arithmetic and thresholds come from the findings payload. */
import { FuelSensitivityChart, SlopeChart } from '../../app/findings-view';
import type { StintKey } from './types';

const num = (value: unknown, digits = 4) => (Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : '—');

export default function TyresCard({findings,error,selected}:{findings?:any;error?:string;selected:StintKey|null}) {
  if (error) return <div className="st-error"><b>Degradation unavailable</b><span>{error}</span></div>;
  if (!findings) return null;
  const tyres = findings.tyres;
  if (!tyres) return <div className="st-empty"><b>No tyre payload</b><span>The findings response contained no tyre analysis for this session.</span></div>;

  const fits: any[] = tyres.stints ?? [];
  const flagged: any[] = tyres.negative_slope_stints ?? [];
  const excluded = tyres.excluded ?? {};
  const minimum = Number(tyres.minimum_laps_per_stint ?? 12);
  const match = (row: any) => selected && String(row.driver) === selected.driver && String(row.stint) === selected.stint;
  const selectedFit = selected ? fits.find(match) : undefined;
  const selectedFlagged = selected ? flagged.find(match) : undefined;
  const bars = fits.slice(0, 5);

  return (
    <>
      <div className="st-eligibility">
        <span data-ok={fits.length > 0}>
          Eligible fits <b>{fits.length}</b> · rule <b>≥{minimum} clean laps</b> and <b>≥3</b> tyre ages
        </span>
        <span data-flagged={flagged.length > 0}>
          Negative slope excluded <b>{flagged.length}</b> <span className="st-faint">confounded by fuel, track evolution and pace management</span>
        </span>
        <span>
          Clean laps <b>{excluded.used ?? 0}/{excluded.total ?? 0}</b> used · stints too short <b>{excluded.stints_excluded_too_few_laps ?? 0}</b> · few tyre ages <b>{excluded.stints_excluded_insufficient_age_range ?? 0}</b>
        </span>
        {selected && (selectedFit ? (
          <span data-ok="true">
            Selected <b>{selected.driver} stint {selected.stint}</b> · <b>{selectedFit.laps}/{minimum}</b> clean laps · slope <b>{num(selectedFit.slope_s_per_lap)}</b> s/lap · 95% CI [{num(selectedFit.ci95_low)}, {num(selectedFit.ci95_high)}]
          </span>
        ) : (
          <span data-flagged="true">
            Selected <b>{selected.driver} stint {selected.stint}</b> {selectedFlagged ? 'has a negative slope and is excluded from degradation comparisons' : `is not an eligible fit (under ${minimum} clean laps or fewer than 3 tyre ages)`}
          </span>
        ))}
      </div>

      {bars.length > 0 && (
        <div className="st-bars" aria-label="Clean laps per eligible stint">
          {bars.map((row, index) => {
            const laps = Number(row.laps) || 0;
            const ratio = Math.min(1, laps / (minimum * 1.4));
            const below = laps < minimum;
            return (
              <div className="st-bar" data-status={below ? 'below' : 'ok'} key={`${row.driver}-${row.stint}-${index}`}>
                <span>{row.driver} · {String(row.compound || '?')[0]}</span>
                <i><b style={{ width: `${Math.max(4, ratio * 100)}%` }}/></i>
                <em>{laps}/{minimum} laps</em>
              </div>
            );
          })}
        </div>
      )}

      <SlopeChart tyres={tyres}/>
      <div style={{ marginTop: 14 }}>
        <FuelSensitivityChart tyres={tyres}/>
      </div>
      <p className="st-note" style={{ marginTop: 10 }}>
        Headline fits use the fixed <b>{num(tyres.fuel_burn_benefit_s_per_lap, 3)} s/age-lap</b> fuel assumption; the sweep above reruns the same fit at 0.02/0.03/0.04/0.06 s/lap and flags sign flips. Inference is stint-level bootstrap.
      </p>
    </>
  );
}
