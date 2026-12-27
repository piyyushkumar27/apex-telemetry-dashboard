'use client';
/* Pit strategy matrix: fixed pit-loss model output plus the leave-one-race-out
 * agreement rate. Traffic and undercuts are not modelled and are labelled as such. */
const num = (value: unknown, digits = 1) => (Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : 'n/a');
const pct = (value: unknown) => (Number.isFinite(Number(value)) ? `${(Number(value) * 100).toFixed(1)}%` : 'n/a');

export default function StrategyMatrixPanel({findings,error}:{findings?:any;error?:string}) {
  if (error) return <div className="pw-empty">Findings unavailable: {error}</div>;
  if (!findings) return <div className="pw-empty">Computing the strategy model and held-out validation.</div>;
  const strategy = findings.strategy;
  if (!strategy?.available) {
    return (
      <>
        <div className="pw-empty">{strategy?.takeaway || 'No eligible dry, mostly-green held-out races for validation.'}</div>
        <div className="pw-note">Minimum {strategy?.minimum_conclusive_races ?? 8} eligible races are required before the agreement rate is called conclusive.</div>
      </>
    );
  }
  const plans: Record<string, any> = strategy.plans ?? {};
  const excluded: any[] = strategy.excluded_races ?? [];
  return (
    <>
      <table className="pw-strategy-table">
        <thead>
          <tr><th scope="col">Plan</th><th scope="col">Rel. time</th><th scope="col">Pit laps</th><th scope="col">Wear s/lap</th></tr>
        </thead>
        <tbody>
          {Object.entries(plans).map(([key, plan]) => (
            <tr key={key} data-preferred={strategy.preferred === key}>
              <td>{key.replace('_', ' ')}{strategy.preferred === key ? ' · preferred' : ''}</td>
              <td>{num(plan.relative_time_s)} s</td>
              <td>{plan.pit_laps?.join(' / ') || '—'}</td>
              <td>{num(plan.rate_s_per_lap, 4)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="pw-eligibility">
        <span>fixed pit loss <b>{num(strategy.pit_loss_s_per_stop)} s/stop</b> · output is relative time, not race time</span>
        <span>validation agreement <b>{strategy.agreement_count}/{strategy.sample_races}</b> ({pct(strategy.agreement_rate)}) · Wilson 95% CI [<b>{pct(strategy.ci95_low)}</b>, <b>{pct(strategy.ci95_high)}</b>]</span>
        <span data-flagged={!strategy.conclusive}>minimum {strategy.minimum_conclusive_races ?? 8} eligible races · {strategy.conclusive ? 'conclusive sample' : 'not conclusive yet'}</span>
      </div>
      <div className="pw-note">Traffic, undercuts, safety cars and weather are not modelled. {excluded.length ? `${excluded.length} races excluded from validation (red flag, wet/mixed, or unverified status).` : 'No races were excluded from validation.'}</div>
    </>
  );
}
