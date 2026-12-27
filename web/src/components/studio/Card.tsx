'use client';
/* Shared card chrome: 42px header on the elevated surface, ellipsised title with
 * a tooltip, mono meta, evidence badge, optional collapse, sized skeletons. */
import { useId, useState, type ReactNode } from 'react';
import EvidenceBadge, { type EvidenceKind } from '../EvidenceBadge';

export type SkeletonKind = 'rows' | 'chart' | 'map' | 'table' | 'block';

function Skeleton({kind}:{kind:SkeletonKind}) {
  if (kind === 'chart') {
    return (
      <div style={{ display: 'grid', gap: 10 }}>
        <div className="st-skel" style={{ height: 12, width: '38%' }}/>
        <div className="st-skel st-skel-chart"/>
        <div className="st-skel" style={{ height: 34 }}/>
      </div>
    );
  }
  if (kind === 'map') return <div className="st-skel st-skel-block" style={{ aspectRatio: '16 / 9', height: 'auto' }}/>;
  if (kind === 'table') {
    return (
      <div className="st-skel-rows">
        {Array.from({ length: 8 }, (_, index) => (
          <div key={index} className="st-skel st-skel-row" style={{ width: `${92 - index * 4}%` }}/>
        ))}
      </div>
    );
  }
  if (kind === 'block') return <div className="st-skel st-skel-block"/>;
  return (
    <div className="st-skel-rows">
      {Array.from({ length: 4 }, (_, index) => (
        <div key={index} className="st-skel st-skel-row" style={{ width: `${86 - index * 9}%` }}/>
      ))}
    </div>
  );
}

export default function Card({id,title,subtitle,meta,evidence,actions,children,loading,skeleton='rows',collapsible=false,defaultOpen=true,bodyClass}:{
  id?: string;
  title: string;
  subtitle?: string;
  meta?: string;
  evidence?: EvidenceKind;
  actions?: ReactNode;
  children?: ReactNode;
  loading?: boolean;
  skeleton?: SkeletonKind;
  collapsible?: boolean;
  defaultOpen?: boolean;
  bodyClass?: string;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const bodyId = useId();
  return (
    <section className="st-card" id={id}>
      <header className="st-card-head">
        <div className="st-card-titles">
          <h2 className="st-card-title" title={title}>{title}</h2>
          {subtitle && <span className="st-card-sub" title={subtitle}>{subtitle}</span>}
        </div>
        <div className="st-card-tools">
          {meta && <span className="st-card-sub" title={meta}>{meta}</span>}
          {evidence && <EvidenceBadge kind={evidence}/>}
          {actions}
          {collapsible && (
            <button type="button" className="st-card-toggle" aria-expanded={open} aria-controls={bodyId}
              title={open ? `Collapse ${title}` : `Expand ${title}`}
              onClick={() => setOpen((value) => !value)}>
              <span aria-hidden="true">{open ? '−' : '+'}</span>
              <span className="st-a11y">{open ? 'Collapse' : 'Expand'} {title}</span>
            </button>
          )}
        </div>
      </header>
      {open && (
        <div id={bodyId} className={bodyClass ? `st-card-body ${bodyClass}` : 'st-card-body'}>
          {loading ? <div style={bodyClass === 'flush' ? { padding: 14 } : undefined}><Skeleton kind={skeleton}/></div> : children}
        </div>
      )}
    </section>
  );
}
