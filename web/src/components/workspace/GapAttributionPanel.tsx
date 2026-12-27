'use client';
/* Gap attribution: reuses the shared waterfall + residual breakdown so the
 * numbers and residual handling stay identical to the findings view. */
import { ResidualBreakdown, Waterfall } from '../../app/findings-view';

export default function GapAttributionPanel({findings,error}:{findings?:any;error?:string}) {
  if (error) return <div className="pw-empty">Findings unavailable: {error}</div>;
  if (!findings) return <div className="pw-empty">Computing gap attribution. Historical requests are rate-paced, then cached.</div>;
  const q = findings.qualifying_gap;
  if (!q?.available) return <div className="pw-empty">{q?.reason || 'No qualifying attribution is available for this session.'}</div>;
  return (
    <>
      <Waterfall q={q}/>
      <ResidualBreakdown q={q}/>
      <div className="pw-note">
        One lap per driver · {q.method} · phase stability {q.sensitivity?.stable ? 'stable' : 'changes'} across 15/25/40 bins. Residual is reported, never absorbed.
      </div>
    </>
  );
}
