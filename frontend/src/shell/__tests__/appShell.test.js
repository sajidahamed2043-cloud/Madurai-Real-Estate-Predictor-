import { rangePositions, relativeLength } from "../../ui/chartScale.js";
import { calculateLoan } from "../../buy/loanMath.js";
import { stops, roadLayout } from "../journeyStops.js";
import assert from "node:assert/strict";
import test from "node:test";
import { helpFor } from "../controlHelp.js";
import { createCityScope } from "../cityScope.js";
import { TOUR_STEPS, TOUR_STORAGE_KEY } from "../tourSteps.js";
import { EVIDENCE_KINDS, EVIDENCE_KIND_ORDER } from "../../data/evidenceKinds.js";
import { resolveDataMode } from "../dataMode.js";
import { getEvidenceKeyEntries } from "../evidenceKeyData.js";
import {
  ALL_VIEWS,
  DEFAULT_VIEW,
  PRIMARY_VIEWS,
  formatViewHash,
  getViewMeta,
  parseViewHash,
  VIEW_PURPOSES,
} from "../hashNav.js";

test("journey has five optional destinations with distinct guide entries and direct links", () => {
  assert.deepEqual(stops.map(s => s.id), ["explore", "valuate", "compare", "plan", "verify"]);
  assert.match(TOUR_STEPS[0].text, /Your journey/);
  for (const stop of stops) {
    assert.equal(parseViewHash(formatViewHash(stop.id)), stop.id);
    assert.equal(helpFor("home", stop.name), stop.help);
    assert.notEqual(stop.help, helpFor("home", stop.label));
  }
  assert.ok(PRIMARY_VIEWS.some(view => view.id === "what-if"));
});

test("road bends pass through the middle of each link in both layouts", () => {
  for (const vertical of [true, false]) {
    const { positions, path } = roadLayout(vertical);
    assert.equal(positions.length, stops.length);
    positions.forEach((point, index) => {
      assert.equal(point[vertical ? 1 : 0], (index + 0.5) * (vertical ? 80 : 200));
      assert.ok(path.split(/ M| C/)[index].endsWith(point.join(",")));
    });
  }
});

test("switching city remounts the result-owning view tree", () => {
  function CityViews() {}
  const old = createCityScope(CityViews, "madurai", { city: { city_id: "madurai" } });
  const next = createCityScope(CityViews, "test_city", { city: { city_id: "test_city" } });
  assert.notEqual(old.key, next.key);
  assert.equal(old.type, next.type);
  assert.deepEqual(Object.keys(next.props), ["city"]);
});

test("each screen has one plain purpose sentence", () => {
  assert.deepEqual(Object.keys(VIEW_PURPOSES).sort(), ALL_VIEWS.map(view => view.id).sort());
  assert.ok(Object.values(VIEW_PURPOSES).every(text => text.endsWith(".") && !/\b(FSI|SHAP|API)\b/.test(text)));
});

test("page help covers every module and explains how to reveal conditional controls", () => {
  for (const view of PRIMARY_VIEWS) assert.ok(helpFor("home", view.label));
  for (const [view, trigger, next] of [
    ["explore", "3D columns", "view controls"],
    ["valuate", "Estimate and check price", "report"],
    ["compare", "Budget finder", "budget"],
    ["what-if", "Add a hypothetical project", "distance"],
    ["plan", "Compute buildable envelope", "exports"],
    ["verify", "Upload & Extract", "review"],
    ["data", "Add notice", "form"],
  ]) assert.ok(helpFor(view, trigger).includes(next), trigger);
});

test("page help distinguishes results, camera tools and exports from form fields", () => {
  assert.match(helpFor("plan", "Road width (ft)"), /road width/);
  assert.match(helpFor("plan", "Inside"), /roof/);
  assert.match(helpFor("plan", "Save image"), /PNG/);
  assert.match(helpFor("plan", "Download SVG"), /drawing/);
  assert.match(helpFor("plan", "Save JSON"), /editable/);
  assert.match(helpFor("valuate", "Create report"), /printable/);
  assert.match(helpFor("verify", "Confirmed document area unit"), /unit/);
  assert.match(helpFor("verify", "I checked all four fields against my document"), /enable confirmation/);
  assert.match(helpFor("data", "Show full text"), /wording/);
  assert.equal(helpFor("verify", "Inside"), undefined);
});

