'use client';
/* Pinned data-quality bar: a slim 44px footer by default that expands upward to
 * excluded stints/races, eligibility counters, provenance and OpenF1 caveats.
 * Cache freshness is not exposed by the API and is reported as n/a. */
import { useState } from 'react';

const num = (value: unknown, digits = 4) => (Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : '—');

export default function QualityFooter({findings,error,meta}:{
  findings?: any;
  error?: string;
  meta: { demo: boolean; event: string; session: string };
}) {
  const [open, setOpen] = useState(false);
  const tyres = findings?.tyres;
  const strategy = findings?.strategy;
  const metadata = findings?.metadata;
  const flagged: any[] = tyres?.negative_slope_stints ?? [];
  const excludedRaces: any[] = strategy?.excluded_races ?? [];
  const summary = [
    flagged.length ? `${flagged.length} excluded stint${flagged.length === 1 ? '' : 's'}` : 'no excluded stints',
    excludedRaces.length ? `${excludedRaces.length} excluded race${excludedRaces.length === 1 ? '' : 's'}` : 'no excluded races',
    `cache freshness n/a`,
  ];

  return (
    <div className="st-quality">
      {open && (
        <div className="st-quality-panel" id="st-quality-panel">
          <div className="st-quality-grid">
            <div>
              <b>Excluded stints · negative slope</b>
              {flagged.length ? (
                <ul>{flagged.slice(0, 6).map((row, index) => (
                  <li key={`${row.driver}-${row.stint}-${index}`}>{row.driver} stint {row.stint} · {row.compound} · slope <span className="st-mono">{num(row.slope_s_per_lap)}</span> · n={row.laps}</li>
                ))}{flagged.length > 6 && <li>+{flagged.length - 6} more</li>}</ul>
              ) : <span className="st-faint">None flagged in this session.</span>}
            </div>
            <div>
              <b>Excluded validation races</b>
              {excludedRaces.length ? (
                <ul>{excludedRaces.slice(0, 5).map((race, index) => (
                  <li key={`${race.race ?? index}`}>{race.race}: {race.reason}</li>
                ))}{excludedRaces.length > 5 && <li>+{excludedRaces.length - 5} more</li>}</ul>
              ) : <span className="st-faint">None recorded.</span>}
            </div>
            <div>
              <b>Eligibility counters</b>
              <ul>
                <li>Clean laps: <span className="st-mono">{tyres?.excluded?.used ?? 0}</span> used, <span className="st-mono">{tyres?.excluded?.excluded ?? 0}</span> excluded of <span className="st-mono">{tyres?.excluded?.total ?? 0}</span></li>
                <li>Stints too short: <span className="st-mono">{tyres?.excluded?.stints_excluded_too_few_laps ?? 0}</span> · few tyre ages: <span className="st-mono">{tyres?.excluded?.stints_excluded_insufficient_age_range ?? 0}</span></li>
                <li>Minimums: <span className="st-mono">{tyres?.minimum_laps_per_stint ?? 12}</span> laps, 3 tyre ages, 3 stints per group, <span className="st-mono">{strategy?.minimum_conclusive_races ?? 8}</span> races</li>
              </ul>
            </div>
            <div>
              <b>Provenance</b>
              <ul>
                <li>Source: {metadata?.source ?? 'n/a'}</li>
                <li>Session: {metadata?.event ?? meta.event ?? 'n/a'} {metadata?.year ?? ''} · {metadata?.qualifying_session ?? meta.session ?? 'n/a'} / {metadata?.race_session ?? 'n/a'}</li>
                <li>Payload: {meta.demo ? 'built-in demo session (OpenF1 unreachable)' : 'OpenF1 historical'}</li>
                <li>Cache freshness: <span className="st-faint">n/a — not exposed by the API</span></li>
              </ul>
            </div>
            <div>
              <b>Known OpenF1 limitations</b>
              <ul>
                {(metadata?.known_limitations ?? ['Findings payload unavailable, so its caveats cannot be listed.']).map((line: string) => <li key={line}>{line}</li>)}
              </ul>
            </div>
            {error && <div><b>Findings error</b><span className="st-mono" style={{ fontSize: 10.5 }}>{error}</span></div>}
          </div>
        </div>
      )}
      <div className="st-quality-bar">
        <strong>Data quality</strong>
        <span className="st-dot" aria-hidden="true"/>
        {summary.map((item, index) => (
          <span key={item} style={{ display: 'contents' }}>
            <span className={index === 2 ? 'st-faint hide-sm' : undefined}>{item}</span>
            {index < summary.length - 1 && <span className="st-dot" aria-hidden="true"/>}
          </span>
        ))}
        <span className="spacer"/>
        <span className="st-faint hide-sm">{meta.demo ? 'Demo payload' : 'OpenF1 historical'} · SIMULATED LIVE replays</span>
        <button type="button" className="st-quality-toggle" aria-expanded={open} aria-controls="st-quality-panel"
          onClick={() => setOpen((value) => !value)}>
          {open ? 'Hide detail' : 'Show detail'}
          <span className="st-chevron" aria-hidden="true" style={{ width: 18, height: 18, border: 0, background: 'transparent' }}>{open ? '▾' : '▴'}</span>
        </button>
      </div>
    </div>
  );
}
