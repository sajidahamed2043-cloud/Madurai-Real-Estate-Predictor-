/**
 * Unit tests for Compare pure logic.
 * Live fixture captured 2026-12-22 from local FastAPI TestClient
 * POST /api/v1/valuation/compare (Simmakkal vs Anna Nagar, 1500 sq ft, 30 ft road).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { formatProjectSourceLabel } from "../../explore/exploreLogic.js";
import {
  FORBIDDEN_PREDICTIVE_WORDS,
  SAMPLE_PLOT_A,
  SAMPLE_PLOT_B,
  adaptCompareResponse,
  buildComparePayload,
  reconcilePlotTotals,
  validateCompareForm,
} from "../compareLogic.js";

const LIVE_COMPARE_FIXTURE = JSON.parse(
  readFileSync(
    new URL("./fixtures/compare_simmakkal_anna_nagar.json", import.meta.url),
    "utf-8"
  )
);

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

test("adaptCompareResponse runs against real captured backend fixture and passes wording guard", () => {
  const adapted = adaptCompareResponse(LIVE_COMPARE_FIXTURE);
  assert.equal(adapted.origin, "synthetic");
  assert.equal(adapted.plotA.localityName, "Simmakkal");
  assert.equal(adapted.plotB.localityName, "Anna Nagar");
  assert.equal(adapted.plotA.rateRounded, Math.round(LIVE_COMPARE_FIXTURE.plot_a.predicted_price_per_sqft));
  assert.equal(adapted.plotA.totalReconciled, adapted.plotA.rateRounded * 1500);
  assert.equal(adapted.plotA.guidelineText, "No guideline value on file");
  assert.ok(adapted.plotA.band80Text && adapted.plotA.band80Text.includes("–"));
  assert.ok(adapted.whatDiffers.some((s) => s.includes("Locality differs: Simmakkal vs Anna Nagar.")));

  const text = collectStrings(adapted).join(" ").toLowerCase();
  for (const term of FORBIDDEN_PREDICTIVE_WORDS) {
    assert.equal(text.includes(term), false, `Forbidden term "${term}" found in Compare output`);
  }
});

test("adaptCompareResponse treats missing provenance as unverified and reuses Official source rule", () => {
  const adapted = adaptCompareResponse({ ...LIVE_COMPARE_FIXTURE, provenance: null });
  assert.equal(adapted.origin, "unverified");
  assert.equal(
    formatProjectSourceLabel({
      provenance: { source_is_official: true, verified: false, source_url: "https://tnreginet.gov.in/" },
    }),
    "Source: tnreginet.gov.in — official site, not yet confirmed"
  );
  assert.equal(
    formatProjectSourceLabel({
      provenance: { source_is_official: true, verified: true, source_url: "https://tnreginet.gov.in/" },
    }),
    "Official source"
  );
});
