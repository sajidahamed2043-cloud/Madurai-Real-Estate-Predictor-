/**
 * Single source of truth for EvidenceBadge provenance kinds across the UI.
 * Uses ONLY existing :root theme tokens from styles.css (no new colors).
 * Never uses the word "verified" without "not".
 */

export const EVIDENCE_KINDS = {
  synthetic: {
    kind: "synthetic",
    label: "Synthetic data",
    meaning:
      "Generated benchmark parcel or reference values used for demo modeling, not real transactions.",
    tone: "synthetic",
    tokens: { bg: "--synthetic", text: "--synthetic-text", border: "--synthetic-border" },
  },
  ml_estimate: {
    kind: "ml_estimate",
    label: "ML estimate",
    meaning:
      "Output from the LightGBM model trained on synthetic parcels (with split conformal ranges).",
    tone: "estimate",
    tokens: { bg: "--bg-sunken", text: "--text", border: "--border" },
  },
  rule_based: {
    kind: "rule_based",
    label: "Rule-based assumption",
    meaning:
      "Deterministic formula or threshold rule rather than an empirically fitted market measurement.",
    tone: "rule",
    tokens: { bg: "--rural", text: "--rural-text", border: "--rural-border" },
  },
  seeded_project: {
    kind: "seeded_project",
    label: "Seeded / assumed",
    meaning:
      "Illustrative infrastructure project entry seeded for demo coverage and not officially confirmed.",
    tone: "synthetic",
    tokens: { bg: "--synthetic", text: "--synthetic-text", border: "--synthetic-border" },
  },
  user_entered: {
    kind: "user_entered",
    label: "User input",
    meaning: "Value typed or selected directly by the user in the current session.",
    tone: "user",
    tokens: { bg: "--bg-card", text: "--text-muted", border: "--border" },
  },
  doc_unverified: {
    kind: "doc_unverified",
    label: "From document (unverified)",
    meaning:
      "Extracted via English-only OCR from an uploaded scan; not yet confirmed by the user and not checked against official registries.",
    tone: "synthetic",
    tokens: { bg: "--synthetic", text: "--synthetic-text", border: "--synthetic-border" },
  },
  doc_confirmed: {
    kind: "doc_confirmed",
    label: "From document (user-confirmed, not verified)",
    meaning:
      "OCR fields reviewed and confirmed by the user for input consistency only; not checked against official government registries.",
    tone: "approved",
    tokens: { bg: "--urban", text: "--urban-text", border: "--urban-border" },
  },
  notice_pending: {
    kind: "notice_pending",
    label: "Unreviewed notice",
    meaning:
      "Staged notice awaiting human review in the queue before it can appear as an approved project.",
    tone: "synthetic",
    tokens: { bg: "--synthetic", text: "--synthetic-text", border: "--synthetic-border" },
  },
  notice_approved: {
    kind: "notice_approved",
    label: "Approved by reviewer (not independently verified)",
    meaning:
      "Notice promoted by a human reviewer from the queue; not independently audited by an external authority.",
    tone: "approved",
    tokens: { bg: "--urban", text: "--urban-text", border: "--urban-border" },
  },
  news_note: {
    kind: "news_note",
    label: "News report (not official)",
    meaning:
      "Context noted from press reporting rather than an official government gazette or tender notice.",
    tone: "rule",
    tokens: { bg: "--rural", text: "--rural-text", border: "--rural-border" },
  },
  system_log: {
    kind: "system_log",
    label: "Portal check log",
    meaning:
      "Audit counts recorded automatically by the backend during a live portal check run.",
    tone: "log",
    tokens: { bg: "--bg-sunken", text: "--text-muted", border: "--border" },
  },
  official_lookup: {
    kind: "official_lookup",
    label: "Official source, manually collected",
    meaning:
      "Reserved for official government reference figures (such as TNREGINET guideline values) collected manually with source notes.",
    tone: "approved",
    tokens: { bg: "--urban", text: "--urban-text", border: "--urban-border" },
  },
  asking_observed: {
    kind: "asking_observed",
    label: "Observed asking price",
    meaning:
      "Reserved for market asking prices recorded from public listings rather than closed sale deeds.",
    tone: "observed",
    tokens: { bg: "--bg-card", text: "--text", border: "--border" },
  },
  unverified: {
    kind: "unverified",
    label: "Unverified source",
    meaning:
      "Source provenance is missing or not yet independently verified; never treated as verified official or real transaction data.",
    tone: "synthetic",
    tokens: { bg: "--synthetic", text: "--synthetic-text", border: "--synthetic-border" },
  },
};

export const EVIDENCE_KIND_ORDER = Object.keys(EVIDENCE_KINDS);
