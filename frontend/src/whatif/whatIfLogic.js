/**
 * Pure payload, validation, adaptation, explanation, and wording-guard helpers
 * for the Phase 6 What-If screen. No React/JSX — unit-tested directly with `node --test`.
 */

import { formatInr, roundHalfUpRupee } from "../valuate/formatters.js";
import { resolveSafeOrigin } from "../explore/exploreLogic.js";

export const WHATIF_PROJECT_TYPES = Object.freeze([
  "metro_or_rail",
  "ring_road",
  "road",
  "it_park",
  "bus_terminal",
  "hospital",
  "school",
  "master_plan_change",
  "airport",
  "industrial_corridor",
  "civic",
  "water_supply",
  "drainage",
  "other",
]);

export const WHATIF_STATUSES = Object.freeze([
  "announced",
  "tendered",
  "under_construction",
  "completed",
]);

export const WHATIF_CAPTION =
  "Scenario assumptions, not a prediction. The percentages come from configured rules (project type, stage and distance), not from the trained model or from market data.";

export const WHATIF_RULES_UNVERIFIED_NOTE =
  "These rules are not calibrated or verified.";

export const WHATIF_SEPARATE_FROM_MODEL_NOTE =
  "These scenario percentages are separate from the trained model's own response to infrastructure inputs.";

export const INITIAL_WHATIF_FORM = Object.freeze({
  localityId: "",
  areaSqft: "",
  excludeSnapshotProjects: false,
  includeHypothetical: false,
  hypoName: "",
  projectType: "metro_or_rail",
  status: "tendered",
  distanceKm: "",
});

export const SAMPLE_WHATIF = Object.freeze({
  localityId: "1",
  areaSqft: "1500",
  excludeSnapshotProjects: false,
  includeHypothetical: false,
  hypoName: "",
  projectType: "metro_or_rail",
  status: "tendered",
  distanceKm: "",
});

export function validateWhatIfForm(form) {
  const errors = {};
  if (!form?.localityId) {
    errors.localityId = "Choose a locality.";
  }
  if (String(form?.areaSqft ?? "").trim() !== "") {
    const area = Number(form.areaSqft);
    if (!Number.isFinite(area) || area <= 0) {
      errors.areaSqft = "Enter a positive area in sq ft.";
    }
  }
  if (form?.includeHypothetical) {
    const dist = Number(form?.distanceKm);
    if (String(form?.distanceKm ?? "").trim() === "" || !Number.isFinite(dist) || dist < 0) {
      errors.distanceKm = "Enter a non-negative distance in km.";
    }
  }
  return errors;
}

export function buildWhatIfPayload(form) {
  const payload = {
    locality_id: parseInt(form.localityId, 10),
    exclude_snapshot_projects: Boolean(form.excludeSnapshotProjects),
  };
  if (String(form?.areaSqft ?? "").trim() !== "") {
    payload.area_sqft = Number(form.areaSqft);
  }
  if (form?.includeHypothetical) {
    payload.hypothetical_project = {
      name: String(form.hypoName || "").trim() || "Hypothetical project",
      project_type: form.projectType,
      status: form.status,
      distance_km: Number(form.distanceKm),
    };
  }
  return payload;
}

export function formatStageLabel(stage) {
  return String(stage || "unknown")
    .trim()
    .replace(/_/g, " ")
    .replace(/^./, (c) => c.toUpperCase());
}

export function formatProjectTypeLabel(typeKey) {
  return String(typeKey || "other")
    .trim()
    .replace(/_/g, " ")
    .replace(/^./, (c) => c.toUpperCase());
}

/**
 * Generate a plain-language explanation of Low / Base / High strictly from returned fields
 * (no hardcoded percentages or multipliers).
 */
