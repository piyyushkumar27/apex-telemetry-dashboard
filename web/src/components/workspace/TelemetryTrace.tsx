'use client';
/* Distance-aligned speed / throttle / brake / delta plot with a hover crosshair.
 * Distance normalisation comes from the existing /lap-comparison endpoint untouched. */
import { useMemo, useRef, useState } from 'react';

type Trace = { driver: string; color: string; distance: number[]; speed: number[]; throttle: number[]; brake: number[]; lap_time: number; gap_to_fastest: number };
export type ComparisonPayload = {
  drivers: Trace[];
  delta: { distance: number[]; seconds: number[]; label: string };
};

const W = 1000, LEFT = 44, RIGHT = 986;
const SPEED_TOP = 16, SPEED_BOTTOM = 148;
const INPUT_TOP = 166, INPUT_BOTTOM = 228;
const DELTA_TOP = 248, DELTA_BOTTOM = 304;

export default function TelemetryTrace({comparison}:{comparison?:ComparisonPayload}) {
  const [hover, setHover] = useState<number | null>(null);
  const svg = useRef<SVGSVGElement | null>(null);

  const model = useMemo(() => {
    if (!comparison?.drivers?.length) return null;
    const [a, b] = comparison.drivers;
    if (!a?.distance?.length) return null;
    const n = a.distance.length;
    const xs = (index: number) => LEFT + (n <= 1 ? 0 : (index / (n - 1)) * (RIGHT - LEFT));
    const maxSpeed = Math.max(1, ...a.speed, ...(b?.speed ?? []));
    const speedY = (value: number) => SPEED_BOTTOM - (Math.max(0, Math.min(maxSpeed, value)) / maxSpeed) * (SPEED_BOTTOM - SPEED_TOP);
    const inputY = (value: number) => INPUT_BOTTOM - (Math.max(0, Math.min(100, value)) / 100) * (INPUT_BOTTOM - INPUT_TOP);
    const deltas = comparison.delta?.seconds ?? [];
    const maxDelta = Math.max(0.001, ...deltas.map((value) => Math.abs(value)));
    const deltaY = (value: number) => (DELTA_TOP + DELTA_BOTTOM) / 2 - (value / maxDelta) * ((DELTA_BOTTOM - DELTA_TOP) / 2);
    const toPath = (values: number[], mapY: (value: number) => number) => values.map((value, index) => `${index ? 'L' : 'M'}${xs(index).toFixed(1)},${mapY(value).toFixed(1)}`).join(' ');
    return {
      a, b, n, xs, maxSpeed, maxDelta, deltas,
      speedA: toPath(a.speed, speedY), speedB: b ? toPath(b.speed, speedY) : '',
      throttleA: toPath(a.throttle, inputY), brakeA: toPath(a.brake.map((v) => v * 100), inputY),
      deltaPath: deltas.length ? deltas.map((value, index) => `${index ? 'L' : 'M'}${xs(index).toFixed(1)},${deltaY(value).toFixed(1)}`).join(' ') : '',
      zeroY: deltaY(0),
      speedTicks: [0, 0.5, 1].map((fraction) => ({ value: Math.round(maxSpeed * fraction), y: speedY(maxSpeed * fraction) })),
      deltaTicks: [maxDelta, 0, -maxDelta].map((value) => ({ value, y: deltaY(value) })),
    };
  }, [comparison]);

  if (!comparison) return <div className="pw-empty">Loading distance-aligned traces…</div>;
  if (!model) return <div className="pw-empty">No aligned telemetry is available for this driver pair.</div>;

  const pick = (clientX: number) => {
    const rect = svg.current?.getBoundingClientRect();
    if (!rect) return;
    const fraction = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    setHover(Math.round(fraction * (model.n - 1)));
  };
  const active = hover === null ? null : {
    index: hover,
    distance: model.a.distance[hover],
    speedA: model.a.speed[hover],
    speedB: model.b?.speed[hover],
    throttle: model.a.throttle[hover],
    brake: model.a.brake[hover],
    delta: model.deltas[hover],
  };

  return (
    <>
      <div className="pw-trace-legend">
        <span><i style={{ background: model.a.color }}/>{model.a.driver} speed</span>
        {model.b && <span><i style={{ background: model.b.color }}/>{model.b.driver} speed</span>}
        <span><i style={{ background: '#7d8b9c' }}/>throttle %</span>
        <span><i style={{ background: 'var(--warn)' }}/>brake %</span>
        <span><i style={{ background: 'var(--best)' }}/>delta {model.a.driver} − {model.b?.driver ?? 'B'}</span>
        <span className="pw-na">corner markers n/a</span>
      </div>
      <div className="pw-trace-wrap">
        <svg ref={svg} className="pw-trace" viewBox={`0 0 ${W} 320`} preserveAspectRatio="none" role="img"
          aria-label={`Speed, throttle, brake and delta traces for ${model.a.driver} against ${model.b?.driver ?? 'the second driver'}.`}
          onPointerMove={(event) => pick(event.clientX)} onPointerLeave={() => setHover(null)}>
          {model.speedTicks.map((tick) => (
            <line key={`s${tick.value}`} className="grid" x1={LEFT} x2={RIGHT} y1={tick.y} y2={tick.y}/>
          ))}
          {model.deltaTicks.map((tick) => (
            <line key={`d${tick.value}`} className="grid" x1={LEFT} x2={RIGHT} y1={tick.y} y2={tick.y}/>
          ))}
          <line className="axis" x1={LEFT} x2={LEFT} y1={SPEED_TOP} y2={DELTA_BOTTOM}/>
          <line className="axis" x1={LEFT} x2={RIGHT} y1={SPEED_BOTTOM} y2={SPEED_BOTTOM}/>
          <line className="axis" x1={LEFT} x2={RIGHT} y1={DELTA_TOP} y2={DELTA_TOP}/>
          {model.speedTicks.map((tick) => (
            <text key={`st${tick.value}`} x={LEFT - 6} y={tick.y + 3} textAnchor="end" fill="#556273" fontSize="9" fontFamily="var(--mono)">{tick.value}</text>
          ))}
          <text x={LEFT} y={SPEED_TOP - 4} fill="#8b98a8" fontSize="9" fontFamily="var(--mono)">SPEED km/h</text>
          <text x={LEFT} y={INPUT_TOP - 4} fill="#8b98a8" fontSize="9" fontFamily="var(--mono)">THROTTLE / BRAKE %</text>
          <text x={LEFT} y={DELTA_TOP - 4} fill="#8b98a8" fontSize="9" fontFamily="var(--mono)">DELTA s</text>
          <path className="speed" d={model.speedA} stroke={model.a.color}/>
          {model.speedB && <path className="speed" d={model.speedB} stroke={model.b?.color ?? '#8b98a8'} strokeDasharray="4 3"/>}
          <path className="throttle" d={model.throttleA} stroke="#7d8b9c"/>
          <path className="brake" d={model.brakeA} stroke="var(--warn)"/>
          <line className="axis" x1={LEFT} x2={RIGHT} y1={model.zeroY} y2={model.zeroY}/>
          {model.deltaPath && <path className="delta" d={model.deltaPath} stroke="var(--best)"/>}
          {active && <line className="crosshair" x1={model.xs(active.index)} x2={model.xs(active.index)} y1={SPEED_TOP} y2={DELTA_BOTTOM}/>}
        </svg>
      </div>
      <div className="pw-readout" aria-live="off">
        {active ? (
          <>
            <span>dist <b>{active.distance?.toFixed(0) ?? '—'} m</b></span>
            <span>{model.a.driver} <b>{active.speedA?.toFixed(0) ?? '—'} km/h</b></span>
            <span>{model.b?.driver ?? 'B'} <b>{active.speedB?.toFixed(0) ?? '—'} km/h</b></span>
            <span>thr <b>{active.throttle?.toFixed(0) ?? '—'}%</b></span>
            <span>brk <b>{active.brake ? 'ON' : 'off'}</b></span>
            <span>delta <b>{typeof active.delta === 'number' ? `${active.delta >= 0 ? '+' : ''}${active.delta.toFixed(3)} s` : '—'}</b></span>
          </>
        ) : (
          <>
            <span>{model.a.driver} lap <b>{model.a.lap_time.toFixed(3)} s</b></span>
            <span>{model.b?.driver ?? 'B'} lap <b>{model.b?.lap_time.toFixed(3) ?? '—'} s</b></span>
            <span>gap <b>+{Math.max(0, model.a.gap_to_fastest).toFixed(3)} s</b></span>
            <span className="pw-na">hover the plot for a crosshair readout</span>
          </>
        )}
      </div>
    </>
  );
}
