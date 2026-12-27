'use client';
/* Circuit drawn from recorded OpenF1 X/Y samples: dark asphalt casing, hairline
 * centre, sector boundary ticks and start/finish from real data. Faster driver
 * segments are overlaid thin in each driver's colour. Corner markers are absent
 * on the OpenF1 path and are never invented. */
import { useMemo } from 'react';
import type { TrackPayload } from './types';

const W = 640, H = 360, PAD = 28;

type Point = { x: number; y: number; distance: number };

export default function TrackCard({track,driverA,driverB,error}:{track?:TrackPayload;driverA:string;driverB:string;error?:string}) {
  const model = useMemo(() => {
    const base = track?.traces?.[0];
    if (!base?.x?.length || !base?.y?.length) return null;
    const xs = base.x, ys = base.y;
    const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
    const spreadX = maxX - minX || 1, spreadY = maxY - minY || 1;
    // Keep the true aspect ratio so the circuit never looks stretched.
    const scale = Math.min((W - PAD * 2) / spreadX, (H - PAD * 2) / spreadY);
    const offsetX = (W - spreadX * scale) / 2, offsetY = (H - spreadY * scale) / 2;
    const px = (value: number) => offsetX + (value - minX) * scale;
    const py = (value: number) => H - offsetY - (value - minY) * scale;
    const points: Point[] = xs.map((value, index) => ({ x: px(value), y: py(ys[index]), distance: base.distance?.[index] ?? 0 }));
    const d = points.map((p, index) => `${index ? 'L' : 'M'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
    const nearest = (distance: number) => points.reduce((best, point, index) =>
      Math.abs(point.distance - distance) < Math.abs(points[best].distance - distance) ? index : best, 0);
    const normalAt = (index: number) => {
      const next = points[Math.min(points.length - 1, index + 1)];
      const prev = points[Math.max(0, index - 1)];
      const dx = next.x - prev.x, dy = next.y - prev.y;
      const length = Math.hypot(dx, dy) || 1;
      return { nx: -dy / length, ny: dx / length };
    };
    const tick = (index: number, half: number) => {
      const point = points[index], normal = normalAt(index);
      return {
        x1: point.x - normal.nx * half, y1: point.y - normal.ny * half,
        x2: point.x + normal.nx * half, y2: point.y + normal.ny * half,
      };
    };
    const sectorTicks = (track?.sector_winners ?? []).flatMap((row) => [row.Start, row.End]).map((distance) => tick(nearest(distance), 4.5));
    const startFinish = tick(0, 8);
    const startLabel = points[0];
    const winners = (track?.sector_winners ?? [])
      .filter((row) => row.Winner === 1 || row.Winner === 2)
      .map((row) => {
        const slice = points.filter((point) => point.distance >= row.Start && point.distance <= row.End);
        return slice.length > 1
          ? { key: row.Sector, winner: row.Winner, d: slice.map((point, index) => `${index ? 'L' : 'M'}${point.x.toFixed(1)},${point.y.toFixed(1)}`).join(' ') }
          : null;
      })
      .filter(Boolean) as { key: number; winner: number; d: string }[];
    const dots = (track?.traces ?? []).slice(0, 2).map((trace) => {
      const index = Math.max(0, Math.min(trace.x.length - 1, Math.round(trace.x.length * 0.34)));
      return { driver: trace.driver, color: trace.color, x: px(trace.x[index]), y: py(trace.y[index]) };
    });
    return { d, sectorTicks, startFinish, startLabel, winners, dots };
  }, [track]);

  if (error) return <div className="st-error"><b>Track map unavailable</b><span>{error}</span></div>;
  if (!track) return null;
  if (!model) return <div className="st-empty"><b>No position samples</b><span>Circuit geometry is unavailable for this session.</span></div>;

  const fasterA = model.winners.filter((segment) => segment.winner === 1).length;
  const fasterB = model.winners.filter((segment) => segment.winner === 2).length;
  const colourA = model.dots[0]?.color ?? '#93a1b1';
  const colourB = model.dots[1]?.color ?? '#5d6b7c';

  return (
    <>
      <div className="st-map-wrap">
        <svg className="st-map" viewBox={`0 0 ${W} ${H}`} role="img"
          aria-label={`Circuit from recorded position samples. ${driverA} faster in ${fasterA} sectors, ${driverB} faster in ${fasterB}.`}>
          <path className="casing" d={model.d}/>
          <path className="center" d={model.d}/>
          {model.sectorTicks.map((t, index) => <line key={`tick${index}`} className="sector-tick" x1={t.x1} y1={t.y1} x2={t.x2} y2={t.y2}/>) }
          <line className="sf-marker" x1={model.startFinish.x1} y1={model.startFinish.y1} x2={model.startFinish.x2} y2={model.startFinish.y2}/>
          <text className="dot-label" x={model.startLabel.x + 10} y={model.startLabel.y - 8} fontSize="9">S/F</text>
          {model.winners.map((segment) => (
            <path key={segment.key} className="fast" d={segment.d} stroke={segment.winner === 1 ? colourA : colourB}/>
          ))}
          {model.dots.map((dot) => (
            <g key={dot.driver}>
              <circle className="dot" cx={dot.x} cy={dot.y} r={5.5} fill={dot.color}/>
              <text className="dot-label" x={dot.x + 10} y={dot.y + 4}>{dot.driver}</text>
            </g>
          ))}
        </svg>
      </div>
      <div className="st-map-legend">
        {model.dots.map((dot) => <span key={dot.driver}><i style={{ background: dot.color }}/>{dot.driver}</span>)}
        <span><i className="line" style={{ background: '#273140' }}/>circuit</span>
        <span><i className="line" style={{ background: colourA }}/>{driverA} faster · {fasterA}</span>
        <span><i className="line" style={{ background: colourB }}/>{driverB} faster · {fasterB}</span>
        <span className="st-chip">sector ticks · S/F {model.startLabel ? 'from samples' : 'n/a'}</span>
        <span className="st-chip">corner markers n/a</span>
      </div>
    </>
  );
}
