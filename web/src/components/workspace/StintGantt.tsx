'use client';
/* Tyre stint gantt over the session lap axis; selecting a block drives the
 * degradation panel. Stints come straight from GET /tyres. */
import { useMemo } from 'react';

type Stint = { driver: string; stint: number | string | null; compound: string; start_lap: number | null; end_lap: number | null; laps: number | null };
export type TyresPayload = { stints: Stint[]; compound_colors?: Record<string, string>; fuel_correction_seconds_per_lap?: number };

export type StintKey = { driver: string; stint: string };

export default function StintGantt({tyres,selected,onSelect,drivers}:{
  tyres?: TyresPayload;
  selected: StintKey | null;
  onSelect: (key: StintKey) => void;
  drivers: string[];
}) {
  const model = useMemo(() => {
    if (!tyres?.stints?.length) return null;
    const maxLap = Math.max(...tyres.stints.map((s) => s.end_lap ?? 0), 1);
    const order = drivers.length ? drivers : [...new Set(tyres.stints.map((s) => s.driver))];
    const rows = order
      .map((driver) => ({ driver, stints: tyres.stints.filter((s) => s.driver === driver).sort((a, b) => (a.start_lap ?? 0) - (b.start_lap ?? 0)) }))
      .filter((row) => row.stints.length);
    return { maxLap, rows };
  }, [tyres, drivers]);

  if (!tyres) return <div className="pw-empty">Loading stint data…</div>;
  if (!model || !model.rows.length) return <div className="pw-empty">No tyre stints were reported for this session.</div>;

  return (
    <>
      <div className="pw-gantt-axis"><span/> <div><span>1</span><span>{Math.round(model.maxLap / 2)}</span><span>{model.maxLap}</span></div></div>
      <div className="pw-gantt">
        {model.rows.map((row) => (
          <div className="pw-gantt-row" key={row.driver}>
            <span>{row.driver}</span>
            <div className="pw-gantt-track" role="group" aria-label={`${row.driver} stints`}>
              {row.stints.map((stint, index) => {
                const start = stint.start_lap ?? 1;
                const end = stint.end_lap ?? start;
                const widthPct = Math.max(1.5, ((end - start + 1) / model.maxLap) * 100);
                const leftPct = ((start - 1) / model.maxLap) * 100;
                const key = `${stint.driver}|${stint.stint ?? index}`;
                const isSelected = selected?.driver === stint.driver && selected?.stint === String(stint.stint ?? index);
                return (
                  <span key={key}>
                    <button type="button" className="pw-gantt-block" data-compound={stint.compound} data-selected={isSelected}
                      style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                      title={`${stint.driver} ${stint.compound} · laps ${start}–${end}${stint.laps ? ` (${stint.laps} laps)` : ''}`}
                      aria-label={`${stint.driver} ${stint.compound} stint laps ${start} to ${end}`}
                      aria-pressed={isSelected}
                      onClick={() => onSelect({ driver: stint.driver, stint: String(stint.stint ?? index) })}>
                      {stint.compound?.[0] ?? '?'}{end - start + 1 >= 4 ? `${start}–${end}` : ''}
                    </button>
                    {index < row.stints.length - 1 && <span className="pw-gantt-pit" style={{ left: `${((end) / model.maxLap) * 100}%` }} aria-hidden="true"/>}
                  </span>
                );
              })}
            </div>
          </div>
        ))}
      </div>
      <div className="pw-gantt-selected">
        {selected ? <>selected stint <b>{selected.driver} · #{selected.stint}</b> — drives the degradation panel</> : <span className="pw-na">select a stint block to focus the degradation panel</span>}
      </div>
    </>
  );
}
