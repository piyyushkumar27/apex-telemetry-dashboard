'use client';
/* Gap attribution: reuses the shared Waterfall + ResidualBreakdown so the numbers,
 * residual handling and caveats stay identical to the findings view. */
import { ResidualBreakdown, Waterfall } from '../../app/findings-view';

const seconds = (value: unknown) => (Number.isFinite(Number(value)) ? `${Number(value) >= 0 ? '+' : ''}${Number(value).toFixed(3)} s` : '—');

export default function GapCard({findings,error,driverA,driverB}:{findings?:any;error?:string;driverA:string;driverB:string}) {
  if (error) return <div className="st-error"><b>Findings unavailable</b><span>{error}</span></div>;
  if (!findings) return null;
  const q = findings.qualifying_gap;
  if (!q?.available) {
    return (
      <div className="st-empty">
        <b>No qualifying attribution</b>
        <span>{q?.reason || `This session has no comparable ${driverA}/${driverB} qualifying laps.`}</span>
      </div>
    );
  }
  const phases: any[] = q.phases ?? [];
  const explained = ['braking', 'cornering', 'acceleration']
    .map((phase) => Number(phases.find((row: any) => row.phase === phase)?.delta_s) || 0)
    .reduce((sum, value) => sum + value, 0);
  return (
    <>
      <div className="st-stats" style={{ marginTop: 0, marginBottom: 12 }}>
        <div className="st-stat"><span>Official gap</span><b>{seconds(q.official_gap_s)}</b></div>
        <div className="st-stat"><span>Explained segments</span><b>{seconds(explained)}</b></div>
        <div className="st-stat"><span>Residual</span><b data-tone={Math.abs(Number(q.residual_s)) > 0.05 ? undefined : 'gain'}>{seconds(q.residual_s)}</b></div>
      </div>
      <Waterfall q={q}/>
      <ResidualBreakdown q={q}/>
      <p className="st-note" style={{ marginTop: 10 }}>
        {q.method} · phase stability {q.sensitivity?.stable ? 'stable' : 'changes'} across 15/25/40 bins. The residual is reported as its own block, never spread back into the segments.
      </p>
    </>
  );
}
