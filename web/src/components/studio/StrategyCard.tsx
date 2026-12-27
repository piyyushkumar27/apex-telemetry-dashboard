'use client';
/* Pit strategy matrix: fixed pit-loss model output plus leave-one-race-out
 * agreement. Traffic, undercuts and safety cars are not modelled. */
const num = (value: unknown, digits = 1) => (Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : '—');
const pct = (value: unknown) => (Number.isFinite(Number(value)) ? `${(Number(value) * 100).toFixed(1)}%` : '—');

export default function StrategyCard({findings,error}:{findings?:any;error?:string}) {
  if (error) return <div className="st-error"><b>Strategy model unavailable</b><span>{error}</span></div>;
  if (!findings) return null;
  const strategy = findings.strategy;
  if (!strategy?.available) {
    return (
      <div className="st-empty">
        <b>No eligible validation races</b>
        <span>{strategy?.takeaway || 'The strategy check needs dry, mostly-green held-out races before it reports an agreement rate.'}</span>
        <span className="st-faint">Minimum {strategy?.minimum_conclusive_races ?? 8} eligible races before the rate is called conclusive.</span>
      </div>
    );
  }
  const plans: Record<string, any> = strategy.plans ?? {};
  const excluded: any[] = strategy.excluded_races ?? [];
  return (
    <>
      <table className="st-table">
        <caption className="st-a11y">Relative time for one-stop and two-stop plans under the fixed pit-loss model</caption>
        <thead>
          <tr><th scope="col">Plan</th><th scope="col">Rel. time</th><th scope="col">Pit laps</th><th scope="col">Wear s/lap</th></tr>
        </thead>
        <tbody>
          {Object.entries(plans).map(([key, plan]) => (
            <tr key={key} data-preferred={strategy.preferred === key}>
              <td>{key.replace('_', ' ')}{strategy.preferred === key ? ' · preferred' : ''}</td>
              <td>{num(plan.relative_time_s)} s</td>
              <td>{Array.isArray(plan.pit_laps) && plan.pit_laps.length ? plan.pit_laps.join(' / ') : '—'}</td>
              <td>{num(plan.rate_s_per_lap, 4)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="st-eligibility" style={{ marginTop: 12 }}>
        <span>Fixed pit loss <b>{num(strategy.pit_loss_s_per_stop)} s</b> per stop · output is relative time, not race time</span>
        <span data-ok={strategy.conclusive}>
          Agreement <b>{strategy.agreement_count}/{strategy.sample_races}</b> ({pct(strategy.agreement_rate)}) · Wilson 95% CI [{pct(strategy.ci95_low)}, {pct(strategy.ci95_high)}]
        </span>
        <span data-flagged={!strategy.conclusive}>
          {strategy.conclusive ? 'Conclusive sample' : `Not conclusive — minimum ${strategy.minimum_conclusive_races ?? 8} eligible races`}
        </span>
      </div>
      <p className="st-note">
        Traffic, undercuts, safety cars and weather are <b>not modelled</b>. {excluded.length ? `${excluded.length} races excluded from validation (red flag, wet/mixed, or unverified status).` : 'No races were excluded from validation.'}
      </p>
    </>
  );
}
