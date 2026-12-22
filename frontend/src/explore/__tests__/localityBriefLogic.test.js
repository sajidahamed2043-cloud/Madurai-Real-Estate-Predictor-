import assert from "node:assert/strict";
import test from "node:test";
import {
  BRIEF_INFRA_DRIVER_CAPTION_DEFAULT,
  BRIEF_INFRA_DRIVER_CAPTION_SYNTHETIC,
  FORBIDDEN_BRIEF_WORDS,
  adaptLocalityBrief,
  formatDriverSentence,
  formatOrdinal,
  formatVsMedianSentence,
  getInfraDriverCaption,
} from "../localityBriefLogic.js";

const FIXTURES = [
  {
    locality: { id: 1, name: "Simmakkal", centroid: { lat: 9.926, lng: 78.1215 } },
    price: {
      per_sqft: 11858,
      basis: "Average of model training parcels",
      parcel_count: 333,
      rank: { position: 1, of: 18 },
      vs_city_median_pct: 52.4,
      provenance: { origin: "synthetic", training_data_origin: "synthetic" },
    },
    drivers: {
      method: "Mean model contribution over a sample of up to 100 parcels in this locality; the model has no locality input",
      base_value_per_sqft: 6800,
      sample_size: 100,
      items: [
        { group: "location_and_landmarks", label: "Location & landmarks", mean_contribution_per_sqft: 4120, direction: "raises" },
        { group: "land_type_and_zone", label: "Land type & zone", mean_contribution_per_sqft: 820, direction: "raises" },
        { group: "area_and_road", label: "Area & road width", mean_contribution_per_sqft: -120, direction: "lowers" },
        { group: "infrastructure_projects", label: "Infrastructure projects", mean_contribution_per_sqft: 18, direction: "neutral" },
      ],
      provenance: { origin: "synthetic", training_data_origin: "synthetic" },
    },
    infrastructure: {
      projects: [],
      counts_by_status: {},
      note: "Linked projects are shown as evidence. They are not claimed to change the price.",
    },
    guideline: {
      available: false,
      value_per_sqft: null,
      note: "No guideline value on file for this locality",
    },
    landmarks: [
      { category: "city_centre", name: "Meenakshi Amman Temple", distance_km: 0.4, disclaimer: "Reference landmark, not verified against a real place." },
    ],
    trend: {
      available: false,
      reason: "No dated price history in the data, so no trend is shown.",
    },
    data_gaps: [
      "Prices are synthetic training-parcel averages",
      "No guideline value on file",
      "No hand-noted asking prices",
      "No dated price history",
      "Landmarks are reference points, not verified places",
      "No linked infrastructure projects on file",
    ],
  },
  {
    locality: { id: 18, name: "Othakadai", centroid: { lat: 9.957, lng: 78.1875 } },
    price: {
      per_sqft: 1410,
      basis: "Average of model training parcels",
      parcel_count: 333,
      rank: { position: 18, of: 18 },
      vs_city_median_pct: -81.9,
      provenance: null, // missing provenance must resolve safely to unverified
    },
    drivers: {
      base_value_per_sqft: 6800,
      sample_size: 100,
      items: [],
      provenance: null,
    },
    infrastructure: {
      projects: [
        {
          id: "notice-9",
          name: "Madurai Metro Rail Phase 1",
          status: "on_hold",
          announced_date: "2026-07-27",
          source_host: "newstodaynet.com",
          provenance: {
            source_is_official: false,
            verified: true,
            source_url: "https://newstodaynet.com/2026/07/27/example/",
          },
        },
      ],
      counts_by_status: { on_hold: 1 },
      note: "Linked projects are shown as evidence. They are not claimed to change the price.",
    },
    guideline: {
      available: true,
      value_per_sqft: 1200.5,
      note: "Guideline value on file",
    },
    landmarks: [],
    trend: {
      available: false,
      reason: "No dated price history in the data, so no trend is shown.",
    },
    data_gaps: ["No hand-noted asking prices", "No dated price history"],
  },
];

function collectStrings(obj, out = []) {
  if (typeof obj === "string") {
    out.push(obj);
  } else if (Array.isArray(obj)) {
    obj.forEach((v) => collectStrings(v, out));
  } else if (obj && typeof obj === "object") {
    Object.values(obj).forEach((v) => collectStrings(v, out));
  }
  return out;
}

