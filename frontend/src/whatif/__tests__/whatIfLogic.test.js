/**
 * Unit tests for What-If pure logic.
 * Live fixture captured 2026-12-22 from local FastAPI TestClient
 * POST /api/v1/simulation/scenarios (locality_id=1 Simmakkal, area_sqft=1500).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { FORBIDDEN_PREDICTIVE_WORDS } from "../../compare/compareLogic.js";
import { formatProjectSourceLabel } from "../../explore/exploreLogic.js";
import {
  SAMPLE_WHATIF,
  WHATIF_CAPTION,
  WHATIF_RULES_UNVERIFIED_NOTE,
  WHATIF_SEPARATE_FROM_MODEL_NOTE,
  adaptWhatIfResponse,
  buildWhatIfPayload,
  validateWhatIfForm,
} from "../whatIfLogic.js";

const LIVE_SCENARIOS_FIXTURE = JSON.parse(
  readFileSync(
    new URL("./fixtures/scenarios_simmakkal.json", import.meta.url),
    "utf-8"
  )
);

function collectStrings(obj, out = []) {
  if (typeof obj === "string") out.push(obj);
  else if (Array.isArray(obj)) obj.forEach((v) => collectStrings(v, out));
  else if (obj && typeof obj === "object") Object.values(obj).forEach((v) => collectStrings(v, out));
  return out;
}

test("validateWhatIfForm rejects missing locality and bad hypothetical distance", () => {
  const errs = validateWhatIfForm({ localityId: "", includeHypothetical: true, distanceKm: "-1" });
  assert.ok(errs.localityId);
  assert.ok(errs.distanceKm);
  assert.deepEqual(validateWhatIfForm(SAMPLE_WHATIF), {});
});

test("buildWhatIfPayload omits optional area and hypothetical project when disabled", () => {
  const payload = buildWhatIfPayload({ ...SAMPLE_WHATIF, areaSqft: "", includeHypothetical: false });
  assert.equal(payload.locality_id, 1);
  assert.equal("area_sqft" in payload, false);
  assert.equal("hypothetical_project" in payload, false);
});

test("adaptWhatIfResponse runs against real captured backend fixture, reconciles totals, and passes wording guard", () => {
  const adapted = adaptWhatIfResponse(LIVE_SCENARIOS_FIXTURE);
  assert.equal(adapted.origin, "synthetic");
  assert.equal(adapted.caption, WHATIF_CAPTION);
  assert.equal(adapted.rulesUnverifiedNote, WHATIF_RULES_UNVERIFIED_NOTE);
  assert.equal(adapted.separateFromModelNote, WHATIF_SEPARATE_FROM_MODEL_NOTE);
  assert.equal(adapted.baselineLabel, "Baseline: mean model estimate for Simmakkal training parcels");
  assert.equal(adapted.scenarios.length, 3);
  assert.equal(adapted.scenarios[0].label, "Low assumed change");
  assert.equal(adapted.scenarios[0].pctText, "2.08%");
  assert.equal(adapted.scenarios[0].adjustedTotalText, "₹1,69,11,000"); // 11274 * 1500
  assert.equal(adapted.projects.length, 20);
  assert.match(adapted.explanation, /9 project types/i);
  assert.match(adapted.explanation, /25%/);

  const text = collectStrings(adapted).join(" ").toLowerCase();
  for (const term of FORBIDDEN_PREDICTIVE_WORDS) {
    assert.equal(text.includes(term), false, `Forbidden term "${term}" found in What-If output`);
  }
});

test("adaptWhatIfResponse treats missing provenance as unverified and reuses Official source rule", () => {
  const adapted = adaptWhatIfResponse({ ...LIVE_SCENARIOS_FIXTURE, provenance: null });
  assert.equal(adapted.origin, "unverified");
  assert.equal(
    formatProjectSourceLabel({
      provenance: { source_is_official: false, verified: true, source_url: "https://newstodaynet.com/a" },
    }),
    "Source: newstodaynet.com — news report, not an official source"
  );
});
