'use client';
/* 44px instrument strip: session/driver/lap selection, track status, replay state, weather. */

export type TopBarDriver = { abbreviation: string; team?: string };
export type TopBarEvent = { meeting_key: number; meeting_name: string; location?: string };

const STATUS_TONES: Record<string, { label: string; tone: string }> = {
  '1': { label: 'Clear', tone: 'clear' },
  '2': { label: 'Yellow', tone: 'warn' },
  '4': { label: 'SC', tone: 'sc' },
  '5': { label: 'Red flag', tone: 'red' },
  '6': { label: 'VSC', tone: 'sc' },
  '7': { label: 'VSC ending', tone: 'warn' },
};

export function describeTrackStatus(raw?: string | null) {
  if (raw === null || raw === undefined || raw === '') return { label: 'n/a', tone: 'na' as const };
  const codes = String(raw).split(';').map((x) => x.trim()).filter(Boolean);
  const worst = codes.map((code) => STATUS_TONES[code]).find((entry) => entry && entry.tone !== 'clear') || STATUS_TONES[codes[0]] || STATUS_TONES[codes[codes.length - 1]];
  return worst ? { label: worst.label, tone: worst.tone } : { label: `status ${raw}`, tone: 'na' as const };
}

const temp = (value: unknown, unit: string) => (typeof value === 'number' && Number.isFinite(value) ? `${value.toFixed(1)}${unit}` : 'n/a');
const plain = (value: unknown, unit: string) => (typeof value === 'number' && Number.isFinite(value) ? `${Math.round(value)}${unit}` : 'n/a');

export default function TopBar({year,events,event,sessions,session,drivers,driverA,driverB,lap,maxLap,trackStatus,replayState,weather,onYear,onEvent,onSession,onDriverA,onDriverB,onLap}:{
  year:number;events:TopBarEvent[];event:string;sessions:string[];session:string;drivers:TopBarDriver[];
  driverA:string;driverB:string;lap:number;maxLap:number;
  trackStatus:{label:string;tone:string};replayState:string;
  weather:{air?:number|null;track?:number|null;humidity?:number|null;wind?:number|null};
  onYear:(v:number)=>void;onEvent:(v:string)=>void;onSession:(v:string)=>void;
  onDriverA:(v:string)=>void;onDriverB:(v:string)=>void;onLap:(v:number)=>void;
}) {
  return (
    <div className="pw-topbar" role="region" aria-label="Session and driver controls">
      <div className="pw-brand"><i aria-hidden="true"/>Apex Pit Wall</div>
      <div className="pw-divider" aria-hidden="true"/>
      <div className="pw-field"><label htmlFor="pw-year">Season</label>
        <select id="pw-year" className="pw-select" value={year} onChange={(e)=>onYear(Number(e.target.value))}>
          {[2026,2025,2024,2023].map((y)=><option key={y} value={y}>{y}</option>)}
        </select>
      </div>
      <div className="pw-field"><label htmlFor="pw-event">Event</label>
        <select id="pw-event" className="pw-select" value={event} onChange={(e)=>onEvent(e.target.value)} aria-label="Grand Prix">
          <option value="">Select event</option>
          {events.map((item)=><option key={item.meeting_key} value={item.meeting_name}>{item.meeting_name}</option>)}
        </select>
      </div>
      <div className="pw-field"><label htmlFor="pw-session">Session</label>
        <select id="pw-session" className="pw-select" value={session} onChange={(e)=>onSession(e.target.value)} disabled={!event}>
          <option value="">Select session</option>
          {sessions.map((name)=><option key={name} value={name}>{name}</option>)}
        </select>
      </div>
      <div className="pw-divider" aria-hidden="true"/>
      <div className="pw-field"><label htmlFor="pw-driver-a">A</label>
        <select id="pw-driver-a" className="pw-select" value={driverA} onChange={(e)=>onDriverA(e.target.value)} disabled={!drivers.length}>
          <option value="">—</option>
          {drivers.map((d)=><option key={d.abbreviation} value={d.abbreviation}>{d.abbreviation}</option>)}
        </select>
      </div>
      <div className="pw-field"><label htmlFor="pw-driver-b">B</label>
        <select id="pw-driver-b" className="pw-select" value={driverB} onChange={(e)=>onDriverB(e.target.value)} disabled={!drivers.length}>
          <option value="">—</option>
          {drivers.map((d)=><option key={d.abbreviation} value={d.abbreviation}>{d.abbreviation}</option>)}
        </select>
      </div>
      <div className="pw-field"><label htmlFor="pw-lap">Lap</label>
        <select id="pw-lap" className="pw-select" value={lap} onChange={(e)=>onLap(Number(e.target.value))} disabled={maxLap<2}>
          {Array.from({length:Math.max(1,maxLap)},(_,i)=>i+1).map((n)=><option key={n} value={n}>{n}</option>)}
        </select>
      </div>
      <div className="pw-divider" aria-hidden="true"/>
      <span className="pw-pill" data-tone={trackStatus.tone} title="Latest recorded OpenF1 track status"><i aria-hidden="true"/>Track {trackStatus.label}</span>
      <span className="pw-pill" data-tone="live" title="Historical replay — not real-time timing"><i aria-hidden="true"/>SIMULATED LIVE · {replayState}</span>
      <div className="pw-metrics" aria-label="Latest session weather sample">
        <div className="pw-metric"><span>Air</span><b>{temp(weather.air,'°')}</b></div>
        <div className="pw-metric"><span>Track</span><b>{temp(weather.track,'°')}</b></div>
        <div className="pw-metric"><span>Hum</span><b>{plain(weather.humidity,'%')}</b></div>
        <div className="pw-metric"><span>Wind</span><b>{plain(weather.wind,' m/s')}</b></div>
      </div>
    </div>
  );
}
