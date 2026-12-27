/* Single source of truth for panel evidence classes.
 * Every result panel gets its label, sentence and colour from this map so the
 * wording cannot drift between panels. Keep the three classes as-is: Measured,
 * Statistical test, Modeled. */
export type EvidenceKind = 'measured' | 'statistical' | 'modeled';

export const EVIDENCE_CLASSES: Record<EvidenceKind, {label: string; description: string}> = {
  measured: {
    label: 'Measured',
    description: 'Computed directly from aligned telemetry.',
  },
  statistical: {
    label: 'Statistical test',
    description: 'Estimate with sampling uncertainty; see CI.',
  },
  modeled: {
    label: 'Modeled',
    description: 'Depends on stated assumptions; see Design notes.',
  },
};

export default function EvidenceBadge({kind}:{kind:EvidenceKind}) {
  const entry=EVIDENCE_CLASSES[kind];
  return (
    <span
      className="evidence-badge"
      data-evidence={kind}
      role="note"
      aria-label={`Evidence class: ${entry.label}. ${entry.description}`}
      title={`${entry.label}: ${entry.description}`}
    >
      <i aria-hidden="true"/>{entry.label}
    </span>
  );
}
