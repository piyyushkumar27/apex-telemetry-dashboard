'use client';
/* Tyre stint gantt over the session lap axis. Every driver in the payload gets a
 * row (scrolls past ten); clicking a block drives the degradation card. */
import { useMemo } from 'react';
import type { StintKey, TyresPayload } from './types';

const COMPOUNDS = ['SOFT', 'MEDIUM', 'HARD', 'INTERMEDIATE', 'WET'] as const;

export default function StintsCard({tyres,drivers,selected,onSelect,error}:{
  tyres?: TyresPayload; drivers: string[]; selected: StintKey | null;
  onSelect: (key: StintKey) => void; error?: string;
}) {
  const model = useMemo(() => {
    const stints = tyres?.stints ?? [];
    if (!stints.length) return null;
    const maxLap = Math.max(...stints.map((stint) => stint.end_lap ?? 0), 1);
    const order = [...new Set([...drivers, ...stints.map((stint) => stint.driver)])];
    const rows = order
      .map((driver) => ({
        driver,
        stints: stints.filter((stint) => stint.driver === driver).sort((a, b) => (a.start_lap ?? 0) - (b.start_lap ?? 0)),
      }))
      .filter((row) => row.stints.length);
    const used = COMPOUNDS.filter((compound) => stints.some((stint) => stint.compound === compound));
    return { maxLap, rows, used };
  }, [tyres, drivers]);

  if (error) return <div className="st-error"><b>Stints unavailable</b><span>{error}</span></div>;
  if (!tyres) return null;
  if (!model) return <div className="st-empty"><b>No stint data</b><span>This session returned no compound or tyre-age rows.</span></div>;

  const gridPercent = model.maxLap > 10 ? `${(100 * 10) / model.maxLap}%` : '50%';

  return (
    <>
      <div className="st-gantt-axis">
        <span aria-hidden="true"/>
        <div><span>1</span><span>{Math.round(model.maxLap / 2)}</span><span>{model.maxLap}</span></div>
      </div>
      <div className="st-gantt" role="group" aria-label="Tyre stints by driver">
        {model.rows.map((row) => (
          <div className="st-gantt-row" key={row.driver}>
            <b>{row.driver}</b>
            <div className="st-gantt-track"
              style={{ backgroundImage: `repeating-linear-gradient(to right, rgba(255,255,255,.05) 0 1px, transparent 1px ${gridPercent})` }}>
              {row.stints.map((stint, index) => {
                const start = stint.start_lap ?? 1;
                const end = stint.end_lap ?? start;
                const width = Math.max(1.4, ((end - start + 1) / model.maxLap) * 100);
                const left = ((start - 1) / model.maxLap) * 100;
                const key = `${stint.driver}|${stint.stint ?? index}`;
                const isSelected = selected?.driver === stint.driver && selected?.stint === String(stint.stint ?? index);
                return (
                  <span key={key}>
                    <button type="button" className="st-gantt-block" data-compound={stint.compound} data-selected={isSelected}
                      style={{ left: `${left}%`, width: `${width}%` }}
                      aria-pressed={isSelected}
                      title={`${stint.driver} · ${stint.compound} · laps ${start}–${end}${stint.laps ? ` · ${stint.laps} laps` : ''}`}
                      aria-label={`${stint.driver} ${stint.compound} stint, laps ${start} to ${end}`}
                      onClick={() => onSelect({ driver: stint.driver, stint: String(stint.stint ?? index) })}>
                      {stint.compound?.[0] ?? '?'}
                    </button>
                    {index < row.stints.length - 1 && (
                      <span className="st-gantt-pit" style={{ left: `${(end / model.maxLap) * 100}%` }} aria-hidden="true"/>
                    )}
                  </span>
                );
              })}
            </div>
          </div>
        ))}
      </div>
      <div className="st-map-legend" style={{ marginTop: 6 }}>
        {model.used.map((compound) => (
          <span key={compound}><i style={{ background: `var(--tyre-${compound[0].toLowerCase()})`, borderRadius: 2 }}/>{compound[0]}</span>
        ))}
        <span className="st-chip">pit transition</span>
      </div>
      <div className="st-gantt-foot">
        {selected
          ? <>selected <b>{selected.driver} · stint {selected.stint}</b> — highlighted below and in the degradation card</>
          : <span className="st-faint">Select a stint block to inspect its fit</span>}
      </div>
    </>
  );
}
