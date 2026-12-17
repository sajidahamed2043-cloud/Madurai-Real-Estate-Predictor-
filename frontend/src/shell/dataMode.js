/**
 * Pure data-mode resolution for the global DataModePill and Evidence Key Drawer.
 * Driven by `training_data_origin` from `GET /api/health` (`statusData.trainingDataOrigin`).
 *
 * Safety rule: NEVER defaults to "real". Missing, unrecognized, or unreachable
 * states always resolve to "Data source unknown".
 */

export const DATA_MODE_UNKNOWN = Object.freeze({
  mode: "unknown",
  label: "Data source unknown",
  shortLabel: "Unknown",
  tone: "neutral",
  explanation:
    "The server's training data source could not be confirmed. Synthetic data is illustrative and is not real market data; treat unverified figures with caution.",
});

const DATA_MODE_TABLE = Object.freeze({
  synthetic: Object.freeze({
    mode: "synthetic",
    label: "Synthetic data",
    shortLabel: "Synthetic",
    tone: "amber",
    explanation:
      "Current valuation estimates and benchmark parcels come from synthetic training data. Synthetic data is illustrative and is not real market data.",
  }),
  mixed: Object.freeze({
    mode: "mixed",
    label: "Mixed data",
    shortLabel: "Mixed",
    tone: "accent",
    explanation:
      "This workspace combines synthetic benchmark rows with collected real records. Check each row's evidence badge; synthetic data is illustrative and is not real market data.",
  }),
  real: Object.freeze({
    mode: "real",
    label: "Real data",
    shortLabel: "Real",
    tone: "primary",
    explanation:
      "The active model was trained on collected real records. Individual rows still display evidence badges marking whether each figure is official, observed, or user-entered.",
  }),
});

/**
 * Resolve the display metadata for the global DataModePill.
 * @param {object} params
 * @param {string} [params.phase] - Connection phase: "loading" | "ok" | "degraded" | "offline"
 * @param {string|null|undefined} [params.trainingDataOrigin] - Backend training_data_origin value
 */
export function resolveDataMode({ phase = "loading", trainingDataOrigin = null } = {}) {
  if (phase === "offline") {
    return DATA_MODE_UNKNOWN;
  }
  if (typeof trainingDataOrigin !== "string") {
    return DATA_MODE_UNKNOWN;
  }
  const normalized = trainingDataOrigin.trim().toLowerCase();
  if (!normalized || !Object.prototype.hasOwnProperty.call(DATA_MODE_TABLE, normalized)) {
    return DATA_MODE_UNKNOWN;
  }
  return DATA_MODE_TABLE[normalized];
}