test("tour covers each screen with a plain description and a stable offer key", () => {
  assert.deepEqual(TOUR_STEPS.map(step => step.view), ALL_VIEWS.map(view => view.id));
  assert.ok(TOUR_STEPS.every(step => step.title && step.text && !/sample values are filled automatically/i.test(step.text)));
  assert.equal(TOUR_STORAGE_KEY, "mli-tour-offered-v1");
});

test("parseViewHash resolves all nine canonical views and normalizes case/slashes", () => {
  assert.equal(PRIMARY_VIEWS.length, 6);
  assert.equal(ALL_VIEWS.length, 9);
  assert.equal(parseViewHash("#buy"), "buy");
  assert.equal(parseViewHash("#home"), "home");
  assert.equal(DEFAULT_VIEW, "home");
  assert.equal(formatViewHash("home"), "#home");

  assert.equal(parseViewHash("#explore"), "explore");
  assert.equal(parseViewHash("#valuate"), "valuate");
  assert.equal(parseViewHash("#compare"), "compare");
  assert.equal(parseViewHash("#what-if"), "what-if");
  assert.equal(parseViewHash("#plan"), "plan");
  assert.equal(parseViewHash("#verify"), "verify");
  assert.equal(parseViewHash("#data"), "data");

  // Case, leading slash, and query fragment normalization
  assert.equal(parseViewHash("#/VALUATE"), "valuate");
  assert.equal(parseViewHash("#What-If?loc=1"), "what-if");
  assert.equal(parseViewHash("  #compare  "), "compare");
});

test("parseViewHash falls back to home for empty, missing, or unknown hashes", () => {
  assert.equal(parseViewHash(""), DEFAULT_VIEW);
  assert.equal(parseViewHash("#"), DEFAULT_VIEW);
  assert.equal(parseViewHash(null), DEFAULT_VIEW);
  assert.equal(parseViewHash(undefined), DEFAULT_VIEW);
  assert.equal(parseViewHash("#unknown-route"), DEFAULT_VIEW);
  assert.equal(parseViewHash("#styleguide"), DEFAULT_VIEW);
});

test("formatViewHash formats valid view IDs and falls back to #home for unknown values", () => {
  assert.equal(formatViewHash("explore"), "#explore");
  assert.equal(formatViewHash("valuate"), "#valuate");
  assert.equal(formatViewHash("what-if"), "#what-if");
  assert.equal(formatViewHash("data"), "#data");
  assert.equal(formatViewHash("VALUATE"), "#valuate");
  assert.equal(formatViewHash("not-a-view"), "#home");
  assert.equal(formatViewHash(""), "#home");
  assert.equal(formatViewHash(null), "#home");

  assert.equal(getViewMeta("what-if").title, "What-If Scenarios");
  assert.equal(getViewMeta("bogus").id, "home");
});

test("resolveDataMode maps synthetic, real, and mixed origins accurately", () => {
  const synth = resolveDataMode({ phase: "ok", trainingDataOrigin: "synthetic" });
  assert.equal(synth.mode, "synthetic");
  assert.equal(synth.label, "Synthetic data");
  assert.equal(synth.tone, "amber");
  assert.match(synth.explanation.toLowerCase(), /synthetic data is illustrative/);

  const real = resolveDataMode({ phase: "ok", trainingDataOrigin: "real" });
  assert.equal(real.mode, "real");
  assert.equal(real.label, "Real data");
  assert.equal(real.tone, "primary");

  const mixed = resolveDataMode({ phase: "ok", trainingDataOrigin: "mixed" });
  assert.equal(mixed.mode, "mixed");
  assert.equal(mixed.label, "Mixed data");
  assert.equal(mixed.tone, "accent");
});

test("resolveDataMode never defaults to real when origin is missing, unverified, or server is offline", () => {
  const cases = [
    resolveDataMode({ phase: "ok", trainingDataOrigin: null }),
    resolveDataMode({ phase: "ok", trainingDataOrigin: undefined }),
    resolveDataMode({ phase: "ok", trainingDataOrigin: "" }),
    resolveDataMode({ phase: "ok", trainingDataOrigin: "unverified" }),
    resolveDataMode({ phase: "ok", trainingDataOrigin: "unknown" }),
    resolveDataMode({ phase: "loading", trainingDataOrigin: null }),
    resolveDataMode({ phase: "offline", trainingDataOrigin: "real" }),
    resolveDataMode({ phase: "offline", trainingDataOrigin: "synthetic" }),
    resolveDataMode(),
  ];

  for (const res of cases) {
    assert.equal(res.mode, "unknown");
    assert.equal(res.label, "Data source unknown");
    assert.notEqual(res.mode, "real");
    assert.notEqual(res.label, "Real data");
  }
});

