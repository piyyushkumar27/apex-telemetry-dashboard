'use client';
/* Track outline from recorded OpenF1 X/Y position samples. No corner markers are drawn:
 * the OpenF1 path returns an empty corners frame, so nothing is invented here. */
import { useMemo } from 'react';

type Trace = { driver: string; color: string; x: number[]; y: number[]; distance: number[] };
type Winner = { Sector: number; Start: number; End: number; Winner: number };

const VIEW_W = 1000;
const VIEW_H = 520;

export default function TrackMapPanel({track,driverA,driverB}:{
  track?: { traces: Trace[]; sector_winners: Winner[] };
  driverA: string; driverB: string;
}) {
  const model = useMemo(() => {
    if (!track?.traces?.length) return null;
    const base = track.traces[0];
    const xs = base.x, ys = base.y;
    if (!xs?.length || !ys?.length) return null;
    const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
    const pad = 26;
    const sx = (value: number) => pad + ((value - minX) / (maxX - minX || 1)) * (VIEW_W - pad * 2);
    const sy = (value: number) => pad + ((maxY - value) / (maxY - minY || 1)) * (VIEW_H - pad * 2);
    const points = xs.map((x, i) => ({ x: sx(x), y: sy(ys[i]), distance: base.distance?.[i] ?? 0 }));
    const path = points.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
    const segments = (track.sector_winners ?? [])
      .filter((row) => row.Winner === 1 || row.Winner === 2)
      .map((row) => {
        const slice = points.filter((p) => p.distance >= row.Start && p.distance <= row.End);
        return slice.length > 1
          ? { key: row.Sector, winner: row.Winner, d: slice.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ') }
          : null;
      })
      .filter(Boolean) as { key: number; winner: number; d: string }[];
    // Driver dots sit on each driver's own recorded sample nearest the same lap fraction.
    const dots = track.traces.slice(0, 2).map((trace) => {
      const index = Math.max(0, Math.min(trace.x.length - 1, Math.round(trace.x.length * 0.34)));
      return { driver: trace.driver, color: trace.color, x: sx(trace.x[index]), y: sy(trace.y[index]) };
    });
    return { path, segments, dots, colorA: base.color };
  }, [track]);

  if (!track) return <div className="pw-empty">Loading track samples…</div>;
  if (!model) return <div className="pw-empty">Position samples are unavailable for this session, so no circuit can be drawn.</div>;
  const fasterA = model.segments.filter((s) => s.winner === 1).length;
  const fasterB = model.segments.filter((s) => s.winner === 2).length;
  return (
    <>
      <svg className="pw-map" viewBox={`0 0 ${VIEW_W} ${VIEW_H}`} role="img"
        aria-label={`Circuit drawn from recorded position samples. ${driverA} faster in ${fasterA} sectors, ${driverB} faster in ${fasterB}.`}>
        <path className="trace-base" d={model.path}/>
        {model.segments.map((segment) => (
          <path key={segment.key} className="trace-faster" d={segment.d}
            stroke={segment.winner === 1 ? model.dots[0]?.color ?? model.colorA : model.dots[1]?.color ?? '#8b98a8'}/>
        ))}
        {model.dots.map((dot) => <circle key={dot.driver} className="map-dot" cx={dot.x} cy={dot.y} r="5" fill={dot.color}/>) }
      </svg>
      <div className="pw-legend">
        {model.dots.map((dot) => <span key={dot.driver}><i style={{ background: dot.color }}/>{dot.driver}</span>)}
        <span><i style={{ background: '#33404f' }}/>circuit</span>
        <span>{driverA} faster: {fasterA}</span>
        <span>{driverB} faster: {fasterB}</span>
        <span className="pw-na">corner markers n/a</span>
      </div>
    </>
  );
}
