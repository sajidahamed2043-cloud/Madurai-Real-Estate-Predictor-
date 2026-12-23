/**
 * Unit tests for Budget-to-Locality Finder pure logic.
 * Live fixture captured 2026-12-23 from local FastAPI TestClient
 * POST /api/v1/valuation/budget-finder (budget=8,500,000, area=1500, residential).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  FORBIDDEN_BUDGET_WORDS,
  SAMPLE_BUDGET_FORM,
  STRETCH_EXPLANATION,
  adaptBudgetFinderResponse,
  buildBudgetPayload,
  formatLakhCroreReading,
  validateBudgetForm,
} from "../budgetFinderLogic.js";

const LIVE_BUDGET_FIXTURE = JSON.parse(
  readFileSync(
    new URL("./fixtures/budget_finder_residential_85L.json", import.meta.url),
    "utf-8"
  )
);

function collectStrings(obj, out = []) {
  if (typeof obj === "string") out.push(obj);
  else if (Array.isArray(obj)) obj.forEach((v) => collectStrings(v, out));
  else if (obj && typeof obj === "object") Object.values(obj).forEach((v) => collectStrings(v, out));
  return out;
}

test("formatLakhCroreReading formats lakh, crore, and plain rupees cleanly", () => {
  assert.equal(formatLakhCroreReading(""), "");
  assert.equal(formatLakhCroreReading("8500000"), "₹85 lakh");
  assert.equal(formatLakhCroreReading("12500000"), "₹1.25 crore");
  assert.equal(formatLakhCroreReading("50000"), "₹50,000");
});

test("validateBudgetForm and buildBudgetPayload require all 3 positive/selected inputs", () => {
  const errs = validateBudgetForm({ budgetInr: "", areaSqft: "-5", landType: "" });
  assert.ok(errs.budgetInr);
  assert.ok(errs.areaSqft);
  assert.ok(errs.landType);
  assert.deepEqual(validateBudgetForm(SAMPLE_BUDGET_FORM), {});
  assert.deepEqual(buildBudgetPayload(SAMPLE_BUDGET_FORM), {
    budget_inr: 8500000,
    area_sqft: 1500,
    land_type: "residential",
  });
});

test("adaptBudgetFinderResponse groups real fixture into within/stretch/over and passes wording guard", () => {
  const adapted = adaptBudgetFinderResponse(LIVE_BUDGET_FIXTURE);
  assert.equal(adapted.origin, "synthetic");
  assert.equal(adapted.nothingAffordable, false);
  assert.equal(adapted.groups[0].count, 8); // within
  assert.equal(adapted.groups[1].count, 1); // stretch (Iyer Bungalow)
  assert.equal(adapted.groups[2].count, 9); // over
  assert.equal(adapted.groups[3].count, 0); // insufficient_data
  assert.equal(adapted.groups[1].items[0].localityName, "Iyer Bungalow");
  assert.equal(adapted.groups[1].items[0].medianTotalText, "₹87,39,075");
  assert.equal(adapted.groups[1].explanation, STRETCH_EXPLANATION);

  const text = collectStrings(adapted).join(" ").toLowerCase();
  for (const term of FORBIDDEN_BUDGET_WORDS) {
    assert.equal(text.includes(term), false, `Forbidden word "${term}" in Budget Finder text`);
  }
});

test("adaptBudgetFinderResponse handles nothing-affordable case and missing provenance safely", () => {
  const tooLow = {
    ...LIVE_BUDGET_FIXTURE,
    budget_inr: 500000,
    provenance: null,
    localities: LIVE_BUDGET_FIXTURE.localities.map((it) => ({ ...it, status: "over" })),
  };
  const adapted = adaptBudgetFinderResponse(tooLow);
  assert.equal(adapted.origin, "unverified");
  assert.equal(adapted.nothingAffordable, true);
  assert.match(adapted.nothingAffordableText, /Othakadai/);
  assert.match(adapted.nothingAffordableText, /₹28,30,185/);
});
