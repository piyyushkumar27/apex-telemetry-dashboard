'use client';
/* Apex Telemetry Studio shell: one scrollable page, sticky pickers, four content
 * bands and a pinned data-quality footer. Every number comes from the existing
 * endpoints; nothing is derived here that the backend does not already return. */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useApi } from '../../lib/api';
import Card from './Card';
import TopBar, { type TrackStatus } from './TopBar';
import TelemetryCard from './TelemetryCard';
import GapCard from './GapCard';
import TrackCard from './TrackCard';
import StintsCard from './StintsCard';
import TyresCard from './TyresCard';
import StrategyCard from './StrategyCard';
import ReplayCard from './ReplayCard';
import TowerCard from './TowerCard';
import QualityFooter from './QualityFooter';
import type { ComparisonPayload, DriverRow, LapsPayload, Schedule, SessionRow, StintKey, TrackPayload, TyresPayload } from './types';
import '../../app/findings.css';
import './studio.css';

const YEARS = [2026, 2025, 2024, 2023];

const TRACK_STATUS: Record<string, TrackStatus> = {
  '1': { label: 'Track clear', tone: 'clear' },
  '2': { label: 'Yellow flag', tone: 'warn' },
  '4': { label: 'Safety car', tone: 'warn' },
  '5': { label: 'Red flag', tone: 'alert' },
  '6': { label: 'Virtual SC', tone: 'warn' },
  '7': { label: 'VSC ending', tone: 'warn' },
};

const describeStatus = (code: string | null | undefined): TrackStatus | null => (code ? TRACK_STATUS[String(code).trim()] ?? null : null);

