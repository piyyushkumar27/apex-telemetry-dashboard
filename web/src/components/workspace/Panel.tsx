'use client';
import type { ReactNode } from 'react';
import EvidenceBadge, { type EvidenceKind } from '../EvidenceBadge';

/** Shared panel chrome: 30px header, 10px uppercase label, right meta + evidence badge. */
export default function Panel({label,meta,evidence,children,area,hideOn,bodyClass}:{
  label:string;
  meta?:ReactNode;
  evidence?:EvidenceKind;
  children:ReactNode;
  area?:string;
  hideOn?:('timing'|'track'|'analysis')[];
  bodyClass?:string;
}) {
  return (
    <section className={`pw-panel ${area?`pw-area-${area}`:''} ${(hideOn??[]).map((view)=>`pw-hide-${view}`).join(' ')}`} data-area={area}>
      <header className="pw-panel-head">
        <h2 className="pw-panel-label">{label}</h2>
        <div className="pw-panel-meta">{meta}{evidence&&<EvidenceBadge kind={evidence}/>}</div>
      </header>
      <div className={bodyClass?`pw-panel-body ${bodyClass}`:'pw-panel-body'}>{children}</div>
    </section>
  );
}
