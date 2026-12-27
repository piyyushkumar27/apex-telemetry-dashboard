'use client';
/* Compact sticky studio bar: session pickers, driver A/B, lap, real weather values,
 * SIMULATED LIVE + demo pills and a slim inline wake indicator (never an overlay). */
import type { DriverRow } from './types';

export type WeatherProps = { air: number | null; track: number | null; humidity: number | null; wind: number | null };
export type TrackStatus = { label: string; tone: 'clear' | 'warn' | 'alert' };

const value = (input: number | null, digits: number, suffix: string) =>
  typeof input === 'number' && Number.isFinite(input) ? `${input.toFixed(digits)}${suffix}` : '—';

function ApexMark() {
  return (
    <svg className="st-mark" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d="M3.4 20 12 4.6 20.6 20" fill="none" stroke="#e8eef6" strokeWidth="2.1" strokeLinejoin="round" strokeLinecap="round"/>
      <path d="M7.6 20 12 11.9 16.4 20" fill="none" stroke="#b65cff" strokeWidth="2.1" strokeLinejoin="round" strokeLinecap="round"/>
      <path d="M3.4 20h5.2" stroke="#e53935" strokeWidth="2.1" strokeLinecap="round"/>
    </svg>
  );
}

export default function TopBar({year,years,events,event,sessions,session,drivers,driverA,driverB,lap,maxLap,weather,trackStatus,replay,wake,demo,onYear,onEvent,onSession,onDriverA,onDriverB,onLap}:{
  year: number; years: number[]; events: string[]; event: string;
  sessions: string[]; session: string;
  drivers: DriverRow[]; driverA: string; driverB: string; lap: number; maxLap: number;
  weather: WeatherProps;
  trackStatus: TrackStatus | null;
  replay: { active: boolean; state: string };
  wake: 'idle' | 'waking';
  demo: boolean;
  onYear: (year: number) => void;
  onEvent: (event: string) => void;
  onSession: (session: string) => void;
  onDriverA: (driver: string) => void;
  onDriverB: (driver: string) => void;
  onLap: (lap: number) => void;
}) {
  return (
    <header className="st-topbar">
      <div className="st-topbar-inner">
        <div className="st-brand">
          <ApexMark/>
          <span className="st-brand-text">
            <span className="st-brand-name">Apex</span>
            <span className="st-brand-sub">Telemetry Studio</span>
          </span>
        </div>
        <span className="st-vrule" aria-hidden="true"/>

        <div className="st-controls">
          <div className="st-field">
            <label htmlFor="st-year">Season</label>
            <select id="st-year" className="st-select" value={year} onChange={(event_) => onYear(Number(event_.target.value))}>
              {years.map((option) => <option key={option} value={option}>{option}</option>)}
            </select>
          </div>
          <div className="st-field">
            <label htmlFor="st-event">Event</label>
            <select id="st-event" className="st-select" style={{ maxWidth: 196 }} value={event} onChange={(event_) => onEvent(event_.target.value)} disabled={!events.length}>
              {!events.length && <option value="">No events</option>}
              {events.map((option) => <option key={option} value={option}>{option}</option>)}
            </select>
          </div>
          <div className="st-field">
            <label htmlFor="st-session">Session</label>
            <select id="st-session" className="st-select" value={session} onChange={(event_) => onSession(event_.target.value)} disabled={!sessions.length}
              style={{ maxWidth: 138 }}>
              {!sessions.length && <option value="">—</option>}
              {sessions.map((option) => <option key={option} value={option}>{option}</option>)}
            </select>
          </div>
          <div className="st-field">
            <label htmlFor="st-driver-a">Driver A</label>
            <select id="st-driver-a" className="st-select" value={driverA} onChange={(event_) => onDriverA(event_.target.value)} disabled={!drivers.length}
              style={{ maxWidth: 118 }}>
              {!drivers.length && <option value="">—</option>}
              {drivers.map((driver) => <option key={driver.abbreviation} value={driver.abbreviation}>{driver.abbreviation} · {driver.team}</option>)}
            </select>
          </div>
          <span className="st-vs" aria-hidden="true">VS</span>
          <div className="st-field">
            <label htmlFor="st-driver-b">Driver B</label>
            <select id="st-driver-b" className="st-select" value={driverB} onChange={(event_) => onDriverB(event_.target.value)} disabled={!drivers.length}
              style={{ maxWidth: 118 }}>
              {!drivers.length && <option value="">—</option>}
              {drivers.map((driver) => <option key={driver.abbreviation} value={driver.abbreviation}>{driver.abbreviation} · {driver.team}</option>)}
            </select>
          </div>
          <div className="st-field">
            <label htmlFor="st-lap">Lap</label>
            <input id="st-lap" className="st-input" type="number" min={1} max={Math.max(1, maxLap)} value={lap}
              onChange={(event_) => {
                const next = Number(event_.target.value);
                if (Number.isFinite(next)) onLap(Math.min(Math.max(1, Math.round(next)), Math.max(1, maxLap)));
              }}
              aria-label={`Lap number, 1 to ${Math.max(1, maxLap)}`}/>
          </div>
        </div>

        <div className="st-topbar-right">
          <div className="st-metrics" aria-label="Session weather — latest sample">
            <div className="st-metric"><span>Air</span><b>{value(weather.air, 1, '°C')}</b></div>
            <div className="st-metric"><span>Track</span><b>{value(weather.track, 1, '°C')}</b></div>
            <div className="st-metric"><span>Humidity</span><b>{value(weather.humidity, 0, '%')}</b></div>
            <div className="st-metric"><span>Wind</span><b>{value(weather.wind, 1, ' m/s')}</b></div>
          </div>
          {trackStatus && (
            <span className="st-pill" data-tone={trackStatus.tone} title={`Track status reported by OpenF1: ${trackStatus.label}`}>
              <i aria-hidden="true"/>{trackStatus.label}
            </span>
          )}
          {demo && <span className="st-pill" data-tone="warn" title="OpenF1 is unreachable from this environment, so the built-in demo session is served.">Demo data</span>}
          <span className="st-pill" data-tone={replay.state === 'connected' ? 'live' : undefined}
            title={replay.active ? `Replay socket ${replay.state}` : 'Replay idle — start it from the replay card'}>
            <i aria-hidden="true"/>{replay.active ? 'Simulated live' : 'Replay idle'}
          </span>
          {wake === 'waking' && (
            <span className="st-wake" role="status"><i aria-hidden="true"/>Waking analysis backend… retrying</span>
          )}
        </div>
      </div>
    </header>
  );
}
