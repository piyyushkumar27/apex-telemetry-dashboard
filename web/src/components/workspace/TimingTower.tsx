'use client';
/* Dense timing tower. Every cell is taken from GET /laps; a missing field renders "—". */
import { useMemo } from 'react';
import { formatLapTime } from '../../lib/telemetry-format';

type LapRow = {
  driver: string | null; driver_number: number | null; lap_number: number | null; position: number | null;
  lap_seconds: number | null; sector1_seconds: number | null; sector2_seconds: number | null; sector3_seconds: number | null;
  compound: string | null; tyre_life: number | null; gap_seconds: number | null; interval_seconds: number | null; best_gap_seconds: number | null;
};
export type LapsPayload = {
  laps: LapRow[];
  best_laps: Record<string, { lap_seconds: number | null; sector1_seconds: number | null; sector2_seconds: number | null; sector3_seconds: number | null }>;
  session_best: { lap_seconds: number | null; sector1_seconds: number | null; sector2_seconds: number | null; sector3_seconds: number | null };
  gap_basis: string;
  drivers: { abbreviation: string; team: string; color: string }[];
  session: { event: string | null; year: number | null; session_name: string | null; session_key: number | null; demo_mode: boolean };
  weather: { latest: { air_temperature_c: number | null; track_temperature_c: number | null; humidity_pct: number | null; wind_speed_ms: number | null; wind_direction_deg: number | null; rainfall: number | null } | null; samples: number };
  track_status: { latest: string | null; history: { at: string | null; status: string }[] };
  race_control: { messages: { at: string | null; lap: number | null; category: string | null; flag: string | null; message: string | null }[] };
};

const DASH = '—';
const sector = (value: number | null | undefined) => (typeof value === 'number' && Number.isFinite(value) ? value.toFixed(3) : DASH);
const compoundLetter = (compound: string | null | undefined) => (compound ? compound.trim().toUpperCase()[0] : '?');

function sectorTone(value: number | null, sessionBest: number | null | undefined, personalBest: number | null | undefined) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return undefined;
  if (typeof sessionBest === 'number' && Math.abs(value - sessionBest) <= 0.0005) return 'best';
  if (typeof personalBest === 'number' && Math.abs(value - personalBest) <= 0.0005) return 'pb';
  return 'slow';
}

export default function TimingTower({laps,driverA,driverB,onPick}:{
  laps: LapsPayload | undefined; driverA: string; driverB: string; onPick: (driver: string) => void;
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
      const ba = laps.best_laps[a.driver ?? '']?.lap_seconds ?? Number.MAX_SAFE_INTEGER;
      const bb = laps.best_laps[b.driver ?? '']?.lap_seconds ?? Number.MAX_SAFE_INTEGER;
      return ba - bb;
    });
  }, [laps]);

  if (!laps) return <div className="pw-empty">Loading lap history…</div>;
  if (!rows.length) return <div className="pw-empty">No lap timing rows were returned for this session.</div>;
  const cumulative = laps.gap_basis === 'cumulative_lap_time';

  return (
    <table className="pw-tower">
      <thead>
        <tr>
          <th scope="col" className="pos">Pos</th><th scope="col">Driver</th>
          <th scope="col">Tyre</th><th scope="col" title="Sector 1 of the latest lap">S1</th>
          <th scope="col" title="Sector 2 of the latest lap">S2</th><th scope="col" title="Sector 3 of the latest lap">S3</th>
          <th scope="col">Last</th><th scope="col">Best</th>
          <th scope="col" title={cumulative ? 'Cumulative lap-time gap to the leader' : 'Best-lap delta to the session best'}>{cumulative ? 'Gap' : 'Gap (best)'}</th>
          <th scope="col" title="Gap to the car ahead at the same lap">{cumulative ? 'Int' : 'Int (best)'}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const driver = row.driver ?? '';
          const best = laps.best_laps[driver];
          const meta = laps.drivers.find((d) => d.abbreviation === driver);
          const slot = driverA === driver ? 'a' : driverB === driver ? 'b' : undefined;
          const gap = cumulative ? row.gap_seconds : row.best_gap_seconds;
          const interval = cumulative ? row.interval_seconds : null;
          return (
            <tr key={driver} data-selected={slot} tabIndex={0} role="button" aria-pressed={Boolean(slot)}
              aria-label={`Select ${driver}${slot ? ` (already driver ${slot.toUpperCase()})` : ''}`}
              onClick={() => onPick(driver)}
              onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onPick(driver); } }}>
              <td className="pos">{row.position ?? DASH}</td>
              <td className="code" style={{ borderLeftColor: meta?.color || '#2a3441' }}>
                {driver || DASH}
                {slot && <span className="pw-slot" data-slot={slot}>{slot.toUpperCase()}</span>}
                <small>{meta?.team ?? DASH}</small>
              </td>
              <td>
                <span className="pw-tyre" title={row.compound ? `${row.compound} · tyre age ${row.tyre_life ?? 'n/a'} laps` : 'Compound not reported'}>
                  <i data-compound={row.compound ?? ''}>{compoundLetter(row.compound)}</i>
                  <em>{row.tyre_life ?? DASH}</em>
                </span>
              </td>
              <td className="pw-sector" data-tone={sectorTone(row.sector1_seconds, laps.session_best.sector1_seconds, best?.sector1_seconds)}>{sector(row.sector1_seconds)}</td>
              <td className="pw-sector" data-tone={sectorTone(row.sector2_seconds, laps.session_best.sector2_seconds, best?.sector2_seconds)}>{sector(row.sector2_seconds)}</td>
              <td className="pw-sector" data-tone={sectorTone(row.sector3_seconds, laps.session_best.sector3_seconds, best?.sector3_seconds)}>{sector(row.sector3_seconds)}</td>
              <td className="pw-num">{typeof row.lap_seconds === 'number' ? formatLapTime(row.lap_seconds) : DASH}</td>
              <td className="pw-num" style={{ color: 'var(--best)' }}>{typeof best?.lap_seconds === 'number' ? formatLapTime(best.lap_seconds) : DASH}</td>
              <td className="pw-num pw-gap" data-leader={typeof gap === 'number' && gap === 0}>{typeof gap === 'number' ? (gap === 0 ? 'LEADER' : `+${gap.toFixed(3)}`) : DASH}</td>
              <td className="pw-num pw-gap">{typeof interval === 'number' ? `+${interval.toFixed(3)}` : DASH}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