export function buildScenarioExplanation(raw) {
  const assumptions = Array.isArray(raw?.assumptions_used) ? raw.assumptions_used : [];
  const capPct = raw?.scenarios?.base?.cap_pct;
  const zeroCount = raw?.scenarios?.base?.zero_effect_count;
  const totalTypes = assumptions.length;

  const parts = [];
  if (totalTypes > 0) {
    parts.push(
      `Low, Base, and High vary only the assumed change percentage range configured across ${totalTypes} project type${
        totalTypes === 1 ? "" : "s"
      } included here, then apply distance decay and stage confidence (announced projects carry lower weight than completed ones; on-hold or cancelled projects carry zero).`
    );
  } else {
    parts.push(
      "Low, Base, and High vary only the assumed change percentage range configured per project type, then apply distance decay and stage confidence."
    );
  }

  if (capPct != null && Number.isFinite(Number(capPct))) {
    parts.push(`Combined assumed changes are capped at ${Number(capPct).toFixed(0)}%.`);
  }
  if (zeroCount != null && Number(zeroCount) > 0) {
    parts.push(
      `${Number(zeroCount)} project${
        Number(zeroCount) === 1 ? "" : "s"
      } contribute 0% assumed change (outside the decay radius or inactive stage).`
    );
  }
  return parts.join(" ");
}

export function adaptWhatIfResponse(raw) {
  if (!raw || typeof raw !== "object") return null;
  const origin = resolveSafeOrigin(raw);
  const localityName = raw.locality_name || "Selected locality";
  const baselineRaw = Number(raw.baseline_price_per_sqft);
  const baselineRounded = Number.isFinite(baselineRaw) ? roundHalfUpRupee(baselineRaw) : null;
  const areaSqft =
    raw.area_sqft != null && Number.isFinite(Number(raw.area_sqft))
      ? Number(raw.area_sqft)
      : null;

  const scenarios = ["low", "base", "high"]
    .map((key) => {
      const s = raw.scenarios?.[key] || null;
      if (!s) return null;
      const adjRaw = Number(s.projected_price_per_sqft ?? s.adjusted_price_per_sqft);
      const adjRounded = Number.isFinite(adjRaw) ? roundHalfUpRupee(adjRaw) : null;
      const totalReconciled =
        adjRounded !== null && areaSqft !== null && areaSqft > 0
          ? roundHalfUpRupee(adjRounded * areaSqft)
          : null;
      const pct = Number(s.combined_uplift_pct ?? s.total_uplift_pct ?? s.uplift_pct ?? 0);
      return {
        key,
        label:
          key === "low"
            ? "Low assumed change"
            : key === "base"
            ? "Base assumed change"
            : "High assumed change",
        pctText: `${pct.toFixed(2)}%`,
        adjustedRate: adjRounded,
        adjustedRateText: adjRounded !== null ? `${formatInr(adjRounded)} / sq ft` : "Unavailable",
        adjustedTotalText: totalReconciled !== null ? formatInr(totalReconciled) : null,
        capped: Boolean(s.cap_applied),
        capPct: s.cap_pct != null ? Number(s.cap_pct) : null,
      };
    })
    .filter(Boolean);

  const rawProjects = Array.isArray(raw.scenarios?.base?.contributions)
    ? raw.scenarios.base.contributions
    : Array.isArray(raw.projects)
    ? raw.projects
    : [];
  const projects = rawProjects.map((p, idx) => ({
    key: `${p.name || "proj"}-${idx}`,
    name: p.name || "Project",
    typeLabel: formatProjectTypeLabel(p.project_type),
    stageLabel: formatStageLabel(p.status),
    distanceText: p.distance_km != null ? `${Number(p.distance_km).toFixed(2)} km` : "—",
    inSnapshot: Boolean(p.in_model_snapshot),
    provenanceKind: p.provenance_kind || "seeded_project",
  }));

  return {
    available: Boolean(raw.available),
    localityName,
    origin,
    caption: WHATIF_CAPTION,
    rulesUnverifiedNote: WHATIF_RULES_UNVERIFIED_NOTE,
    separateFromModelNote: WHATIF_SEPARATE_FROM_MODEL_NOTE,
    explanation: buildScenarioExplanation(raw),
    baselineLabel: `Baseline: mean model estimate for ${localityName} training parcels`,
    baselineRateText:
      baselineRounded !== null ? `${formatInr(baselineRounded)} / sq ft` : "Unavailable",
    baselineTotalText:
      baselineRounded !== null && areaSqft !== null && areaSqft > 0
        ? formatInr(roundHalfUpRupee(baselineRounded * areaSqft))
        : null,
    scenarios,
    projects,
    emptyProjectsText: "No active projects within the link radius for this locality.",
  };
}
