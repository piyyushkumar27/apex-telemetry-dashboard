'use client';
/* Full-field timing tower over GET /laps. A missing sector, compound or gap renders
 * as — rather than a guess. Clicking a row cycles the Driver A / Driver B slots. */
import { useMemo } from 'react';
import { formatLapTime } from '../../lib/telemetry-format';
import type { LapsPayload, LapRow } from './types';

const DASH = '—';
const sector = (value: number | null | undefined) => (typeof value === 'number' && Number.isFinite(value) ? value.toFixed(3) : DASH);
const letter = (compound: string | null | undefined) => (compound ? compound.trim().toUpperCase()[0] : '?');

function tone(value: number | null, sessionBest?: number | null, personalBest?: number | null) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return 'none';
  if (typeof sessionBest === 'number' && Math.abs(value - sessionBest) <= 0.0005) return 'best';
  if (typeof personalBest === 'number' && Math.abs(value - personalBest) <= 0.0005) return 'pb';
  return 'slow';
}

export default function TowerCard({laps,driverA,driverB,onPick,error}:{
  laps?: LapsPayload; driverA: string; driverB: string;
  onPick: (driver: string) => void; error?: string;
}) {
  const rows = useMemo(() => {
    if (!laps?.laps?.length) return [];
    const latest = new Map<string, LapRow>();
    for (const row of laps.laps) {
      if (!row.driver || row.lap_number === null) continue;
      const current = latest.get(row.driver);
      if (!current || (current.lap_number ?? 0) < row.lap_number) latest.set(row.driver, row);
    }
    return [...latest.values()].sort((a, b) => {
      const pa = a.position ?? Number.MAX_SAFE_INTEGER;
      const pb = b.position ?? Number.MAX_SAFE_INTEGER;
      if (pa !== pb) return pa - pb;
      return (laps.best_laps[a.driver ?? '']?.lap_seconds ?? Infinity) - (laps.best_laps[b.driver ?? '']?.lap_seconds ?? Infinity);
    });
  }, [laps]);

  if (error) return <div className="st-error"><b>Lap history unavailable</b><span>{error}</span></div>;
  if (!laps) return null;
  if (!rows.length) return <div className="st-empty"><b>No lap rows</b><span>GET /laps returned no timing rows for this session.</span></div>;
  const cumulative = laps.gap_basis === 'cumulative_lap_time';

  return (
    <>
      <div className="st-tower-wrap">
        <table className="st-tower">
          <caption className="st-a11y">Latest lap per driver, sorted by position</caption>
          <thead>
            <tr>
              <th scope="col">Pos</th>
              <th scope="col">Driver</th>
              <th scope="col">Tyre</th>
              <th scope="col" title="Sector 1 of the latest lap">S1</th>
              <th scope="col" title="Sector 2 of the latest lap">S2</th>
              <th scope="col" title="Sector 3 of the latest lap">S3</th>
              <th scope="col">Last</th>
              <th scope="col">Best</th>
              <th scope="col" title={cumulative ? 'Cumulative lap-time gap to the leader' : 'Best-lap delta to the session best'}>{cumulative ? 'Gap' : 'Gap · best'}</th>
              <th scope="col" title="Gap to the car ahead on the same lap">{cumulative ? 'Interval' : 'Int · best'}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const driver = row.driver ?? '';
              const best = laps.best_laps[driver];
              const meta = laps.drivers.find((entry) => entry.abbreviation === driver);
              const slot = driverA === driver ? 'a' : driverB === driver ? 'b' : undefined;
              const gap = cumulative ? row.gap_seconds : row.best_gap_seconds;
              const interval = cumulative ? row.interval_seconds : null;
              return (
                <tr key={driver} data-slot={slot} tabIndex={0} role="button" aria-pressed={Boolean(slot)}
                  aria-label={`${driver}${slot ? `, currently driver ${slot.toUpperCase()}` : ''}. Activate to select as driver A, then B.`}
                  onClick={() => onPick(driver)}
                  onKeyDown={(event_) => { if (event_.key === 'Enter' || event_.key === ' ') { event_.preventDefault(); onPick(driver); } }}>
                  <td className="pos">{row.position ?? DASH}</td>
                  <td className="driver">
                    <span className="st-driver">
                      <i style={{ background: meta?.color || '#2a3441' }} aria-hidden="true"/>
                      <span className="st-driver-code">{driver || DASH}</span>
                      {slot && <span className="st-slot-tag" data-slot={slot}>{slot.toUpperCase()}</span>}
                      {row.pit_in && <span className="st-slot-tag" title="Pitted on this lap">PIT</span>}
                      <span className="st-driver-team" title={meta?.team ?? 'Team not reported'}>{meta?.team ?? DASH}</span>
                    </span>
                  </td>
                  <td>
                    <span className="st-tyre" title={row.compound ? `${row.compound} · tyre age ${row.tyre_life ?? 'n/a'} laps` : 'Compound not reported'}>
                      <i data-compound={row.compound ?? ''}>{letter(row.compound)}</i>
                      <em>{row.tyre_life ?? DASH}</em>
                    </span>
                  </td>
                  <td className="st-sector" data-tone={tone(row.sector1_seconds, laps.session_best.sector1_seconds, best?.sector1_seconds)}>{sector(row.sector1_seconds)}</td>
                  <td className="st-sector" data-tone={tone(row.sector2_seconds, laps.session_best.sector2_seconds, best?.sector2_seconds)}>{sector(row.sector2_seconds)}</td>
                  <td className="st-sector" data-tone={tone(row.sector3_seconds, laps.session_best.sector3_seconds, best?.sector3_seconds)}>{sector(row.sector3_seconds)}</td>
                  <td className="st-mono">{typeof row.lap_seconds === 'number' ? formatLapTime(row.lap_seconds) : DASH}</td>
                  <td className="st-mono" style={{ color: 'var(--purple)' }}>{typeof best?.lap_seconds === 'number' ? formatLapTime(best.lap_seconds) : DASH}</td>
                  <td className="st-gap" data-leader={typeof gap === 'number' && gap === 0}>
                    {typeof gap === 'number' ? (gap === 0 ? 'LEADER' : `+${gap.toFixed(3)}`) : DASH}
                  </td>
                  <td className="st-gap">{typeof interval === 'number' ? `+${interval.toFixed(3)}` : DASH}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="st-note" style={{ margin: '8px 14px 12px' }}>
        Gaps: <b>{cumulative ? 'cumulative lap time' : 'best-lap delta'}</b> · sectors colour purple for the session best, green for a personal best and yellow otherwise. Row click selects Driver A, then Driver B.
      </p>
    </>
  );
}
