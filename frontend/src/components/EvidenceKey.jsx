import React, { useState } from "react";
import { EVIDENCE_KINDS, EVIDENCE_KIND_ORDER } from "../data/evidenceKinds";
import EvidenceBadge from "./EvidenceBadge";

export default function EvidenceKey() {
  const [open, setOpen] = useState(false);

  return (
    <div className="evidence-key-bar" role="region" aria-label="Evidence label key">
      <div className="evidence-key-header">
        <span className="evidence-key-prompt">
          Badges mark where each number or fact comes from.
        </span>
        <button
          type="button"
          className="evidence-key-toggle"
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
        >
          {open ? "Hide evidence key ▲" : "Evidence key ▼"}
        </button>
      </div>

      {open && (
        <ul className="evidence-key-list">
          {EVIDENCE_KIND_ORDER.map((key) => {
            const item = EVIDENCE_KINDS[key];
            return (
              <li key={key} className="evidence-key-item">
                <EvidenceBadge kind={key} />
                <span className="evidence-key-meaning">{item.meaning}</span>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
