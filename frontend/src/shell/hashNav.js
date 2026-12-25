/**
 * Pure hash navigation helpers for the Madurai Land Intelligence app shell.
 * No router package, no JSX — unit-tested directly with `node --test`.
 */

export const DEFAULT_VIEW = "explore";

export const PRIMARY_VIEWS = Object.freeze([
  Object.freeze({ id: "explore", label: "Explore", title: "Explore Madurai" }),
  Object.freeze({ id: "valuate", label: "Valuate", title: "Valuate a Plot" }),
  Object.freeze({ id: "compare", label: "Compare", title: "Compare Plots" }),
  Object.freeze({ id: "what-if", label: "What-If", title: "What-If Scenarios" }),
  Object.freeze({ id: "plan", label: "Plan", title: "Plan Envelope" }),
  Object.freeze({ id: "verify", label: "Verify", title: "Verify Documents" }),
]);

export const DATA_VIEW = Object.freeze({
  id: "data",
  label: "Data",
  title: "Data & Notices",
});

export const ALL_VIEWS = Object.freeze([...PRIMARY_VIEWS, DATA_VIEW]);

const VALID_VIEW_IDS = new Set(ALL_VIEWS.map((view) => view.id));
const VIEW_BY_ID = new Map(ALL_VIEWS.map((view) => [view.id, view]));

/**
 * Parse a location.hash string into one of the valid view IDs.
 * Empty, missing, or unknown hashes always fall back to `explore`.
 */
export function parseViewHash(hash) {
  if (typeof hash !== "string") {
    return DEFAULT_VIEW;
  }
  const cleaned = hash
    .trim()
    .replace(/^#/, "")
    .replace(/^\/+/, "")
    .split(/[?/]/)[0]
    .trim()
    .toLowerCase();

  if (VALID_VIEW_IDS.has(cleaned)) {
    return cleaned;
  }
  return DEFAULT_VIEW;
}

/**
 * Format a view ID into a canonical hash string (e.g. "what-if" -> "#what-if").
 * Unknown view IDs fall back to `#explore`.
 */
export function formatViewHash(viewId) {
  const safeId =
    typeof viewId === "string" && VALID_VIEW_IDS.has(viewId.trim().toLowerCase())
      ? viewId.trim().toLowerCase()
      : DEFAULT_VIEW;
  return `#${safeId}`;
}

/**
 * Look up view metadata ({ id, label, title }) with safe fallback to `explore`.
 */
export function getViewMeta(viewId) {
  return VIEW_BY_ID.get(parseViewHash(String(viewId || ""))) || VIEW_BY_ID.get(DEFAULT_VIEW);
}
