import React from "react";
import { EVIDENCE_KINDS } from "../data/evidenceKinds";

function resolveBadgeVisual(kind) {
  switch (kind) {
    case "official_lookup":
      return {
        toneClass: "ui-ev-official",
        marker: (
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
            <path d="M5 1L8.5 2.4V5.2C8.5 7.2 7 8.6 5 9.2C3 8.6 1.5 7.2 1.5 5.2V2.4L5 1Z" stroke="currentColor" strokeWidth="1.3" />
            <path d="M3.3 5.1L4.5 6.3L6.8 3.8" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        ),
      };
    case "synthetic":
      return {
        toneClass: "ui-ev-amber",
        marker: (
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
            <path d="M5 1.5L9 8.5H1L5 1.5Z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
          </svg>
        ),
      };
    case "seeded_project":
      return {
        toneClass: "ui-ev-amber",
        marker: (
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
            <path d="M5 1.5L9 8.5H1L5 1.5Z" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
            <circle cx="5" cy="6.2" r="1" fill="currentColor" />
          </svg>
        ),
      };
    case "doc_confirmed":
    case "notice_approved":
      return {
        toneClass: "ui-ev-approved",
        marker: (
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
            <path d="M1.8 5.2L4 7.4L8.2 2.8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        ),
      };
    case "doc_unverified":
    case "notice_pending":
      return {
        toneClass: "ui-ev-amber",
        marker: (
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
            <circle cx="5" cy="5" r="3.6" stroke="currentColor" strokeWidth="1.4" />
            <path d="M5 3.1V5.2L6.4 6.1" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
          </svg>
        ),
      };
    case "ml_estimate":
      return {
        toneClass: "ui-ev-estimate",
        marker: (
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
            <path d="M5 1.3L8.7 5L5 8.7L1.3 5L5 1.3Z" stroke="currentColor" strokeWidth="1.4" />
          </svg>
        ),
      };
    case "rule_based":
      return {
        toneClass: "ui-ev-rule",
        marker: (
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
            <rect x="2" y="2" width="6" height="6" stroke="currentColor" strokeWidth="1.4" />
          </svg>
        ),
      };
    case "news_note":
      return {
        toneClass: "ui-ev-rule",
        marker: (
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
            <rect x="1.5" y="2" width="7" height="6" stroke="currentColor" strokeWidth="1.3" />
            <path d="M3 4.2H7M3 6H5.6" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
          </svg>
        ),
      };
    case "user_entered":
    case "asking_observed":
      return {
        toneClass: "ui-ev-user",
        marker: (
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
            <path d="M2 8H8M3 6.2L6.8 2.4L7.8 3.4L4 7.2H3V6.2Z" stroke="currentColor" strokeWidth="1.2" strokeLinejoin="round" />
          </svg>
        ),
      };
    case "system_log":
      return {
        toneClass: "ui-ev-info",
        marker: (
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
            <path d="M2 3.2L4.2 5L2 6.8M5.2 7H8" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        ),
      };
    case "unverified":
    default:
      return {
        toneClass: "ui-ev-unverified",
        marker: (
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
            <circle cx="5" cy="5" r="3.6" stroke="currentColor" strokeWidth="1.3" strokeDasharray="2 1.5" />
          </svg>
        ),
      };
  }
}

export default function EvidenceBadge({ kind, label = "", sourceNote = "", date = "" }) {
  const resolvedKey = EVIDENCE_KINDS[kind] ? kind : "unverified";
  const def = EVIDENCE_KINDS[resolvedKey];
  const visibleLabel = label || def.label;
  const detailsParts = [sourceNote || def.meaning];
  if (date) {
    detailsParts.push(`Date: ${date}`);
  }
  const fullDetails = detailsParts.join(" — ");
  const ariaLabel = `${visibleLabel}: ${fullDetails}`;
  const { toneClass, marker } = resolveBadgeVisual(resolvedKey);

  return (
    <span
      className={`ui-evidence-badge ${toneClass}`}
      data-evidence-kind={resolvedKey}
      tabIndex={0}
      role="note"
      title={fullDetails}
      aria-label={ariaLabel}
    >
      {marker}
      <span>{visibleLabel}</span>
    </span>
  );
}
