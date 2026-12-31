/**
 * Pure hash navigation helpers for the Madurai Land Intelligence app shell.
 * No router package, no JSX — unit-tested directly with `node --test`.
 */

export const DEFAULT_VIEW = "home";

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

export const BUY_VIEW = Object.freeze({ id: "buy", label: "Buy Check", title: "Buy Check" });
export const ALL_VIEWS = Object.freeze([Object.freeze({ id: "home", label: "Home", title: "Welcome" }), ...PRIMARY_VIEWS, BUY_VIEW, DATA_VIEW]);

export const VIEW_PURPOSES = Object.freeze({
  home: "Explore localities, estimate prices and plan a home on your plot.",
  explore: "Find a locality on the map and see the evidence available for it.",
  valuate: "Estimate a plot's price and see how uncertain that estimate is.",
  compare: "Compare two plots using the same price model.",
  "what-if": "Try a possible change and see how it might affect an estimate.",
  plan: "Trace or enter a plot, then arrange rooms and see a visual house model.",
  verify: "Check document details before using them in a plot estimate.",
  buy: "Check one plot against your budget, building needs and document details.",
  data: "Review where the app's data comes from and which notices are verified.",
});

const VALID_VIEW_IDS = new Set(ALL_VIEWS.map((view) => view.id));
const VIEW_BY_ID = new Map(ALL_VIEWS.map((view) => [view.id, view]));

/**
 * Parse a location.hash string into one of the valid view IDs.
 * Empty, missing, or unknown hashes always fall back to `home`.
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
 * Unknown view IDs fall back to `#home`.
 */
export function formatViewHash(viewId) {
  const safeId =
    typeof viewId === "string" && VALID_VIEW_IDS.has(viewId.trim().toLowerCase())
      ? viewId.trim().toLowerCase()
      : DEFAULT_VIEW;
  return `#${safeId}`;
}

/**
 * Look up view metadata ({ id, label, title }) with safe fallback to `home`.
 */
export function getViewMeta(viewId) {
  return VIEW_BY_ID.get(parseViewHash(String(viewId || ""))) || VIEW_BY_ID.get(DEFAULT_VIEW);
}
