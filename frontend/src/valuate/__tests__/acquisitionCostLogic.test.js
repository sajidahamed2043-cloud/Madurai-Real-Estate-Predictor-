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

test("model estimate rounds half-up to nearest whole rupee before payload; asking and custom stay exact", () => {
  const adapted = {
    hasAsking: true,
    askingPricePerSqft: 8500.75,
    estimatePerSqft: 9449.936,
    areaSqft: 1500,
    guideline: null,
  };

  // 9449.936 * 1500 would be 14,174,904 unrounded, but rounded per-sqft (9450) * 1500 = 14,175,000
  const est = resolvePriceBasis({ basis: "estimate", adapted });
  assert.equal(est.valid, true);
  assert.equal(est.pricePerSqft, 9450);
  const estPayload = buildAcquisitionCostPayload({
    pricePerSqft: est.pricePerSqft,
    areaSqft: adapted.areaSqft,
    guideline: adapted.guideline,
  });
  assert.deepEqual(estPayload, { price_per_sqft: 9450, area_sqft: 1500 });
  assert.equal(estPayload.price_per_sqft * estPayload.area_sqft, 14_175_000);

  // Exact .5 rounds half-up
  const half = resolvePriceBasis({
    basis: "estimate",
    adapted: { ...adapted, estimatePerSqft: 9449.5 },
  });
  assert.equal(half.pricePerSqft, 9450);

  // Asking price and custom amount pass through unrounded
  const ask = resolvePriceBasis({ basis: "asking", adapted });
  assert.equal(ask.valid, true);
  assert.equal(ask.pricePerSqft, 8500.75);

  const custom = resolvePriceBasis({
    basis: "custom",
    customPricePerSqft: "5000.25",
    adapted,
  });
  assert.equal(custom.valid, true);
  assert.equal(custom.pricePerSqft, 5000.25);
});

test("adaptAcquisitionCostResponse handles guideline_missing false with guideline above price", () => {
  const res = adaptAcquisitionCostResponse({
    configured: true,
    price_value: 7_500_000,
    guideline_value: 18_000_000,
    duty_base: 18_000_000,
    duty_base_source: "guideline",
    stamp_duty_pct: 7,
    stamp_duty_amount: 1_260_000,
    registration_fee_pct: 2,
    registration_fee_amount: 360_000,
    total_govt_charges: 1_620_000,
    total_acquisition_cost: 9_120_000,
    guideline_missing: false,
    rates_verified: false,
    rates_as_of: "2026-12-19",
    rates_source_url: "https://tnreginet.gov.in",
    scope_notes: ["Plain land sale deeds only."],
    provenance: { verified: false, source_is_official: true, source_kind: "official" },
  });

  assert.equal(res.guidelineMissing, false);
  assert.equal(res.dutyBaseSource, "guideline");
  assert.equal(res.dutyBase, 18_000_000);
  assert.equal(res.totalAcquisitionCost, 9_120_000);
  assert.match(res.dutyBaseReason, /guideline value is higher/i);
});
