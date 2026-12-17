/**
 * Single-source-of-truth adapter for EvidenceKeyDrawer.
 * Generates the drawer's list directly from `frontend/src/data/evidenceKinds.js`
 * so the drawer can never drift from the canonical evidence kind registry.
 */

import { EVIDENCE_KINDS, EVIDENCE_KIND_ORDER } from "../data/evidenceKinds.js";

export function getEvidenceKeyEntries() {
  return EVIDENCE_KIND_ORDER.map((kind) => {
    const entry = EVIDENCE_KINDS[kind];
    return {
      kind,
      label: entry.label,
      meaning: entry.meaning,
      tone: entry.tone,
    };
  });
}
