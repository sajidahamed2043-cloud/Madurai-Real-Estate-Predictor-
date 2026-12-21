import assert from "node:assert/strict";
import test from "node:test";
import {
  formatAreaSqft,
  formatInr,
  formatPerSqft,
  formatPercent,
  formatSignedPerSqft,
} from "../formatters.js";
import {
  DERIVED_24_FIELDS,
  INT_DERIVED_FIELDS,
  SAMPLE_PLOT,
  STRING_DERIVED_FIELDS,
  adaptFairPriceResponse,
  buildFairPricePayload,
  convertAreaToSqft,
  mapBackendFieldErrors,
  scaleDriverBars,
  validateValuateForm,
} from "../valuateLogic.js";
import { CAPTURED_CONTEXTS } from "./fixtures.js";

/**
 * Reference implementation of the legacy UI's 29-feature payload builder
 * (mirrors `useParcelLocationForm.buildPredictPayload`) to verify 100% feature parity.
 */
function legacyBuild29Features(ctx, { landType, areaSqft, roadWidthFt }, overrides = {}) {
  const effective = { ...ctx.model_features, ...overrides };
  const out = {
    locality_name: ctx.locality_name,
    zone_type: ctx.zone_type,
    land_type: landType,
    area_sqft: parseFloat(areaSqft),
    road_width_ft: parseFloat(roadWidthFt),
  };
  for (const field of DERIVED_24_FIELDS) {
    if (STRING_DERIVED_FIELDS.has(field)) {
      out[field] = String(effective[field]);
    } else if (INT_DERIVED_FIELDS.has(field)) {
      out[field] = parseInt(effective[field], 10);
    } else {
      out[field] = parseFloat(effective[field]);
    }
  }
  return out;
}

test("Fixture 1 (Simmakkal standard with asking price): exact 29-feature parity + explicit asking price", () => {
  const ctx = CAPTURED_CONTEXTS["1"];
  const form = {
    localityId: "1",
    landType: "residential",
    areaSqft: "1723.7",
    roadWidthFt: "30",
    askingPrice: "9000",
  };
  const actual = buildFairPricePayload(form, ctx, {});
  const expected = {
    ...legacyBuild29Features(ctx, form, {}),
    asking_price_per_sqft: 9000,
  };

  assert.deepEqual(actual, expected);
  assert.equal("tolerance_pct" in actual, false);
});

test("Fixture 2 (Anna Nagar with 3 overrides, blank asking): exact parity & omits asking/tolerance", () => {
  const ctx = CAPTURED_CONTEXTS["6"];
  const form = {
    localityId: "6",
    landType: "residential",
    areaSqft: "2400",
    roadWidthFt: "40",
    askingPrice: "",
  };
  const overrides = {
    dist_main_road_km: "0.4",
    project_count_within_3km: "2",
    nearest_project_stage_as_of_date: "under_construction",
  };

  const actual = buildFairPricePayload(form, ctx, overrides);
  const expected = legacyBuild29Features(ctx, form, overrides);

  assert.deepEqual(actual, expected);
  assert.equal(actual.dist_main_road_km, 0.4);
  assert.equal(actual.project_count_within_3km, 2);
  assert.equal(actual.nearest_project_stage_as_of_date, "under_construction");
  assert.equal("asking_price_per_sqft" in actual, false);
  assert.equal("tolerance_pct" in actual, false);
});

test("Fixture 3 (Goripalayam Patta cent-to-sqft autofill, blank asking): exact parity & no 8000/8500", () => {
  const ctx = CAPTURED_CONTEXTS["2"];
  const convertedSqft = convertAreaToSqft(3.5, "cent");
  assert.equal(convertedSqft, 1524.6);

  const form = {
    localityId: "2",
    landType: "residential",
    areaSqft: String(convertedSqft),
    roadWidthFt: "25",
    askingPrice: "   ",
  };
  const actual = buildFairPricePayload(form, ctx, {});
  const expected = legacyBuild29Features(ctx, form, {});

  assert.deepEqual(actual, expected);
  assert.equal(actual.area_sqft, 1524.6);
  assert.equal("asking_price_per_sqft" in actual, false);
  assert.equal("tolerance_pct" in actual, false);
  assert.notEqual(SAMPLE_PLOT.askingPrice, "8000");
  assert.notEqual(SAMPLE_PLOT.askingPrice, "8500");
  assert.equal(SAMPLE_PLOT.askingPrice, "");
});

test("validateValuateForm catches missing required fields and non-positive numbers", () => {
  const emptyCheck = validateValuateForm({
    localityId: "",
    landType: "",
    areaSqft: "",
    roadWidthFt: "",
    askingPrice: "",
  });
  assert.equal(emptyCheck.valid, false);
  assert.ok(emptyCheck.errors.localityId);
  assert.ok(emptyCheck.errors.landType);
  assert.ok(emptyCheck.errors.areaSqft);
  assert.ok(emptyCheck.errors.roadWidthFt);
  assert.equal(emptyCheck.errors.askingPrice, undefined);

  const badNums = validateValuateForm({
    localityId: "1",
    landType: "residential",
    areaSqft: "-10",
    roadWidthFt: "0",
    askingPrice: "-500",
  });
  assert.equal(badNums.valid, false);
  assert.ok(badNums.errors.areaSqft);
  assert.ok(badNums.errors.roadWidthFt);
  assert.ok(badNums.errors.askingPrice);

  const valid = validateValuateForm({
    localityId: "1",
    landType: "residential",
    areaSqft: "1500",
    roadWidthFt: "30",
    askingPrice: "",
  });
  assert.equal(valid.valid, true);
  assert.deepEqual(valid.errors, {});
});