export default function Studio() {
  const [year, setYear] = useState(2024);
  const [event, setEvent] = useState('');
  const [session, setSession] = useState('');
  const [driverA, setDriverA] = useState('');
  const [driverB, setDriverB] = useState('');
  const [lap, setLap] = useState(1);
  const [stint, setStint] = useState<StintKey | null>(null);
  const [wake, setWake] = useState<'idle' | 'waking'>('idle');
  const [replay, setReplay] = useState<{ active: boolean; state: string }>({ active: false, state: 'idle' });

  const query = useMemo(
    () => `year=${year}&event=${encodeURIComponent(event)}&session=${encodeURIComponent(session)}`,
    [year, event, session],
  );
  const pairQuery = `${query}&driver1=${encodeURIComponent(driverA)}&driver2=${encodeURIComponent(driverB)}`;
  const ready = Boolean(event && session);
  const pairReady = ready && Boolean(driverA && driverB);

  const schedule = useApi<Schedule>(`/schedule?year=${year}`);
  const sessions = useApi<{ sessions: SessionRow[] }>(`/sessions?year=${year}&event=${encodeURIComponent(event)}`, Boolean(event));
  const drivers = useApi<{ drivers: DriverRow[] }>(`/drivers?${query}`, ready);
  const laps = useApi<LapsPayload>(`/laps?${query}`, ready);
  const tyres = useApi<TyresPayload>(`/tyres?${query}`, ready);
  const track = useApi<TrackPayload>(`/track?${pairQuery}&points=700`, pairReady);
  const comparison = useApi<ComparisonPayload>(`/lap-comparison?${pairQuery}&points=700`, pairReady);
  const findings = useApi<any>(`/analysis/findings?${pairQuery}`, pairReady);

  const events = useMemo(() => (schedule.data?.events ?? []).map((row) => row.meeting_name), [schedule.data]);

  useEffect(() => {
    if (!events.length) return;
    if (!event || !events.includes(event)) setEvent(events[0]);
  }, [events, event]);

  useEffect(() => {
    const list = (sessions.data?.sessions ?? []).map((row) => row.session_name).filter(Boolean);
    if (!list.length) return;
    if (!session || !list.includes(session)) setSession(list.find((name) => name.toLowerCase().includes('qualifying')) || list[0]);
  }, [sessions.data, session]);

  useEffect(() => {
    const list = (drivers.data?.drivers ?? []).map((row) => row.abbreviation);
    if (!list.length) return;
    if (!driverA || !list.includes(driverA)) setDriverA(list[0]);
    if (!driverB || !list.includes(driverB) || (driverB === driverA && list.length > 1)) setDriverB(list[1] ?? list[0]);
  }, [drivers.data, driverA, driverB]);

  useEffect(() => {
    const max = (laps.data?.laps ?? []).reduce((value, row) => Math.max(value, row.lap_number ?? 0), 1);
    if (max >= 1) setLap((current) => Math.min(Math.max(1, current), max));
  }, [laps.data]);

  useEffect(() => {
    const onBackend = (event_: Event) => setWake((event_ as CustomEvent).detail === 'waking' ? 'waking' : 'idle');
    window.addEventListener('apex:backend', onBackend as EventListener);
    return () => window.removeEventListener('apex:backend', onBackend as EventListener);
  }, []);

  const pickDriver = useCallback((picked: string) => {
    if (!picked) return;
    if (picked === driverA) return;
    if (picked === driverB) { setDriverB(driverA); setDriverA(picked); return; }
    if (!driverA) { setDriverA(picked); return; }
    if (!driverB) { setDriverB(picked); return; }
    setDriverA(picked);
  }, [driverA, driverB]);

  const onReplayState = useCallback((state: string, active: boolean) => {
    setReplay((current) => (current.state === state && current.active === active ? current : { state, active }));
  }, []);

  const driverRows = drivers.data?.drivers ?? [];
  const driverNames = driverRows.map((row) => row.abbreviation);
  const maxLap = (laps.data?.laps ?? []).reduce((value, row) => Math.max(value, row.lap_number ?? 0), 1);
  const weatherLatest = laps.data?.weather?.latest;
  const status = describeStatus(laps.data?.track_status?.latest);
  const demo = Boolean(laps.data?.session?.demo_mode);
  const gap = findings.data?.qualifying_gap;
  const gapMeta = gap?.available
    ? `official ${Number(gap.official_gap_s) >= 0 ? '+' : ''}${Number(gap.official_gap_s).toFixed(3)} s`
    : 'single-lap decomposition';
  const stintCount = tyres.data?.stints?.length ?? 0;

  const waiting = (result: { data?: unknown; error?: string }) => !result.data && !result.error;

  return (
    <div className="st-root">
      <TopBar
        year={year} years={YEARS} events={events} event={event}
        sessions={(sessions.data?.sessions ?? []).map((row) => row.session_name)} session={session}
        drivers={driverRows} driverA={driverA} driverB={driverB} lap={lap} maxLap={maxLap}
        weather={{
          air: weatherLatest?.air_temperature_c ?? null,
          track: weatherLatest?.track_temperature_c ?? null,
          humidity: weatherLatest?.humidity_pct ?? null,
          wind: weatherLatest?.wind_speed_ms ?? null,
        }}
        trackStatus={status} replay={replay} wake={wake} demo={demo}
        onYear={(value) => { setYear(value); setEvent(''); setSession(''); }}
        onEvent={(value) => { setEvent(value); setSession(''); }}
        onSession={setSession}
        onDriverA={setDriverA} onDriverB={setDriverB} onLap={setLap}
      />

      <main className="st-main">
        <div className="st-row st-row-hero" data-shot="hero">
          <div className="st-col">
            <Card
              title="Telemetry trace"
              subtitle={`${driverA || 'A'} vs ${driverB || 'B'} · distance-normalised · crosshair readout`}
              meta={comparison.data?.gap_convention ?? 'speed / throttle / brake / delta'}
              evidence="measured"
              loading={pairReady && waiting(comparison)}
              skeleton="chart"
            >
              <TelemetryCard comparison={comparison.data} error={comparison.error}/>
            </Card>

            <Card
              title="Gap attribution & residual"
              subtitle="Official gap against explained segments, residual reported separately"
              meta={gapMeta}
              evidence="measured"
              loading={pairReady && waiting(findings)}
              skeleton="rows"
            >
              <GapCard findings={findings.data} error={findings.error} driverA={driverA} driverB={driverB}/>
            </Card>
          </div>

          <div className="st-col st-col-rail">
            <Card
              title="Track map"
              subtitle={`${driverA || 'A'} / ${driverB || 'B'} · faster-sector overlay`}
              meta={comparison.data ? `${comparison.data.corners?.length ? 'sector ticks' : 'samples'}` : 'X/Y samples'}
              evidence="measured"
              loading={pairReady && waiting(track)}
              skeleton="map"
            >
              <TrackCard track={track.data} driverA={driverA} driverB={driverB} error={track.error}/>
            </Card>

            <Card
              title="Tyre stint gantt"
              subtitle="Full field · click a stint to inspect its fit"
              meta={`${stintCount} stints`}
              evidence="measured"
              loading={ready && waiting(tyres)}
              skeleton="rows"
            >
              <StintsCard tyres={tyres.data} drivers={driverNames} selected={stint} onSelect={setStint} error={tyres.error}/>
            </Card>
          </div>
        </div>

        <div className="st-row st-row-trio">
          <Card
            title="Tyre degradation & fuel sensitivity"
            subtitle="Slope with 95% interval, eligibility feedback, correction sweep"
            meta="0.02 / 0.03 / 0.04 / 0.06"
            evidence="statistical"
            loading={pairReady && waiting(findings)}
            skeleton="rows"
          >
            <TyresCard findings={findings.data} error={findings.error} selected={stint}/>
          </Card>

          <Card
            title="Pit strategy matrix"
            subtitle="One-stop against two-stop under the fixed pit-loss model"
            meta="traffic/undercuts not modelled"
            evidence="modeled"
            loading={pairReady && waiting(findings)}
            skeleton="rows"
          >
            <StrategyCard findings={findings.data} error={findings.error}/>
          </Card>

          <Card
            title="Simulated live replay"
            subtitle={session ? `${event || 'event'} · ${session}` : 'Historical WebSocket replay'}
            meta="SIMULATED LIVE"
            loading={false}
          >
            <ReplayCard year={year} event={event} session={session} onState={onReplayState}/>
          </Card>
        </div>

        <Card
          id="st-tower-card"
          title="Timing tower & lap history"
          subtitle="Latest lap per driver · click a row to set Driver A, then Driver B"
          meta={laps.data?.gap_basis === 'cumulative_lap_time' ? 'gap: cumulative lap time' : 'gap: best-lap delta'}
          evidence="measured"
          collapsible
          loading={ready && waiting(laps)}
          skeleton="table"
          bodyClass="flush"
        >
          <TowerCard laps={laps.data} driverA={driverA} driverB={driverB} onPick={pickDriver} error={laps.error}/>
        </Card>
      </main>

      <QualityFooter findings={findings.data} error={findings.error} meta={{ demo, event, session }}/>
    </div>
  );
}
