/**
 * Pure matching helpers deciding whether lifted Scenario Overlay and
 * Document Consistency Checklist snapshots belong to the current valuation inputs.
 */

function normStr(val) {
  return String(val ?? "").trim().toLowerCase();
}

export function scenarioMatchesValuation(scenario, valuationInputs) {
  if (!scenario || !scenario.available || !scenario.scenarios || !valuationInputs) {
    return false;
  }
  if (
    scenario.locality_id != null &&
    valuationInputs.localityId != null &&
    String(scenario.locality_id) === String(valuationInputs.localityId)
  ) {
    return true;
  }
  return (
    normStr(scenario.locality_name) !== "" &&
    normStr(scenario.locality_name) === normStr(valuationInputs.localityName)
  );
}

export function screeningMatchesValuation(screening, valuationInputs) {
  if (
    !screening ||
    screening.review_status !== "confirmed" ||
    !Array.isArray(screening.checks) ||
    !screening.comparedInputs ||
    !valuationInputs
  ) {
    return false;
  }

  const cmp = screening.comparedInputs;
  const locMatch =
    cmp.localityId != null && valuationInputs.localityId != null
      ? String(cmp.localityId) === String(valuationInputs.localityId)
      : normStr(cmp.localityName) !== "" &&
        normStr(cmp.localityName) === normStr(valuationInputs.localityName);

  const ltMatch =
    normStr(cmp.landType) !== "" &&
    normStr(cmp.landType) === normStr(valuationInputs.landType);

  const areaA = Number(cmp.areaSqft);
  const areaB = Number(valuationInputs.areaSqft);
  const areaMatch =
    Number.isFinite(areaA) &&
    Number.isFinite(areaB) &&
    areaA > 0 &&
    Math.abs(areaA - areaB) <= 1e-6;

  return Boolean(locMatch && ltMatch && areaMatch);
}
