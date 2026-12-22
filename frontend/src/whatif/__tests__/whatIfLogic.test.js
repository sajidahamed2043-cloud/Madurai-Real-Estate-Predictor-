import assert from "node:assert/strict";
import test from "node:test";
import { FORBIDDEN_PREDICTIVE_WORDS } from "../../compare/compareLogic.js";
import {
  SAMPLE_WHATIF,
  WHATIF_CAPTION,
  adaptWhatIfResponse,
  buildWhatIfPayload,
  validateWhatIfForm,
} from "../whatIfLogic.js";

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

test("adaptWhatIfResponse reconciles low/base/high totals, safe origin, and passes wording guard", () => {
  const adapted = adaptWhatIfResponse({
    available: true,
    locality_name: "Simmakkal",
    baseline_price_per_sqft: 9449.936,
    area_sqft: 1500,
    scenarios: {
      low: {
        combined_uplift_pct: 2.08,
        projected_price_per_sqft: 11273.65,
        cap_applied: false,
        contributions: [
          {
            name: "Vaigai Riverfront Development",
            project_type: "other",
            status: "under_construction",
            distance_km: 0.123,
            provenance_kind: "seeded_project",
            in_model_snapshot: true,
          },
        ],
      },
      base: {
        combined_uplift_pct: 3.0,
        projected_price_per_sqft: 9733.434,
        cap_applied: false,
        contributions: [
          {
            name: "Vaigai Riverfront Development",
            project_type: "other",
            status: "under_construction",
            distance_km: 0.123,
            provenance_kind: "seeded_project",
            in_model_snapshot: true,
          },
        ],
      },
      high: {
        combined_uplift_pct: 6.0,
        projected_price_per_sqft: 10016.932,
        cap_applied: false,
        contributions: [],
      },
    },
    provenance: null, // missing -> unverified
  });

  assert.equal(adapted.origin, "unverified");
  assert.equal(adapted.caption, WHATIF_CAPTION);
  assert.equal(adapted.baselineTotalText, "₹1,41,75,000");
  assert.equal(adapted.scenarios.length, 3);
  assert.equal(adapted.scenarios[0].upliftPctText, "2.08%");
  assert.equal(adapted.scenarios[0].adjustedTotalText, "₹1,69,11,000"); // 11274 * 1500
  assert.equal(adapted.projects.length, 1);

  const text = collectStrings(adapted).join(" ").toLowerCase();
  for (const term of FORBIDDEN_PREDICTIVE_WORDS) {
    assert.equal(text.includes(term), false, `Forbidden term "${term}" found in What-If output`);
  }
});
