'use client';
/* Root of the pit-wall workspace: one screen, no landing page. */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useApi } from '../../lib/api';
import TopBar, { describeTrackStatus } from './TopBar';
import Panel from './Panel';
import TimingTower, { type LapsPayload } from './TimingTower';
import TrackMapPanel from './TrackMapPanel';
import TelemetryTrace, { type ComparisonPayload } from './TelemetryTrace';
import StintGantt, { type StintKey, type TyresPayload } from './StintGantt';
import ReplayStrip from './ReplayStrip';
import GapAttributionPanel from './GapAttributionPanel';
import TyreDegradationPanel from './TyreDegradationPanel';
import StrategyMatrixPanel from './StrategyMatrixPanel';
import DataQualityDrawer from './DataQualityDrawer';
import '../../app/findings.css';
import './workspace.css';

type Schedule = { events: { meeting_key: number; meeting_name: string; location?: string }[] };
type SessionRow = { session_name: string };
type DriverRow = { abbreviation: string; team: string; team_color?: string };

export default function Workspace() {
  const [year, setYear] = useState(2024);
  const [event, setEvent] = useState('');
  const [session, setSession] = useState('');
  const [driverA, setDriverA] = useState('');
  const [driverB, setDriverB] = useState('');
  const [lap, setLap] = useState(1);
  const [replayState, setReplayState] = useState('offline');
  const [stint, setStint] = useState<StintKey | null>(null);
  const [mobileView, setMobileView] = useState<'timing' | 'track' | 'analysis'>('timing');

  const query = useMemo(() => `year=${year}&event=${encodeURIComponent(event)}&session=${encodeURIComponent(session)}`, [year, event, session]);
  const schedule = useApi<Schedule>(`/schedule?year=${year}`);
  const sessions = useApi<{ sessions: SessionRow[] }>(`/sessions?year=${year}&event=${encodeURIComponent(event)}`, Boolean(event));
  const drivers = useApi<{ drivers: DriverRow[] }>(`/drivers?${query}`, Boolean(event && session));
  const laps = useApi<LapsPayload>(`/laps?${query}`, Boolean(event && session));
  const tyres = useApi<TyresPayload>(`/tyres?${query}`, Boolean(event && session));
  const track = useApi<{ traces: never[]; sector_winners: never[] }>(`/track?${query}&driver1=${encodeURIComponent(driverA)}&driver2=${encodeURIComponent(driverB)}&points=600`, Boolean(event && session && driverA && driverB));
  const comparison = useApi<ComparisonPayload>(`/lap-comparison?${query}&driver1=${encodeURIComponent(driverA)}&driver2=${encodeURIComponent(driverB)}&points=600`, Boolean(event && session && driverA && driverB));
  const findings = useApi<any>(`/analysis/findings?${query}&driver1=${encodeURIComponent(driverA)}&driver2=${encodeURIComponent(driverB)}`, Boolean(event && session && driverA && driverB));

  useEffect(() => {
    const list = schedule.data?.events ?? [];
    if (!list.length) return;
    if (!event || !list.some((item) => item.meeting_name === event)) setEvent(list[0].meeting_name);
  }, [schedule.data, event]);

  useEffect(() => {
    const list = (sessions.data?.sessions ?? []).map((row) => row.session_name).filter(Boolean);
    if (!list.length) return;
    if (!session || !list.includes(session)) setSession(list.find((name) => name.toLowerCase().includes('qualifying')) || list[0]);
  }, [sessions.data, session]);

  useEffect(() => {
    const list = (drivers.data?.drivers ?? []).map((row) => row.abbreviation);
    if (!list.length) return;
    if (!driverA || !list.includes(driverA)) setDriverA(list[0]);
    if (!driverB || !list.includes(driverB) || driverB === driverA) setDriverB(list[1] ?? list[0]);
  }, [drivers.data, driverA, driverB]);

  useEffect(() => {
    const rows = laps.data?.laps ?? [];
    const max = rows.reduce((value, row) => Math.max(value, row.lap_number ?? 0), 1);
    if (max >= 1) setLap((current) => Math.min(Math.max(1, current), max));
  }, [laps.data]);

  const driverList = drivers.data?.drivers ?? [];
  const maxLap = (laps.data?.laps ?? []).reduce((value, row) => Math.max(value, row.lap_number ?? 0), 1);
  const status = describeTrackStatus(laps.data?.track_status?.latest);
  const weatherLatest = laps.data?.weather?.latest;

  const pickDriver = useCallback((picked: string) => {
    if (!picked) return;
    if (picked === driverA) return;
    if (picked === driverB) { setDriverB(driverA); setDriverA(picked); return; }
    if (!driverA) { setDriverA(picked); return; }
    if (!driverB) { setDriverB(picked); return; }
    setDriverA(picked);
  }, [driverA, driverB]);

  const meta = (suffix?: string) => (
    <span>{laps.data?.session?.demo_mode ? 'demo payload · ' : ''}{event || 'no event'}{suffix ? ` · ${suffix}` : ''}</span>
  );

  return (
    <div className="pw-root">
      <TopBar
        year={year} events={schedule.data?.events ?? []} event={event}
        sessions={(sessions.data?.sessions ?? []).map((row) => row.session_name)} session={session}
        drivers={driverList} driverA={driverA} driverB={driverB} lap={lap} maxLap={maxLap}
        trackStatus={status} replayState={replayState}
        weather={{ air: weatherLatest?.air_temperature_c ?? null, track: weatherLatest?.track_temperature_c ?? null, humidity: weatherLatest?.humidity_pct ?? null, wind: weatherLatest?.wind_speed_ms ?? null }}
        onYear={(value) => { setYear(value); setEvent(''); setSession(''); }}
        onEvent={(value) => { setEvent(value); setSession(''); }}
        onSession={setSession}
        onDriverA={setDriverA} onDriverB={setDriverB} onLap={setLap}
      />
      <div className="pw-mobile-tabs" role="tablist" aria-label="Workspace view">
        {(['timing', 'track', 'analysis'] as const).map((view) => (
          <button key={view} role="tab" aria-selected={mobileView === view} aria-pressed={mobileView === view}
            onClick={() => setMobileView(view)}>{view}</button>
        ))}
      </div>
      {schedule.error && <div className="pw-panel-body"><div className="pw-empty">Schedule unavailable: {schedule.error}</div></div>}
      <div className="pw-grid" data-view={mobileView}>
        <Panel area="track" hideOn={['timing']} label="Track map" meta={meta(driverA && driverB ? `${driverA} / ${driverB}` : 'select two drivers')} evidence="measured" bodyClass="flush">
          <div style={{ padding: 8, display: 'flex', flexDirection: 'column', gap: 6 }}>
            <TrackMapPanel track={track.data as never} driverA={driverA} driverB={driverB}/>
            <div className="pw-ticker" aria-label="Race control messages">
              {(laps.data?.race_control?.messages ?? []).slice(-6).reverse().map((message, index) => (
                <div key={`${message.at ?? index}-${index}`}>
                  <b>{message.lap !== null && message.lap !== undefined ? `L${message.lap}` : '—'}</b>
                  <em>{message.flag || message.category || 'msg'}</em>
                  <span title={message.message ?? ''}>{message.message ?? '—'}</span>
                </div>
              ))}
              {!(laps.data?.race_control?.messages ?? []).length && <div><b>—</b><em>n/a</em><span>No race-control messages in this payload.</span></div>}
            </div>
          </div>
        </Panel>

        <Panel area="tower" hideOn={['track']} label="Timing tower"
          meta={<>{laps.data?.gap_basis === 'cumulative_lap_time' ? 'gap: cumulative lap time' : 'gap: best-lap delta'} · click a row to select A/B</>}
          evidence="measured" bodyClass="flush">
          <TimingTower laps={laps.data} driverA={driverA} driverB={driverB} onPick={pickDriver}/>
        </Panel>

        <Panel area="gantt" hideOn={['track']} label="Tyre stints"
          meta={<>{tyres.data?.stints?.length ?? 0} stints · {tyres.data?.fuel_correction_seconds_per_lap ?? 0.03} s/lap fuel assumption</>}
          evidence="measured">
          <StintGantt tyres={tyres.data} selected={stint} onSelect={setStint} drivers={[driverA, driverB].filter(Boolean)}/>
        </Panel>

        <Panel area="trace" hideOn={['timing']} label="Telemetry trace"
          meta={driverA && driverB ? `${driverA} vs ${driverB} · distance-normalised` : 'select two drivers'} evidence="measured">
          <TelemetryTrace comparison={comparison.data}/>
        </Panel>

        <Panel area="replay" hideOn={['timing']} label="Simulated live replay" meta={<span>WebSocket · replay of {event || '—'} {session ? `· ${session}` : ''}</span>} evidence="measured">
          <ReplayStrip year={year} event={event} session={session} onState={setReplayState}/>
        </Panel>

        <Panel area="gap" hideOn={['timing', 'track']} label="Gap attribution" evidence="measured"
          meta={<span>official vs explained {driverA && driverB ? `· ${driverA}/${driverB}` : ''}</span>}>
          <GapAttributionPanel findings={findings.data} error={findings.error}/>
        </Panel>

        <Panel area="tyres" hideOn={['timing', 'track']} label="Tyre degradation" evidence="statistical"
          meta={<span>slope + CI · fuel sweep 0.02/0.03/0.04/0.06</span>}>
          <TyreDegradationPanel findings={findings.data} error={findings.error} selected={stint}/>
        </Panel>

        <Panel area="strat" hideOn={['timing', 'track']} label="Pit strategy matrix" evidence="modeled"
          meta={<span>fixed pit loss · traffic/undercuts not modelled</span>}>
          <StrategyMatrixPanel findings={findings.data} error={findings.error}/>
        </Panel>

        <Panel area="quality" hideOn={['timing', 'track']} label="Data quality" evidence="statistical"
          meta={<span>excluded samples · provenance · limitations</span>}>
          <DataQualityDrawer findings={findings.data} error={findings.error} lapsMeta={{ demo: laps.data?.session?.demo_mode, samples: laps.data?.weather?.samples }}/>
        </Panel>
      </div>
      <footer className="pw-footer">
        <span>Apex is an unofficial fan-made project, not affiliated with Formula 1, any team, or any manufacturer.</span>
        <span>Historical data: OpenF1 · replays are simulated, never live timing.</span>
        {tyres.data && <span>lap {lap}/{maxLap}</span>}
      </footer>
    </div>
  );
}
