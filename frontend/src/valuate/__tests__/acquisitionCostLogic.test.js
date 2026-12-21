import assert from "node:assert/strict";
import test from "node:test";
import {
  adaptAcquisitionCostResponse,
  buildAcquisitionCostPayload,
  defaultPriceBasis,
  resolvePriceBasis,
} from "../acquisitionCostLogic.js";

test("defaultPriceBasis uses asking price only when entered, else model estimate", () => {
  assert.equal(defaultPriceBasis({ hasAsking: true, askingPricePerSqft: 8500 }), "asking");
  assert.equal(defaultPriceBasis({ hasAsking: false, askingPricePerSqft: null }), "estimate");
  assert.equal(defaultPriceBasis({ hasAsking: true, askingPricePerSqft: 0 }), "estimate");
  assert.equal(defaultPriceBasis(null), "estimate");
});

test("resolvePriceBasis validates custom amount and never invents a hidden default", () => {
  const adapted = { hasAsking: false, askingPricePerSqft: null, estimatePerSqft: 9450 };

  const est = resolvePriceBasis({ basis: "estimate", adapted });
  assert.equal(est.valid, true);
  assert.equal(est.pricePerSqft, 9450);

  const askMissing = resolvePriceBasis({ basis: "asking", adapted });
  assert.equal(askMissing.valid, false);
  assert.equal(askMissing.pricePerSqft, null);

  const customEmpty = resolvePriceBasis({ basis: "custom", customPricePerSqft: "", adapted });
  assert.equal(customEmpty.valid, false);
  assert.equal(customEmpty.pricePerSqft, null);

  const customNeg = resolvePriceBasis({ basis: "custom", customPricePerSqft: "-10", adapted });
  assert.equal(customNeg.valid, false);

  const customTooHigh = resolvePriceBasis({
    basis: "custom",
    customPricePerSqft: "2000000",
    adapted,
  });
  assert.equal(customTooHigh.valid, false);

  const customOk = resolvePriceBasis({ basis: "custom", customPricePerSqft: "5000", adapted });
  assert.equal(customOk.valid, true);
  assert.equal(customOk.pricePerSqft, 5000);
});

test("buildAcquisitionCostPayload omits guideline when unavailable", () => {
  const withoutGuide = buildAcquisitionCostPayload({
    pricePerSqft: 5000,
    areaSqft: 1000,
    guideline: { available: false, median: null },
  });
  assert.deepEqual(withoutGuide, { price_per_sqft: 5000, area_sqft: 1000 });
  assert.equal("guideline_value_per_sqft" in withoutGuide, false);

  const withGuide = buildAcquisitionCostPayload({
    pricePerSqft: 5000,
    areaSqft: 1000,
    guideline: { available: true, median: 6200 },
  });
  assert.deepEqual(withGuide, {
    price_per_sqft: 5000,
    area_sqft: 1000,
    guideline_value_per_sqft: 6200,
  });
});

test("adaptAcquisitionCostResponse handles unconfigured and guideline-higher cases cleanly", () => {
  const unconfigured = adaptAcquisitionCostResponse({
    configured: false,
    message: "Rates not configured.",
    scope_notes: ["Plain land sale deeds only."],
  });
  assert.equal(unconfigured.configured, false);
  assert.equal(unconfigured.message, "Rates not configured.");

  const guideHigher = adaptAcquisitionCostResponse({
    configured: true,
    price_value: 4000000,
    guideline_value: 6000000,
    duty_base: 6000000,
    duty_base_source: "guideline",
    stamp_duty_pct: 7,
    stamp_duty_amount: 420000,
    registration_fee_pct: 2,
    registration_fee_amount: 120000,
    total_govt_charges: 540000,
    total_acquisition_cost: 4540000,
    guideline_missing: false,
    rates_verified: false,
    rates_as_of: "2026-12-19",
    rates_source_url: "https://tnreginet.gov.in",
    scope_notes: ["No concessions."],
    provenance: { verified: false, source_is_official: true, source_kind: "official" },
  });
  assert.equal(guideHigher.configured, true);
  assert.equal(guideHigher.dutyBaseSource, "guideline");
  assert.match(guideHigher.dutyBaseReason, /Guideline value is higher/i);
  assert.equal(guideHigher.ratesVerified, false);
});
