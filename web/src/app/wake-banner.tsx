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
    <div role="status" aria-live="polite" style={{ position: 'fixed', top: 12, left: '50%', transform: 'translateX(-50%)', zIndex: 1000, maxWidth: 'min(560px, calc(100vw - 32px))', padding: '12px 18px', borderRadius: 14, border: '1px solid rgba(255,255,255,0.14)', background: 'rgba(17,20,26,0.94)', color: '#f2f4f7', fontSize: 14, lineHeight: 1.4, boxShadow: '0 20px 50px -20px rgba(0,0,0,0.8)' }}>
      <strong style={{ color: '#e5392b' }}>Waking the analysis backend</strong> — up to ~30 s on free hosting. Retrying automatically.
    </div>
  );
}
