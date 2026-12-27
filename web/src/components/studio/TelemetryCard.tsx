'use client';
/* Distance-aligned speed / throttle / brake / delta plot with a hover crosshair.
 * Distance normalisation comes from the existing /lap-comparison payload untouched. */
import { useMemo, useRef, useState } from 'react';
import type { ComparisonPayload } from './types';

const W = 1000, LEFT = 46, RIGHT = 986, RIGHT_LABEL = 994;
const SPEED_TOP = 26, SPEED_BOTTOM = 170;
const INPUT_TOP = 198, INPUT_BOTTOM = 264;
const DELTA_TOP = 294, DELTA_BOTTOM = 344;

export default function TelemetryCard({comparison,error}:{comparison?:ComparisonPayload;error?:string}) {
  const [hover, setHover] = useState<number | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);

  const model = useMemo(() => {
    if (!comparison?.drivers?.length) return null;
    const [a, b] = comparison.drivers;
    if (!a?.distance?.length) return null;
    const n = a.distance.length;
    const x = (index: number) => LEFT + (n <= 1 ? 0 : (index / (n - 1)) * (RIGHT - LEFT));
    const maxSpeed = Math.max(1, ...a.speed, ...(b?.speed ?? []));
    const speedY = (v: number) => SPEED_BOTTOM - (Math.max(0, Math.min(maxSpeed, v)) / maxSpeed) * (SPEED_BOTTOM - SPEED_TOP);
    const inputY = (v: number) => INPUT_BOTTOM - (Math.max(0, Math.min(100, v)) / 100) * (INPUT_BOTTOM - INPUT_TOP);
    const deltas = comparison.delta?.seconds ?? [];
    const maxDelta = Math.max(0.001, ...deltas.map((v) => Math.abs(v)));
    const deltaY = (v: number) => (DELTA_TOP + DELTA_BOTTOM) / 2 - (v / maxDelta) * ((DELTA_BOTTOM - DELTA_TOP) / 2);
    const path = (values: number[], mapY: (v: number) => number) =>
      values.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${mapY(v).toFixed(1)}`).join(' ');
    const speedTicks = [0, 0.5, 1].map((f) => ({ value: Math.round(maxSpeed * f), y: speedY(maxSpeed * f) }));
    const deltaTicks = [maxDelta, 0, -maxDelta].map((v) => ({ value: v, y: deltaY(v) }));
    const distanceTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => {
      const index = Math.round(f * (n - 1));
      return { x: x(index), label: `${Math.round(a.distance[index] ?? 0)} m` };
    });
    return {
      a, b, n, x, maxSpeed, deltas, deltaY,
      speedA: path(a.speed, speedY), speedB: b ? path(b.speed, speedY) : '',
      throttle: path(a.throttle, inputY), brake: path(a.brake.map((v) => v * 100), inputY),
      deltaPath: deltas.length ? deltas.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${deltaY(v).toFixed(1)}`).join(' ') : '',
      speedTicks, deltaTicks, distanceTicks, zeroY: deltaY(0),
    };
  }, [comparison]);

  if (error) return <div className="st-error"><b>Telemetry unavailable</b><span>{error}</span></div>;
  if (!comparison) return null;
  if (!model) return <div className="st-empty"><b>No aligned telemetry</b><span>This session has no comparable laps for the selected drivers.</span></div>;

  const pick = (clientX: number) => {
    const rect = svgRef.current?.getBoundingClientRect();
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
  const gap = Math.max(0, model.a.gap_to_fastest ?? 0);
  const best = model.a.gap_to_fastest <= (model.b?.gap_to_fastest ?? Infinity) ? model.a : model.b;

  return (
    <>
      <div className="st-legend">
        <span><i style={{ background: model.a.color }}/>{model.a.driver} speed</span>
        {model.b && <span><i style={{ background: model.b.color }}/>{model.b.driver} speed</span>}
        <span><i style={{ background: '#7d8b9c' }}/>throttle %</span>
        <span><i style={{ background: 'var(--yellow)' }}/>brake %</span>
        <span><i style={{ background: 'var(--purple)' }}/>delta {model.a.driver} − {model.b?.driver ?? 'B'}</span>
        <span className="st-chip">corner markers n/a</span>
      </div>

      <svg ref={svgRef} className="st-trace" viewBox={`0 0 ${W} 360`} role="img"
        aria-label={`Speed, throttle, brake and delta traces for ${model.a.driver} against ${model.b?.driver ?? 'the second driver'}, aligned on normalised lap distance.`}
        onPointerMove={(event) => pick(event.clientX)} onPointerLeave={() => setHover(null)} onPointerDown={(event) => pick(event.clientX)}>
        <text className="st-caption" x={LEFT} y={SPEED_TOP - 10}>Speed km/h</text>
        <text className="st-caption" x={LEFT} y={INPUT_TOP - 8}>Throttle / brake %</text>
        <text className="st-caption" x={LEFT} y={DELTA_TOP - 8}>Delta seconds</text>

        {model.speedTicks.map((tick) => <line key={`sg${tick.value}`} className="st-grid" x1={LEFT} x2={RIGHT} y1={tick.y} y2={tick.y}/>)}
        {model.deltaTicks.map((tick) => <line key={`dg${tick.value}`} className="st-grid" x1={LEFT} x2={RIGHT} y1={tick.y} y2={tick.y}/>)}
        <line className="st-axis" x1={LEFT} x2={LEFT} y1={SPEED_TOP} y2={DELTA_BOTTOM}/>
        <line className="st-axis" x1={LEFT} x2={RIGHT} y1={SPEED_BOTTOM} y2={SPEED_BOTTOM}/>
        <line className="st-axis" x1={LEFT} x2={RIGHT} y1={INPUT_BOTTOM} y2={INPUT_BOTTOM}/>
        <line className="st-axis" x1={LEFT} x2={RIGHT} y1={model.zeroY} y2={model.zeroY}/>

        {model.speedTicks.map((tick) => (
          <text key={`st${tick.value}`} className="st-tick" x={LEFT - 8} y={tick.y + 3} textAnchor="end">{tick.value}</text>
        ))}
        {model.deltaTicks.map((tick) => (
          <text key={`dt${tick.value}`} className="st-tick" x={LEFT - 8} y={tick.y + 3} textAnchor="end">
            {tick.value === 0 ? '0' : `${tick.value > 0 ? '+' : ''}${tick.value.toFixed(2)}`}
          </text>
        ))}
        <text className="st-tick" x={LEFT - 8} y={INPUT_TOP + 8} textAnchor="end">100</text>
        <text className="st-tick" x={LEFT - 8} y={INPUT_BOTTOM} textAnchor="end">0</text>
        <text className="st-tick" x={RIGHT_LABEL} y={SPEED_TOP + 4}>{model.maxSpeed}</text>
        {model.distanceTicks.map((tick, index) => (
          <text key={`dist${index}`} className="st-tick" x={tick.x} y={DELTA_BOTTOM + 14} textAnchor={index === 0 ? 'start' : index === 4 ? 'end' : 'middle'}>
            {tick.label}
          </text>
        ))}

        <path className="st-line" d={model.speedA} stroke={model.a.color}/>
        {model.speedB && <path className="st-line" d={model.speedB} stroke={model.b?.color ?? '#93a1b1'} strokeDasharray="5 3"/>}
        <path className="st-line-soft" d={model.throttle} stroke="#7d8b9c"/>
        <path className="st-line-soft" d={model.brake} stroke="var(--yellow)"/>
        {model.deltaPath && <path className="st-line" d={model.deltaPath} stroke="var(--purple)" strokeWidth={1.3} strokeDasharray="3 3"/>}
        {active && <line className="st-cross" x1={model.x(active.index)} x2={model.x(active.index)} y1={SPEED_TOP} y2={DELTA_BOTTOM}/>}
      </svg>

      <div className="st-readout" aria-live="off">
        {active ? (
          <>
            <span>dist <b>{active.distance?.toFixed(0) ?? '—'} m</b></span>
            <span>{model.a.driver} <b>{active.speedA?.toFixed(0) ?? '—'} km/h</b></span>
            <span>{model.b?.driver ?? 'B'} <b>{active.speedB?.toFixed(0) ?? '—'} km/h</b></span>
            <span>throttle <b>{active.throttle?.toFixed(0) ?? '—'}%</b></span>
            <span>brake <b>{active.brake ? 'on' : 'off'}</b></span>
            <span>delta <b>{typeof active.delta === 'number' ? `${active.delta >= 0 ? '+' : ''}${active.delta.toFixed(3)} s` : '—'}</b></span>
          </>
        ) : (
          <span className="st-faint">Hover the plot for a crosshair readout · traces share one normalised distance axis</span>
        )}
      </div>

      <div className="st-stats">
        <div className="st-stat">
          <span>{model.a.driver} lap</span>
          <b title={`${model.a.lap_time.toFixed(3)} s`}>{model.a.lap_time.toFixed(3)} s</b>
        </div>
        <div className="st-stat">
          <span>{model.b?.driver ?? 'B'} lap</span>
          <b title={model.b ? `${model.b.lap_time.toFixed(3)} s` : undefined}>{model.b?.lap_time.toFixed(3) ?? '—'} {model.b ? 's' : ''}</b>
        </div>
        <div className="st-stat">
          <span>Gap to fastest</span>
          <b data-tone={gap === 0 ? 'gain' : undefined}>{gap === 0 ? 'leader' : `+${gap.toFixed(3)} s`}</b>
        </div>
      </div>
      <p className="st-note" style={{ marginTop: 8 }}>
        {comparison.gap_convention ?? 'Time behind the fastest driver'} · fastest of the pair: <b>{best?.driver ?? '—'}</b>. Distance is normalised per lap; segments are approximate and no corner markers exist on the OpenF1 path.
      </p>
    </>
  );
}
