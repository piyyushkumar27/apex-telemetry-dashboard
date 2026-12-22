'use client';
import { useEffect, useState } from 'react';

/** Shown while the free-tier backend is waking up (see fetchJson in page.tsx). */
export default function WakeBanner() {
  const [waking, setWaking] = useState(false);
  useEffect(() => {
    const onState = (event: Event) => setWaking((event as CustomEvent<string>).detail === 'waking');
    window.addEventListener('apex:backend', onState);
    return () => window.removeEventListener('apex:backend', onState);
  }, []);
  if (!waking) return null;
  return (
    <div role="status" aria-live="polite" className="wake-banner">
      <span className="wake-dot" aria-hidden="true" />
      <span>
        <strong className="wake-title">Waking the analysis backend</strong> — up to ~30 s on free hosting. Retrying automatically.
      </span>
    </div>
  );
}