test("EvidenceKeyDrawer list covers every kind declared in evidenceKinds.js with zero drift", () => {
  const entries = getEvidenceKeyEntries();
  const drawerKinds = new Set(entries.map((entry) => entry.kind));
  const canonicalKinds = Object.keys(EVIDENCE_KINDS);

  assert.equal(entries.length, EVIDENCE_KIND_ORDER.length);
  assert.ok(canonicalKinds.length >= 14, "Expected all 13 evidence kinds plus unverified");

  for (const kind of canonicalKinds) {
    assert.ok(
      drawerKinds.has(kind),
      `Evidence kind "${kind}" from evidenceKinds.js is missing from EvidenceKeyDrawer`
    );
  }

  for (const entry of entries) {
    assert.ok(entry.label && entry.label.trim().length > 0, `Missing label for ${entry.kind}`);
    assert.ok(entry.meaning && entry.meaning.trim().length > 0, `Missing meaning for ${entry.kind}`);
  }
});

test("range markers include outlying asking prices without distorting the interval", () => {
  const marks = rangePositions({ low: 10, high: 30 }, 20, 50);
  assert.deepEqual(marks, { start: 5, end: 50, estimate: 27.5, asking: 95 });
  assert.equal(rangePositions({low: 2, high: 2}, 2).estimate, 50);
  assert.equal(rangePositions({low: 2, high: 5}, 3).asking, null);
  assert.equal(rangePositions({low: null, high: 5}, 3), null);
  assert.equal(rangePositions({low: 5, high: 2}, 3), null);
});

test("bar scales preserve proportions and omit missing or unusable inputs", () => {
  assert.equal(relativeLength(30, 120), 0.25);
  assert.equal(relativeLength(0, 120), 0);
  for (const value of [null, undefined, NaN, -1, 130]) {
    assert.equal(relativeLength(value, 120), null);
  }
  assert.equal(relativeLength(0, 0), null);
});

import { mismatch, priceStatus, budgetStatus, covered } from "../../buy/check.js";
test("Buy Check never passes missing inputs and detects inconsistent rectangles", () => {
  assert.equal(priceStatus("", {low:1, high:2}), "Not checked");
  assert.equal(priceStatus("2", {low:"1", high:"10"}), "Within range");
  assert.equal(priceStatus(12, {low:1, high:10}), "Above range");
  assert.equal(budgetStatus(null, 400), "Not checked");
  assert.equal(budgetStatus(300, ""), "Not checked");
  assert.equal(budgetStatus(300, 200), "Over budget");
  assert.ok(mismatch({areaSqft:51,plotWidthFt:5,plotDepthFt:10}));
  assert.ok(!covered({feasible:true,floor_area_source:"rule_not_covered"}));
});

import { costPerBuildable } from "../../buy/check.js";
test("cost uses the rule ceiling, never footprint or a missing limit", () => {
  const p = { feasible:true, floor_area_source:"unverified_rule", floor_area_limit_sqft:"4800", buildable_footprint_sqft:"1677" };
  assert.equal(costPerBuildable(13080000,p), 2725);
  assert.equal(costPerBuildable(null,p), null);
  for (const changed of [{ feasible:false }, { missing_setbacks:["rear"] }, { floor_area_limit_sqft:"0" }, {floor_area_source:"rule_not_covered"}]) {
    assert.equal(costPerBuildable(13080000,{ ...p, ...changed }), null);
  }
});

import { sunDirection } from "../../plan/sun.js";
test("solar direction needs explicit north and latitude, rotates east and west and handles night", () => {
  assert.equal(sunDirection(10,81,540,""), null);
  assert.equal(sunDirection(undefined,81,540,0), null);
  assert.equal(sunDirection(10,81,540,360), null);
  assert.ok(sunDirection(10,81,540,0).x > 0);
  assert.ok(sunDirection(10,81,900,0).x < 0);
  assert.ok(sunDirection(10,81,540,90).z > 0.7);
  assert.ok(sunDirection(10,81,0,90).y < 0);
  assert.ok(sunDirection(10,172,720,0).z < 0);
  assert.ok(sunDirection(10,355,720,0).z > 0);
});

