'use client';

import { useEffect, useState } from 'react';
import { announceBackend, type BackendEvent, type BackendState } from '../lib/api';

/**
 * Slim status strip for the free-tier backend. It sits in normal flow at the very top of the
 * page, so it never covers the nav or the KPI cards (the previous fixed pill did).
 *
 * waking   -> the first request is waiting on a sleeping backend
 * snapshot -> the proxy served the checked-in snapshot instead of calling the backend
 */
export default function WakeBanner() {
  const [event, setEvent] = useState<BackendEvent | null>(null);
  const state = event?.state ?? null;

  useEffect(() => {
    const onState = (incoming: Event) => {
      const detail = (incoming as CustomEvent<BackendEvent | string>).detail;
      setEvent(typeof detail === 'string' ? { state: detail as BackendState } : (detail ?? null));
    };
    window.addEventListener('apex:backend', onState);
    // A slow first byte must be visible too, even before any request settles.
    const firstByte = window.setTimeout(() => announceBackend('waking'), 3500);
    return () => {
      window.removeEventListener('apex:backend', onState);
      window.clearTimeout(firstByte);
    };
  }, []);

  if (state !== 'waking' && state !== 'snapshot') return null;
  let captured = '';
  try {
    if (event?.capturedAt) captured = new Date(event.capturedAt).toLocaleDateString(undefined, { day: '2-digit', month: 'short', year: 'numeric' });
  } catch {
    captured = '';
  }

  return (
    <div role="status" aria-live="polite" className={`wake-banner ${state === 'snapshot' ? 'is-snapshot' : 'is-waking'}`}>
      <span className="wake-dot" aria-hidden="true" />
      {state === 'snapshot' ? (
        <span>
          <strong className="wake-title">Offline snapshot</strong>
          <span className="wake-copy">
            {' '}
            — the analysis backend is asleep, so these are the last captured numbers for this session
            {captured ? ` (captured ${captured})` : ''}. They refresh automatically once it wakes.
          </span>
        </span>
      ) : (
        <span>
          <strong className="wake-title">Waking the analysis backend</strong>
          <span className="wake-copy"> — up to ~30 s on free hosting. Cached data is shown meanwhile and retried automatically.</span>
        </span>
      )}
    </div>
  );
}
