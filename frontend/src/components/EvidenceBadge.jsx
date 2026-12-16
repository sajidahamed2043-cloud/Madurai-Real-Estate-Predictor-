import React from "react";
import { EVIDENCE_KINDS } from "../data/evidenceKinds";

export default function EvidenceBadge({ kind, label = "", sourceNote = "", date = "" }) {
  const def = EVIDENCE_KINDS[kind] || EVIDENCE_KINDS.unverified;
  const visibleLabel = label || def.label;
  const detailsParts = [sourceNote || def.meaning];
  if (date) {
    detailsParts.push(`Date: ${date}`);
  }
  const fullDetails = detailsParts.join(" — ");
  const ariaLabel = `${visibleLabel}: ${fullDetails}`;

  return (
    <span
      className={`evidence-badge evidence-tone-${def.tone}`}
      tabIndex={0}
      role="note"
      title={fullDetails}
      aria-label={ariaLabel}
    >
      {visibleLabel}
    </span>
  );
}
