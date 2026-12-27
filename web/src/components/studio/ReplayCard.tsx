'use client';
/* Compact SIMULATED LIVE replay card. Nothing streams until the user starts it, so
 * an idle card is never a large empty quadrant. The payload's own source string and
 * real_live flag drive the labelling; nothing is relabelled as real-time timing. */
import { useEffect, useRef, useState } from 'react';

type Packet = {
  event_id?: number; kind?: string; type?: string; timestamp?: string;
  payload?: Record<string, unknown>; state?: string; source?: string; real_live?: boolean;
};
type ReplayState = 'idle' | 'connecting' | 'connected' | 'reconnecting' | 'offline' | 'ended';

const summarise = (payload: Record<string, unknown> | undefined) =>
  Object.entries(payload ?? {})
    .filter(([, value]) => value !== null && value !== undefined && typeof value !== 'object')
    .slice(0, 3)
    .map(([key, value]) => `${key} ${String(value)}`)
    .join(' · ') || '—';

export default function ReplayCard({year,event,session,onState}:{
  year: number; event: string; session: string; onState: (state: ReplayState, active: boolean) => void;
}) {
  const [started, setStarted] = useState(false);
  const [shape, setShape] = useState<ReplayState>('idle');
  const [source, setSource] = useState('SIMULATED LIVE (historical replay)');
  const [items, setItems] = useState<Packet[]>([]);
  const [playing, setPlaying] = useState(true);
  const [speed, setSpeed] = useState(1);
  const [cursor, setCursor] = useState(0);
  const lastId = useRef(0);
  const socketRef = useRef<WebSocket | null>(null);

  useEffect(() => { onState(shape, started); }, [shape, started, onState]);
  useEffect(() => { setStarted(false); setItems([]); setCursor(0); setShape('idle'); }, [year, event, session]);

  useEffect(() => {
    if (!started || !session) return;
    let closed = false;
    let retry = 0;
    let timer = 0;
    setShape('connecting');
    const connect = () => {
      if (closed) return;
      const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
      const base = process.env.NEXT_PUBLIC_LIVE_WS_URL?.replace(/\/+$/, '') || `${scheme}://${location.host}`;
      const url = `${base}/live/${encodeURIComponent(session)}?mode=replay&year=${year}&event=${encodeURIComponent(event)}&speed=${speed}&after_id=${lastId.current}`;
      const socket = new WebSocket(url);
      socketRef.current = socket;
      socket.onopen = () => { retry = 0; setShape('connected'); };
      socket.onmessage = (message) => {
        try {
          const packet = JSON.parse(message.data) as Packet;
          if (packet.type === 'hello') { setSource(packet.source || 'SIMULATED LIVE (historical replay)'); setShape(packet.state === 'ended' ? 'ended' : 'connected'); return; }
          if (packet.type === 'source_state') { setShape((packet.state as ReplayState) || 'offline'); return; }
          if (packet.type === 'heartbeat') return;
          if (packet.type === 'error') { setShape('offline'); return; }
          if (packet.event_id) lastId.current = packet.event_id;
          setItems((old) => { const next = [...old, packet]; return next.length > 120 ? next.slice(-120) : next; });
        } catch { /* ignore malformed frames */ }
      };
      socket.onclose = () => {
        if (closed) return;
        setShape('reconnecting');
        timer = window.setTimeout(connect, Math.min(15000, 500 * 2 ** retry++));
      };
      socket.onerror = () => setShape('reconnecting');
    };
    connect();
    return () => {
      closed = true;
      if (timer) clearTimeout(timer);
      socketRef.current?.close();
      socketRef.current = null;
    };
  }, [started, year, event, session, speed]);

  useEffect(() => { if (playing && items.length) setCursor(items.length - 1); }, [items, playing]);

  const stop = () => {
    setStarted(false);
    setShape('idle');
    socketRef.current?.close();
    socketRef.current = null;
  };

  if (!started) {
    return (
      <div className="st-replay">
        <div className="st-empty" style={{ minHeight: 116 }}>
          <b>Start replay to load frames</b>
          <span>Replays a completed session over WebSocket. Labelled SIMULATED LIVE — never real-time timing.</span>
        </div>
        <div className="st-replay-controls">
          <button type="button" className="st-btn" data-primary="true" onClick={() => setStarted(true)} disabled={!session}>
            <span aria-hidden="true">▶</span>Start replay
          </button>
          <span className="st-pill" title="Replay is idle; no socket is open">Replay idle</span>
        </div>
        <div className="st-replay-meta"><span>{session ? `${event || 'event'} · ${session}` : 'Select a session first'}</span></div>
      </div>
    );
  }

  const active = items[Math.max(0, Math.min(cursor, items.length - 1))];
  const latest = items.slice(-3).reverse();

  return (
    <div className="st-replay">
      <div className="st-replay-controls">
        <button type="button" className="st-btn" data-primary="true" onClick={() => setPlaying((value) => !value)} aria-pressed={playing}>
          <span aria-hidden="true">{playing ? '❚❚' : '▶'}</span>{playing ? 'Pause' : 'Play'}
        </button>
        <select className="st-select" style={{ height: 28, maxWidth: 76 }} value={speed} onChange={(event_) => setSpeed(Number(event_.target.value))}
          aria-label="Replay speed">
          {[1, 2, 5].map((option) => <option key={option} value={option}>{option}×</option>)}
        </select>
        <button type="button" className="st-btn" onClick={stop} title="Close the replay socket">Stop</button>
        <span className="st-pill" data-tone={shape === 'connected' ? 'live' : shape === 'offline' ? 'alert' : 'warn'} title={`WebSocket state: ${shape}`}>
          <i aria-hidden="true"/>{shape === 'connected' ? 'Simulated live' : shape}
        </span>
      </div>
      <input type="range" min={0} max={Math.max(0, items.length - 1)} value={Math.max(0, Math.min(cursor, items.length - 1))}
        aria-label="Replay buffer scrub" disabled={items.length < 2}
        onChange={(event_) => { setPlaying(false); setCursor(Number(event_.target.value)); }}/>
      <div className="st-replay-meta">
        <span>frame <b className="st-num">{items.length ? `${Math.min(cursor + 1, items.length)}/${items.length}` : '0'}</b></span>
        <span>lap <b className="st-num">{active?.payload && 'lap' in active.payload ? String(active.payload.lap ?? '—') : '—'}</b></span>
        <span className="st-faint" title={source}>{source}</span>
      </div>
      {items.length ? (
        <div className="st-feed" role="log" aria-live="polite" aria-label="Latest replay frames">
          {latest.map((packet, index) => (
            <div key={packet.event_id ?? index} data-active={index === 0}>
              <i>{packet.timestamp ? new Date(packet.timestamp).toLocaleTimeString() : '—'}</i>
              <b>{packet.kind || packet.type || 'sample'}</b>
              <span title={summarise(packet.payload)}>{summarise(packet.payload)}</span>
            </div>
          ))}
        </div>
      ) : (
        <div className="st-replay-meta"><span className="st-faint">Waiting for the first frame…</span></div>
      )}
    </div>
  );
}