import { rows, translate } from "../../language/ta.js";
test("Tamil keys are unique and complete for navigation, purposes, tour and critical controls", () => {
  const catalog = new Map(rows);
  assert.equal(catalog.size, rows.length);
  for (const [english,tamil] of rows) {
    assert.ok(english.trim());
    assert.match(tamil, /[஀-௿]/u, english);
  }
  for (const key of [...ALL_VIEWS.flatMap(v => [v.label,v.title]), ...Object.values(VIEW_PURPOSES),
    ...Object.values(EVIDENCE_KINDS).map(item => item.label),
    ...TOUR_STEPS.flatMap(step => [step.title,step.text]), "Next","Back","Skip tour","Finish",
    "Explain this page","Not checked","Not available","Demo uses synthetic data","Check plot",
    "Solar time ·","Unverified limit, actual usable area may be smaller."]) {
    assert.ok(catalog.has(key), key);
  }
  assert.equal(translate("₹1,30,80,000"), "₹1,30,80,000");
  for (const [source, target] of rows) {
    assert.equal(source.split("{place}").length, target.split("{place}").length);
    assert.equal(source.split("{n}").length, target.split("{n}").length);
  }
  assert.ok(translate("80% range: ₹7,942 – ₹10,957").includes("₹7,942 – ₹10,957"));
  assert.equal(translate("K.K. Nagar valuation"), "K.K. Nagar மதிப்பீடு");
  assert.equal(translate("Unknown phrase"), "Unknown phrase");
});

import { readFileSync } from "node:fs";
test("every reviewed key and Tamil string has a corresponding table row and vice versa", () => {
  const review = readFileSync(new URL("../../../../docs/tamil-review.md", import.meta.url), "utf8");
  const actual = review.split(/\r?\n/).filter(line => line.startsWith("| ") && !line.startsWith("| English |"));
  assert.deepEqual(actual.sort(), rows.map(([en,ta]) => `| ${en} | ${ta} |`).sort());
});

import { matchesBuyScreening } from "../../buy/check.js";

const comparedPlot = { localityId: 1, localityName: "Simmakkal", landType: "residential", areaSqft: 1500 };
const screened = {
  cityId: "madurai", document_id: 2, review_status: "confirmed",
  checks: [{ status: "Matched" }], comparedInputs: comparedPlot,
};
const plotForm = { localityId: "1", landType: "residential", areaSqft: "1500" };

test("Buy Check requires the confirmed screening's city and current document", () => {
  for (const [id, city] of [[2,"test_city"],[2,null],[null,"madurai"],[3,"madurai"]]) {
    assert.equal(matchesBuyScreening(screened, plotForm, id, city), false);
  }
  for (const invalid of [null, {checks:[]}, {review_status:"pending"}, {review_status:"rejected"}, {comparedInputs:null}]) {
    assert.equal(matchesBuyScreening(invalid && {...screened, ...invalid}, plotForm, 2, "madurai"), false);
  }
});

test("Buy Check uses exact plot identity even within the screening area tolerance", () => {
  const matches = change => matchesBuyScreening(screened, {...plotForm,...change}, 2, "madurai");
  assert.equal(matches({areaSqft:"1500.00"}), true);
  for (const field of [
    {localityId:"2",localityName:"Simmakkal"}, {landType:"commercial"}, {areaSqft:"1501"},
    {areaSqft:"1500.0000001"}, {localityId:""}, {landType:""}, {areaSqft:""},
  ]) assert.equal(matches(field), false, JSON.stringify(field));
  assert.equal(matches({budget:"9000000"}), true);
});

import { mapSpot, pinError } from "../../explore/mapSpot.js";

test("map spots require both coordinates and distinguish coverage errors", () => {
  assert.deepEqual(mapSpot("0", "-1"), { lat: 0, lng: -1 });
  assert.equal(mapSpot("", "78.1"), null);
  assert.equal(mapSpot("9.9", "180.1"), null);
  assert.equal(mapSpot("bad", "78"), null);
  for (const code of ["out_of_area", "out_of_coverage"]) {
    assert.equal(pinError({ code }), "This point is outside valuation coverage.");
  }
});

