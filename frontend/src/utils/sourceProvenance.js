/**
 * Shared provenance helpers for infrastructure notices and projects.
 * Relies on the backend-computed `source_is_official` boolean (derived from
 * `config.yaml` -> `paste_ingest.notices.official_host_suffixes`).
 */

export const NEWS_REPORT_BADGE_LABEL = "News report (not official)";

export function hasNewsNote(note) {
  return Boolean(note && /news report|deccan chronicle/i.test(String(note)));
}

export function getSourceLinkLabel(item) {
  const isOfficial =
    item?.provenance?.source_is_official !== undefined
      ? item.provenance.source_is_official === true
      : item?.source_is_official === true;
  return isOfficial ? "Official source" : "Source link";
}

// A manually staged notice has only a submitted URL. Its hostname alone does
// not establish that the linked page exists or supports the claimed project.
export function getSubmittedNoticeLinkLabel() {
  return "Submitted source link (not independently verified)";
}

export function getProjectEvidenceKind(project) {
  if (project?.source_kind === "approved_notice") {
    return "notice_approved";
  }
  return resolveEvidenceKindFromProvenance(project?.provenance, { context: "project" });
}

export function shouldShowNewsNoteBadge(item) {
  if (!item) {
    return false;
  }
  const prov = item.provenance;
  if (prov && typeof prov === "object") {
    const hasNonOfficialUrl = Boolean(prov.source_url) && prov.source_is_official === false;
    return prov.source_kind === "news" || hasNonOfficialUrl || hasNewsNote(item.note);
  }
  const hasNonOfficialUrl = Boolean(item.source_url) && item.source_is_official === false;
  return hasNonOfficialUrl || hasNewsNote(item.note);
}

/**
 * Map a backend API `provenance` block to an `EVIDENCE_KINDS` key.
 * Missing or unknown provenance ALWAYS resolves to `"unverified"` (never `"real"` or `"official_lookup"`).
 */
export function resolveEvidenceKindFromProvenance(provenance, { context = "row" } = {}) {
  if (!provenance || typeof provenance !== "object") {
    return "unverified";
  }
  if (context === "project" && provenance.origin === "unverified" && provenance.verified === true) {
    return "notice_approved";
  }
  if (provenance.is_sample === true) {
    return "seeded_project";
  }
  if (provenance.origin === "synthetic") {
    if (context === "project" || provenance.source_kind === "seed") {
      return context === "project" ? "seeded_project" : "synthetic";
    }
    if (provenance.source_kind === "model_output") {
      return provenance.model_variant === "rule_based" ? "rule_based" : "ml_estimate";
    }
    return "synthetic";
  }
  if (provenance.source_kind === "official" && provenance.source_is_official === true) {
    return "official_lookup";
  }
  if (provenance.source_kind === "news") {
    return provenance.verified ? "notice_approved" : "news_note";
  }
  if (provenance.source_kind === "user_entered") {
    return "user_entered";
  }
  if (provenance.source_kind === "model_output") {
    return provenance.model_variant === "rule_based" ? "rule_based" : "ml_estimate";
  }
  return "unverified";
}

/**
 * Resolve the guideline median badge strictly from `guideline.provenance`.
 * Never infers `"official_lookup"` from `has_source_url` alone.
 */
export function resolveGuidelineEvidenceKind(guideline) {
  const prov = guideline?.provenance;
  if (!prov || typeof prov !== "object") {
    return "unverified";
  }
  if (prov.is_sample === true || prov.origin === "synthetic") {
    return "synthetic";
  }
  if (prov.source_is_official === true && prov.source_kind === "official") {
    return "official_lookup";
  }
  if (prov.source_kind === "user_entered") {
    return "user_entered";
  }
  return "unverified";
}

export function getNewsNoteSourceDescription(item) {
  if (item?.note) {
    return String(item.note);
  }
  if (item?.source_name) {
    return `Non-government source (${item.source_name}); not an official government portal.`;
  }
  return "Non-government news or third-party source; verify against official notifications.";
}