test("mapBackendFieldErrors maps FastAPI 422 field keys onto Valuate form fields", () => {
  const mapped = mapBackendFieldErrors({
    asking_price_per_sqft: "Input should be greater than 0",
    area_sqft: "Input should be a valid number",
    road_width_ft: "Must be positive",
  });
  assert.equal(mapped.askingPrice, "Input should be greater than 0");
  assert.equal(mapped.areaSqft, "Input should be a valid number");
  assert.equal(mapped.roadWidthFt, "Must be positive");
});

test("adaptFairPriceResponse handles null verdict/gap (no asking price) and computes total = estimate * area", () => {
  const adapted = adaptFairPriceResponse(
    {
      asking_price_per_sqft: null,
      predicted_price_per_sqft: 9428.25,
      base_value_per_sqft: 6620.35,
      price_gap_pct: null,
      verdict: null,
      interval_80_low: 7924.17,
      interval_80_high: 10932.34,
      interval_90_low: 7453.88,
      interval_90_high: 11402.63,
      explanation: [
        { feature: "zone_type", value: "core", effect: 2497.63, sentence: "urban zone type raises the estimate by 2498 INR per sq ft" },
        { feature: "land_type", value: "residential", effect: -863.61, sentence: "land use category lowers the estimate by 864 INR per sq ft" },
      ],
      provenance: {
        origin: "synthetic",
        source_kind: "model_output",
        training_data_origin: "synthetic",
        verified: false,
      },
    },
    { areaSqft: 1500 }
  );

  assert.equal(adapted.hasAsking, false);
  assert.equal(adapted.verdict, null);
  assert.equal(adapted.verdictLabel, null);
  assert.equal(adapted.priceGapPct, null);
  assert.equal(adapted.baseValuePerSqft, 6620.35);
  assert.equal(adapted.totalValue, 9428 * 1500);
  assert.equal(adapted.trainingDataOrigin, "synthetic");
  assert.equal(adapted.drivers.length, 2);
});

test("Indian rupee and numeric formatters use lakh/crore grouping", () => {
  assert.equal(formatInr(1625387), "₹16,25,387");
  assert.equal(formatInr(16251483.55, { decimals: 2 }), "₹1,62,51,483.55");
  assert.equal(formatPerSqft(9428.26), "₹9,428 / sq ft");
  assert.equal(formatSignedPerSqft(2497.6), "+₹2,498 / sq ft");
  assert.equal(formatSignedPerSqft(-863.6), "−₹864 / sq ft");
  assert.equal(formatPercent(-9.85, { decimals: 2 }), "−9.85%");
  assert.equal(formatPercent(4.2, { decimals: 1 }), "+4.2%");
  assert.equal(formatAreaSqft(1723.7), "1,723.7 sq ft");
  assert.equal(formatAreaSqft(1500), "1,500 sq ft");
});

test("scaleDriverBars sets largest absolute driver to 100% and splits sides by sign", () => {
  const scaled = scaleDriverBars([
    { feature: "land_type", value: "residential", effect: -1250, sentence: "lowers" },
    { feature: "zone_type", value: "core", effect: 2500, sentence: "raises" },
    { feature: "flat", value: 0, effect: 0, sentence: "none" },
  ]);

  assert.equal(scaled[0].feature, "zone_type");
  assert.equal(scaled[0].widthPct, 100);
  assert.equal(scaled[0].side, "positive");

  assert.equal(scaled[1].feature, "land_type");
  assert.equal(scaled[1].widthPct, 50);
  assert.equal(scaled[1].side, "negative");

  assert.equal(scaled[2].feature, "flat");
  assert.equal(scaled[2].side, "neutral");
});

test("headline total and Total cost payload reconcile using shared roundHalfUpRupee", async () => {
  const { buildAcquisitionCostPayload, resolvePriceBasis } = await import(
    "../acquisitionCostLogic.js"
  );
  const adapted = adaptFairPriceResponse(
    { predicted_price_per_sqft: 9449.936, explanation: [] },
    { areaSqft: 1500 }
  );
  const resolved = resolvePriceBasis({ basis: "estimate", adapted });
  const payload = buildAcquisitionCostPayload({
    pricePerSqft: resolved.pricePerSqft,
    areaSqft: adapted.areaSqft,
  });

  assert.equal(resolved.pricePerSqft, 9450);
  assert.equal(adapted.totalValue, 14_175_000);
  assert.equal(payload.price_per_sqft * payload.area_sqft, 14_175_000);
});
