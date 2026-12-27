'use client';
/* Compact SIMULATED LIVE replay strip. The payload's own `source` string and
 * `real_live` flag drive the labelling; nothing is relabelled as real-time. */
import { useEffect, useMemo, useRef, useState } from 'react';

type Packet = { event_id?: number; kind?: string; type?: string; timestamp?: string; payload?: Record<string, unknown>; state?: string; source?: string; real_live?: boolean };

export default function ReplayStrip({year,event,session,onState}:{
  year:number; event:string; session:string; onState:(state:string)=>void;
}) {
  const [items, setItems] = useState<Packet[]>([]);
  const [state, setState] = useState('offline');
  const [source, setSource] = useState('SIMULATED LIVE (historical replay)');
  const [playing, setPlaying] = useState(true);
  const [speed, setSpeed] = useState(1);
  const [cursor, setCursor] = useState(0);
  const lastId = useRef(0);
  const socketRef = useRef<WebSocket | null>(null);

  useEffect(() => { onState(state); }, [state, onState]);

  useEffect(() => {
    if (!session) return;
    let closed = false;
    let retry = 0;
    let timer = 0;
    setItems([]);
    setCursor(0);
    lastId.current = 0;
    const connect = () => {
      if (closed) return;
      const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
      const base = process.env.NEXT_PUBLIC_LIVE_WS_URL?.replace(/\/+$/, '') || `${scheme}://${location.host}`;
      const url = `${base}/live/${encodeURIComponent(session)}?mode=replay&year=${year}&event=${encodeURIComponent(event)}&speed=${speed}&after_id=${lastId.current}`;
      const socket = new WebSocket(url);
      socketRef.current = socket;
      socket.onopen = () => { retry = 0; setState('connected'); };
      socket.onmessage = (message) => {
        try {
          const packet = JSON.parse(message.data) as Packet;
          if (packet.type === 'hello') { setSource(packet.source || 'SIMULATED LIVE (historical replay)'); setState(packet.state || 'connected'); return; }
          if (packet.type === 'source_state') { setState(packet.state || 'offline'); return; }
          if (packet.type === 'heartbeat') { setState(packet.state || 'connected'); return; }
          if (packet.type === 'error') { setState('offline'); return; }
          if (packet.event_id) lastId.current = packet.event_id;
          setItems((old) => { const next = [...old, packet]; return next.length > 160 ? next.slice(-160) : next; });
        } catch { /* ignore malformed frames */ }
      };
      socket.onclose = () => {
        if (closed) return;
        setState('reconnecting');
        timer = window.setTimeout(connect, Math.min(15000, 500 * 2 ** retry++));
      };
      socket.onerror = () => setState('reconnecting');
    };
    connect();
    return () => {
      closed = true;
      if (timer) clearTimeout(timer);
      socketRef.current?.close();
    };
  }, [year, event, session, speed]);

  useEffect(() => {
    if (playing && items.length) setCursor(items.length - 1);
  }, [items, playing]);

  const active = items[cursor];
  const summary = useMemo(() => {
    if (!active) return null;
    const payload = active.payload ?? {};
    const entries = Object.entries(payload).filter(([, value]) => value !== null && value !== undefined).slice(0, 4);
    return entries.map(([key, value]) => `${key}: ${String(value)}`).join(' · ');
  }, [active]);

  return (
    <div className="pw-replay">
      <div className="pw-replay-controls">
        <button type="button" className="pw-btn" aria-pressed={playing} onClick={() => setPlaying((value) => !value)}>
          {playing ? 'Pause' : 'Play'}
        </button>
        <label className="pw-note" htmlFor="pw-speed" style={{ display: 'none' }}>Replay speed</label>
        <select id="pw-speed" className="pw-select" value={speed} onChange={(e) => setSpeed(Number(e.target.value))} aria-label="Replay speed">
          {[1, 2, 5].map((value) => <option key={value} value={value}>{value}×</option>)}
        </select>
        <input type="range" min={0} max={Math.max(0, items.length - 1)} value={Math.max(0, Math.min(cursor, items.length - 1))}
          aria-label="Replay buffer scrub" onChange={(e) => { setPlaying(false); setCursor(Number(e.target.value)); }} disabled={items.length < 2}/>
        <span className="pw-pill" data-tone={state === 'connected' ? 'clear' : 'warn'} title={`WebSocket state: ${state}`}>{state}</span>
        <span className="pw-note">{items.length} frames</span>
      </div>
      <div className="pw-note">{source}</div>
      <div className="pw-feed" role="log" aria-live="polite" aria-label="Replay frames">
        {items.length ? items.slice().reverse().slice(0, 40).map((packet, index) => {
          const position = items.length - 1 - index;
          return (
            <div key={packet.event_id ?? position} data-active={position === cursor}>
              <i>{packet.timestamp ? new Date(packet.timestamp).toLocaleTimeString() : '—'}</i>
              <b>{packet.kind || packet.type || 'sample'}</b>
              <span>{Object.entries(packet.payload ?? {}).filter(([, value]) => value !== null && value !== undefined).slice(0, 4).map(([key, value]) => `${key}: ${String(value)}`).join(' · ') || '—'}</span>
            </div>
          );
        }) : <div><i>—</i><b>waiting</b><span>No replay frames yet. SIMULATED LIVE replays a historical session; it is not real-time timing.</span></div>}
      </div>
      {active && summary && <div className="pw-note">frame {cursor + 1}/{items.length} · {summary}</div>}
    </div>
  );
}
