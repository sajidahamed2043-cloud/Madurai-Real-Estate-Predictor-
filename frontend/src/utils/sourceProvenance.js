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
  return item?.source_is_official === true ? "Official source" : "Source link";
}

export function shouldShowNewsNoteBadge(item) {
  if (!item) {
    return false;
  }
  const hasNonOfficialUrl = Boolean(item.source_url) && item.source_is_official === false;
  return hasNonOfficialUrl || hasNewsNote(item.note);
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
