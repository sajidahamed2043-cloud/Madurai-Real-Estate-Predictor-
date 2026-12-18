import React, { useEffect, useRef } from "react";
import EvidenceBadge from "../components/EvidenceBadge";
import { Divider, Drawer } from "../ui";
import { resolveDataMode } from "./dataMode";
import { getEvidenceKeyEntries } from "./evidenceKeyData";

const EVIDENCE_ENTRIES = getEvidenceKeyEntries();

/**
 * Right-hand Evidence Key slide-over drawer.
 * Top section explains the active data mode; lower section lists every
 * evidence kind directly from `evidenceKinds.js` so it can never drift.
 */
export default function EvidenceKeyDrawer({
  open = false,
  onClose,
  focusSection = "top",
  phase = "loading",
  trainingDataOrigin = null,
}) {
  const dataModeRef = useRef(null);
  const dataMode = resolveDataMode({ phase, trainingDataOrigin });

  useEffect(() => {
    if (open && focusSection === "data-mode" && dataModeRef.current) {
      dataModeRef.current.scrollIntoView({ block: "start", behavior: "auto" });
    }
  }, [open, focusSection]);

  return (
    <Drawer open={open} title="Evidence Key" onClose={onClose}>
      <section
        ref={dataModeRef}
        id="evidence-key-data-mode"
        className={`app-shell-key-mode app-shell-key-mode-${dataMode.tone}`}
        aria-label="Current data mode"
      >
        <div className="app-shell-key-mode-head">
          <span className="app-shell-key-mode-eyebrow">Current data mode</span>
          <span className={`app-shell-mode-chip app-shell-mode-chip-${dataMode.tone}`}>
            <span className={`app-shell-dot app-shell-dot-${dataMode.tone}`} aria-hidden="true" />
            <span>{dataMode.label}</span>
          </span>
        </div>
        <p className="app-shell-key-mode-copy">{dataMode.explanation}</p>
      </section>

      <Divider />

      <section aria-label="Evidence badge definitions" className="app-shell-key-list-wrap">
        <h3 className="app-shell-key-subheading">
          Evidence labels ({EVIDENCE_ENTRIES.length})
        </h3>
        <ul className="app-shell-key-list">
          {EVIDENCE_ENTRIES.map((item) => (
            <li key={item.kind} className="app-shell-key-item">
              <div className="app-shell-key-badge-row">
                <EvidenceBadge kind={item.kind} />
              </div>
              <p className="app-shell-key-meaning">{item.meaning}</p>
            </li>
          ))}
        </ul>
      </section>
    </Drawer>
  );
}