import { addShortlisted, outdated, shortlistSnapshot } from "../../buy/shortlist.js";
test("shortlist saves only comparison values, limits entries and ages snapshots", () => {
  const row = shortlistSnapshot({ cityId: "madurai", estimate: 5000, savedAt: 100, name: "discard" });
  assert.equal(Object.hasOwn(row, "name"), false);
  assert.equal(outdated(row, 100), false);
  assert.equal(outdated(row, 100 + 30 * 86400000), true);
  let list = [];
  for (let i = 0; i < 8; i++) list = addShortlisted(list, row);
  assert.equal(list.length, 5);
});

import { startWalk, walkStep } from "../../plan/walk.js";
test("walk starts in a valid room and cannot cross the room wall", () => {
  const level = { rectangles:[{x:0,z:0,w:3,d:3}], floorRooms:[{}], walls:[{x:0,z:2.9,w:3,d:0.1}] };
  let point = startWalk([level]);
  assert.equal(point.z, 1.5);
  for (let i = 0; i < 20; i++) point = walkStep(level, point, "forward");
  assert.ok(point.z > 2 && point.z < 2.74);
  assert.ok(walkStep(level, point, "right").angle < 0);
  assert.equal(startWalk([{...level,floorRooms:[{hasIssue:true}]}]), null);
});

import { makeStarterLayout, starterNames } from "../../plan/starterLayouts.js";
test("starter layouts fit or fail without scaling rooms or overlapping them", () => {
  const spacious = { buildable_width_ft: 40, buildable_depth_ft: 30 };
  for (const name of starterNames) {
    const rooms = makeStarterLayout(name, spacious);
    assert.ok(rooms.length >= 4);
    assert.ok(rooms.every(room => room.floor === 1));
    for (const [i, a] of rooms.entries()) {
      for (const b of rooms.slice(i + 1)) {
        assert.ok(a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.depth <= b.y || b.y + b.depth <= a.y);
      }
    }
  }
  assert.equal(makeStarterLayout("3BHK",{buildable_width_ft:18,buildable_depth_ft:19}), null);
  assert.equal(makeStarterLayout("3BHK", {...spacious, traced_polygon:[{x:0,y:0},{x:2,y:0},{x:2,y:2},{x:0,y:2}]}), null);
  assert.equal(makeStarterLayout("toString", spacious), null);
});
test("reducing-balance EMI matches a hand-worked 12-month example", () => {
  const result = calculateLoan({ cost: 1200, downPayment: "0", downMode: "amount", yearlyRate: "12", years: "1", income: "600" });
  assert.ok(Math.abs(result.emi - 106.6185464) < 0.0001);
  assert.ok(Math.abs(result.totalInterest - 79.4225568) < 0.001);
  assert.ok(Math.abs(result.yearly[0].principal - 1200) < 0.001);
  assert.ok(Math.abs(result.yearly[0].interest - result.totalInterest) < 0.001);
  assert.ok(Math.abs(result.incomeShare - result.emi / 600 * 100) < 1e-9);
});

test("zero interest, full down payment and invalid values", () => {
  const zero = calculateLoan({ cost: 1200, downPayment: "25", downMode: "percent", yearlyRate: "0", years: "1" });
  assert.equal(zero.principal, 900);
  assert.equal(zero.emi, 75);
  assert.equal(zero.totalInterest, 0);
  assert.equal(zero.yearly[0].balance, 0);
  const paid = calculateLoan({ cost: 1200, downPayment: "1200", downMode: "amount", yearlyRate: "10", years: "2" });
  assert.equal(paid.emi, 0);
  assert.equal(paid.totalPaid, 0);
  assert.ok(calculateLoan({ cost: 1200, downPayment: "1201", downMode: "amount", yearlyRate: "10", years: "2" }).error);
  assert.ok(calculateLoan({ cost: 1200, downPayment: "0", downMode: "amount", yearlyRate: "", years: "2" }).error);
  assert.ok(calculateLoan({ cost: 1200, downPayment: "0", downMode: "amount", yearlyRate: "0", years: "0" }).error);
});
