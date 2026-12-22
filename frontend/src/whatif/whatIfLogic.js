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

export const WHATIF_CAPTION = "A what-if describes the model, not the market.";

export const WHATIF_SCENARIO_EXPLANATION =
  "Low, Base, and High vary only the assumed per-project percentage range from config.yaml, then apply distance decay (exponential or linear), the stage confidence multiplier (announced 0.35, tendered 0.60, under construction 0.85, completed 1.00; on hold/cancelled 0.00), and a 25% total cap. Nothing here is empirically calibrated.";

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

export function adaptWhatIfResponse(raw) {
  if (!raw || typeof raw !== "object") return null;
  const origin = resolveSafeOrigin(raw);
  const baselineRaw = Number(raw.baseline_price_per_sqft);
  const baselineRounded = Number.isFinite(baselineRaw) ? roundHalfUpRupee(baselineRaw) : null;
  const areaSqft = raw.area_sqft != null && Number.isFinite(Number(raw.area_sqft)) ? Number(raw.area_sqft) : null;

  const scenarios = ["low", "base", "high"].map((key) => {
    const s = raw.scenarios?.[key] || null;
    if (!s) return null;
    const adjRaw = Number(s.projected_price_per_sqft ?? s.adjusted_price_per_sqft);
    const adjRounded = Number.isFinite(adjRaw) ? roundHalfUpRupee(adjRaw) : null;
    const totalReconciled =
      adjRounded !== null && areaSqft !== null && areaSqft > 0
        ? roundHalfUpRupee(adjRounded * areaSqft)
        : null;
    const upliftPct = Number(s.combined_uplift_pct ?? s.total_uplift_pct ?? s.uplift_pct ?? 0);
    return {
      key,
      label: key === "low" ? "Low assumption" : key === "base" ? "Base assumption" : "High assumption",
      upliftPctText: `${upliftPct.toFixed(2)}%`,
      adjustedRateText: adjRounded !== null ? `${formatInr(adjRounded)} / sq ft` : "Unavailable",
      adjustedTotalText: totalReconciled !== null ? formatInr(totalReconciled) : null,
      capped: Boolean(s.cap_applied),
    };
  }).filter(Boolean);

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
    localityName: raw.locality_name || "Selected locality",
    origin,
    caption: WHATIF_CAPTION,
    explanation: WHATIF_SCENARIO_EXPLANATION,
    baselineRateText: baselineRounded !== null ? `${formatInr(baselineRounded)} / sq ft` : "Unavailable",
    baselineTotalText:
      baselineRounded !== null && areaSqft !== null && areaSqft > 0
        ? formatInr(roundHalfUpRupee(baselineRounded * areaSqft))
        : null,
    scenarios,
    projects,
    emptyProjectsText: "No active projects within the link radius for this locality.",
  };
}
