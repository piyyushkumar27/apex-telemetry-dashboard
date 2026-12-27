'use client';
/* Collapsible data-quality drawer: what was excluded and where the data came from.
 * Anything the API does not expose (cache freshness) is reported as n/a. */
import { useState } from 'react';

const num = (value: unknown, digits = 4) => (Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : 'n/a');

export default function DataQualityDrawer({findings,error,lapsMeta}:{findings?:any;error?:string;lapsMeta?:{demo?:boolean;samples?:number}}) {
  const [open, setOpen] = useState(true);
  const tyres = findings?.tyres;
  const strategy = findings?.strategy;
  const metadata = findings?.metadata;
  const flagged: any[] = tyres?.negative_slope_stints ?? [];
  const excludedRaces: any[] = strategy?.excluded_races ?? [];

  return (
    <div style={{ display: 'grid', gap: 8 }}>
      <button type="button" className="pw-drawer-head" onClick={() => setOpen((value) => !value)} aria-expanded={open}>
        Data quality & excluded samples <i>{open ? 'collapse −' : 'expand +'}</i>
      </button>
      {open && (
        <div className="pw-quality-grid">
          <div>
            <b>Excluded stints ({flagged.length})</b>
            {flagged.length ? (
              <ul>{flagged.slice(0, 6).map((row, index) => (
                <li key={`${row.driver}-${row.stint}-${index}`}>{row.driver} #{row.stint} · {row.compound} · slope {num(row.slope_s_per_lap)} · n={row.laps}</li>
              ))}{flagged.length > 6 && <li>+{flagged.length - 6} more</li>}</ul>
            ) : <span className="pw-na">none flagged in this session</span>}
          </div>
          <div>
            <b>Excluded validation races ({excludedRaces.length})</b>
            {excludedRaces.length ? (
              <ul>{excludedRaces.slice(0, 5).map((race, index) => (
                <li key={`${race.race ?? index}`}>{race.race}: {race.reason}</li>
              ))}{excludedRaces.length > 5 && <li>+{excludedRaces.length - 5} more</li>}</ul>
            ) : <span className="pw-na">none recorded</span>}
          </div>
          <div>
            <b>Eligibility counters</b>
            <ul>
              <li>clean laps: {tyres?.excluded?.used ?? 0} used / {tyres?.excluded?.excluded ?? 0} excluded of {tyres?.excluded?.total ?? 0}</li>
              <li>stints too short: {tyres?.excluded?.stints_excluded_too_few_laps ?? 0} · few tyre ages: {tyres?.excluded?.stints_excluded_insufficient_age_range ?? 0}</li>
              <li>minimums: {tyres?.minimum_laps_per_stint ?? 12} laps, 3 tyre ages, 3 stints/group, {strategy?.minimum_conclusive_races ?? 8} races</li>
            </ul>
          </div>
          <div>
            <b>Provenance</b>
            <ul>
              <li>source: {metadata?.source ?? 'n/a'}</li>
              <li>session: {metadata?.event ?? 'n/a'} {metadata?.year ?? ''} · {metadata?.qualifying_session ?? 'n/a'} / {metadata?.race_session ?? 'n/a'}</li>
              <li>payload: {lapsMeta?.demo ? 'demo fallback (OpenF1 unreachable)' : 'OpenF1 historical'}</li>
              <li>cache freshness: <span className="pw-na">n/a — not exposed by the API</span></li>
            </ul>
          </div>
          <div>
            <b>Known limitations</b>
            <ul>{(metadata?.known_limitations ?? ['Findings payload unavailable, so limitations cannot be listed.']).map((line: string) => <li key={line}>{line}</li>)}</ul>
          </div>
          {error && <div><b>Findings error</b><span>{error}</span></div>}
        </div>
      )}
    </div>
  );
}
