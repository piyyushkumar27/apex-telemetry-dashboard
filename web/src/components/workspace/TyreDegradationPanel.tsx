'use client';
/* Tyre degradation: fitted slope + CI band, eligibility feedback, and the existing
 * fuel-correction sensitivity strip. No arithmetic is re-implemented here. */
import { FuelSensitivityChart, SlopeChart } from '../../app/findings-view';
import type { StintKey } from './StintGantt';

const num = (value: unknown, digits = 4) => (Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : 'n/a');

export default function TyreDegradationPanel({findings,error,selected}:{findings?:any;error?:string;selected:StintKey|null}) {
  if (error) return <div className="pw-empty">Findings unavailable: {error}</div>;
  if (!findings) return <div className="pw-empty">Computing degradation fits and the fuel-correction sweep.</div>;
  const tyres = findings.tyres;
  if (!tyres) return <div className="pw-empty">No tyre payload was returned for this session.</div>;
  const fits: any[] = tyres.stints ?? [];
  const flagged: any[] = tyres.negative_slope_stints ?? [];
  const excluded = tyres.excluded ?? {};
  const match = (row: any) => selected && String(row.driver) === selected.driver && String(row.stint) === selected.stint;
  const selectedFit = selected ? fits.find(match) : undefined;
  const selectedFlagged = selected ? flagged.find(match) : undefined;

  return (
    <>
      <div className="pw-eligibility">
        <span>eligible stints <b>{tyres.candidate_degradation_stints ?? 0}</b> · rule <b>≥{tyres.minimum_laps_per_stint ?? 12} clean laps</b>, <b>≥3</b> tyre ages</span>
        <span data-flagged={flagged.length > 0}>negative slope — excluded <b>{flagged.length}</b></span>
        <span>excluded laps <b>{excluded.excluded ?? 0}/{excluded.total ?? 0}</b> · too short <b>{excluded.stints_excluded_too_few_laps ?? 0}</b> · few ages <b>{excluded.stints_excluded_insufficient_age_range ?? 0}</b></span>
        {selected && (selectedFit
          ? <span>selected <b>{selected.driver} #{selected.stint}</b> · slope <b>{num(selectedFit.slope_s_per_lap)}</b> · 95% CI [<b>{num(selectedFit.ci95_low)}</b>, <b>{num(selectedFit.ci95_high)}</b>] · n=<b>{selectedFit.laps}</b></span>
          : <span data-flagged="true">selected <b>{selected.driver} #{selected.stint}</b> {selectedFlagged ? 'has a negative slope — excluded from degradation comparisons' : 'is not an eligible fit (under 12 clean laps or fewer than 3 tyre ages)'}</span>)}
      </div>
      <SlopeChart tyres={tyres}/>
      <FuelSensitivityChart tyres={tyres}/>
      <div className="pw-note">
        Fuel correction held at {num(tyres.fuel_burn_benefit_s_per_lap, 3)} s/age-lap for the headline fit; the strip above re-runs the same fit at 0.02/0.03/0.04/0.06. Bootstrap inference is stint level.
      </div>
    </>
  );
}