test("wording guard: no forbidden predictive or promotional words outside fixed trend sentence", () => {
  for (const fx of FIXTURES) {
    const adapted = adaptLocalityBrief(fx);
    const { trendReasonText, ...rest } = adapted;
    assert.equal(trendReasonText, "No dated price history in the data, so no trend is shown.");

    const allText = collectStrings(rest).join(" ").toLowerCase();
    for (const term of FORBIDDEN_BRIEF_WORDS) {
      assert.equal(
        allText.includes(term),
        false,
        `Forbidden word "${term}" found in brief text: ${allText}`
      );
    }
  }
});

test("formatOrdinal covers 1st, 2nd, 3rd, 11th, 12th, 13th, and 21st", () => {
  assert.equal(formatOrdinal(1), "1st");
  assert.equal(formatOrdinal(2), "2nd");
  assert.equal(formatOrdinal(3), "3rd");
  assert.equal(formatOrdinal(11), "11th");
  assert.equal(formatOrdinal(12), "12th");
  assert.equal(formatOrdinal(13), "13th");
  assert.equal(formatOrdinal(21), "21st");
});

test("formatVsMedianSentence handles above, below, and equal", () => {
  assert.equal(formatVsMedianSentence(12.4), "12.4% above the city median");
  assert.equal(formatVsMedianSentence(-8.7), "8.7% below the city median");
  assert.equal(formatVsMedianSentence(0), "Equal to the city median");
});

test("adaptLocalityBrief handles neutral driver, missing guideline, empty projects, and missing provenance", () => {
  const sim = adaptLocalityBrief(FIXTURES[0]);
  assert.equal(sim.rankText, "1st of 18 localities");
  assert.equal(sim.vsMedianText, "52.4% above the city median");
  assert.equal(sim.guidelineAvailable, false);
  assert.equal(sim.guidelineText, "No guideline value on file for this locality");
  assert.equal(sim.projects.length, 0);
  assert.equal(sim.emptyProjectsText, "No linked infrastructure projects on file for this locality.");
  assert.match(
    formatDriverSentence(FIXTURES[0].drivers.items[3]),
    /near neutral/i
  );
  assert.match(
    formatDriverSentence(FIXTURES[0].drivers.items[0]),
    /adds \+₹4,120 \/ sq ft/
  );
  assert.match(
    formatDriverSentence(FIXTURES[0].drivers.items[2]),
    /subtracts -₹120 \/ sq ft/
  );

  const oth = adaptLocalityBrief(FIXTURES[1]);
  assert.equal(oth.priceOrigin, "unverified");
  assert.equal(oth.driversOrigin, "unverified");
  assert.equal(oth.guidelineAvailable, true);
  assert.equal(oth.projects[0].sourceLabel, "Source: newstodaynet.com — news report, not an official source");
});

test("infrastructure driver caption distinguishes synthetic vs non-synthetic origin and stays wording-safe", () => {
  assert.equal(getInfraDriverCaption("synthetic"), BRIEF_INFRA_DRIVER_CAPTION_SYNTHETIC);
  assert.equal(getInfraDriverCaption("real"), BRIEF_INFRA_DRIVER_CAPTION_DEFAULT);
  assert.equal(getInfraDriverCaption("unverified"), BRIEF_INFRA_DRIVER_CAPTION_DEFAULT);

  const sim = adaptLocalityBrief(FIXTURES[0]);
  const infraDriver = sim.driverItems.find((d) => d.group === "infrastructure_projects");
  const otherDriver = sim.driverItems.find((d) => d.group === "area_and_road");
  assert.equal(infraDriver.caption, BRIEF_INFRA_DRIVER_CAPTION_SYNTHETIC);
  assert.equal(otherDriver.caption, null);

  for (const caption of [BRIEF_INFRA_DRIVER_CAPTION_SYNTHETIC, BRIEF_INFRA_DRIVER_CAPTION_DEFAULT]) {
    const lower = caption.toLowerCase();
    for (const term of FORBIDDEN_BRIEF_WORDS) {
      assert.equal(lower.includes(term), false, `Forbidden word "${term}" in caption: ${caption}`);
    }
  }
});
