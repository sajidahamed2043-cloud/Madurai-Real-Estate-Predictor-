import assert from "node:assert/strict";
import test from "node:test";
import {
  FORBIDDEN_PREDICTIVE_WORDS,
  SAMPLE_PLOT_A,
  SAMPLE_PLOT_B,
  adaptCompareResponse,
  buildComparePayload,
  reconcilePlotTotals,
  validateCompareForm,
} from "../compareLogic.js";

function collectStrings(obj, out = []) {
  if (typeof obj === "string") out.push(obj);
  else if (Array.isArray(obj)) obj.forEach((v) => collectStrings(v, out));
  else if (obj && typeof obj === "object") Object.values(obj).forEach((v) => collectStrings(v, out));
  return out;
}

test("validateCompareForm rejects missing required fields and non-positive values", () => {
  const errs = validateCompareForm({}, { localityId: "1", landType: "residential", areaSqft: "-5" });
  assert.ok(errs["a.localityId"]);
  assert.ok(errs["a.landType"]);
  assert.ok(errs["a.areaSqft"]);
  assert.ok(errs["b.areaSqft"]);
  assert.deepEqual(validateCompareForm(SAMPLE_PLOT_A, SAMPLE_PLOT_B), {});
});

test("buildComparePayload omits blank optional fields", () => {
  const payload = buildComparePayload(SAMPLE_PLOT_A, {
    ...SAMPLE_PLOT_B,
    roadWidthFt: "",
    askingPrice: "",
  });
  assert.equal(payload.plot_a.locality_id, 1);
  assert.equal(payload.plot_a.road_width_ft, 30);
  assert.equal("asking_price_per_sqft" in payload.plot_a, false);
  assert.equal("road_width_ft" in payload.plot_b, false);
});

test("reconcilePlotTotals reconciles non-integer per-sqft estimate via half-up rounding", () => {
  const { rateRounded, totalReconciled } = reconcilePlotTotals({
    predicted_price_per_sqft: 9449.936,
    area_sqft: 1500,
  });
  assert.equal(rateRounded, 9450);
  assert.equal(totalReconciled, 14175000);
});

test("adaptCompareResponse produces reconciled totals, what-differs lines, missing-provenance safety, and passes wording guard", () => {
  const adapted = adaptCompareResponse({
    plot_a: {
      locality_name: "Simmakkal",
      land_type: "residential",
      area_sqft: 1500,
      road_width_ft: 30,
      predicted_price_per_sqft: 9449.936,
      interval_80_low: 8500.2,
      interval_80_high: 10400.8,
      guideline: { available: false },
    },
    plot_b: {
      locality_name: "Anna Nagar",
      land_type: "residential",
      area_sqft: 1200,
      road_width_ft: 40,
      predicted_price_per_sqft: 8200.4,
      interval_80_low: 7500.1,
      interval_80_high: 9000.6,
      guideline: { available: true, median: 5000 },
    },
    comparison: { drivers: [] },
    provenance: null, // missing -> unverified
  });

  assert.equal(adapted.origin, "unverified");
  assert.equal(adapted.plotA.rateRounded, 9450);
  assert.equal(adapted.plotA.totalReconciled, 14175000);
  assert.ok(adapted.whatDiffers.some((s) => s.includes("Plot A is")));
  assert.ok(adapted.whatDiffers.some((s) => s.includes("Road width differs")));
  assert.ok(adapted.whatDiffers.some((s) => s.includes("Plot area differs")));

  const text = collectStrings(adapted).join(" ").toLowerCase();
  for (const term of FORBIDDEN_PREDICTIVE_WORDS) {
    assert.equal(text.includes(term), false, `Forbidden term "${term}" found in Compare output`);
  }
});
