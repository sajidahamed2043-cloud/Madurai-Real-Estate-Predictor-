import assert from "node:assert/strict";
import test from "node:test";
import {
  computePriceBands,
  filterAndSortLocalities,
  formatProjectSourceLabel,
  formatProjectStatusText,
  getPriceBand,
  partitionLocalitiesByCoords,
  resolveSafeOrigin,
} from "../exploreLogic.js";

const SAMPLE_LOCS = [
  { locality_id: 1, locality_name: "Simmakkal", latitude: 9.926, longitude: 78.1215, avg_price_per_sqft: 11857.78, provenance: { origin: "synthetic" } },
  { locality_id: 2, locality_name: "Goripalayam", latitude: 9.932, longitude: 78.128, avg_price_per_sqft: 8200, provenance: { origin: "synthetic" } },
  { locality_id: 3, locality_name: "Alagar Kovil", latitude: 10.02, longitude: 78.21, avg_price_per_sqft: 1410.38, provenance: { origin: "synthetic" } },
  { locality_id: 4, locality_name: "Missing Coords Area", latitude: null, longitude: null, avg_price_per_sqft: 4500 },
];

test("computePriceBands builds 4 ascending forest-to-terracotta bands from backend prices", () => {
  const bands = computePriceBands(SAMPLE_LOCS);
  assert.equal(bands.length, 4);
  assert.ok(bands[0].min <= 1410.38);
  assert.ok(bands[3].max >= 11857.78);
  assert.equal(getPriceBand(1410.38, bands).id, 0);
  assert.equal(getPriceBand(11857.78, bands).id, 3);
  assert.equal(getPriceBand(null, bands), null);
  assert.deepEqual(computePriceBands([]), []);
});

test("partitionLocalitiesByCoords separates localities without coordinates", () => {
  const { withCoords, withoutCoords } = partitionLocalitiesByCoords(SAMPLE_LOCS);
  assert.equal(withCoords.length, 3);
  assert.equal(withoutCoords.length, 1);
  assert.equal(withoutCoords[0].locality_name, "Missing Coords Area");
});

test("filterAndSortLocalities supports search, price-band filter, and name/price sorting", () => {
  const bands = computePriceBands(SAMPLE_LOCS);

  const byName = filterAndSortLocalities(SAMPLE_LOCS, { sortBy: "name_asc", bands });
  assert.equal(byName[0].locality_name, "Alagar Kovil");
  assert.equal(byName[3].locality_name, "Simmakkal");

  const search = filterAndSortLocalities(SAMPLE_LOCS, { query: "gori", bands });
  assert.equal(search.length, 1);
  assert.equal(search[0].locality_name, "Goripalayam");

  const highBand = filterAndSortLocalities(SAMPLE_LOCS, { bandId: 3, bands });
  assert.equal(highBand.length, 1);
  assert.equal(highBand[0].locality_name, "Simmakkal");

  const priceAsc = filterAndSortLocalities(SAMPLE_LOCS, { sortBy: "price_asc", bands });
  assert.equal(priceAsc[0].locality_name, "Alagar Kovil");
});

test("formatProjectSourceLabel: official true AND verified true -> Official source", () => {
  assert.equal(
    formatProjectSourceLabel({
      provenance: {
        source_url: "https://madurai.nic.in/notice/1",
        source_is_official: true,
        verified: true,
      },
    }),
    "Official source"
  );
});

test("reviewer approval does not independently verify a submitted government-domain link", () => {
  assert.equal(
    formatProjectSourceLabel({
      provenance: {
        origin: "unverified",
        source_url: "https://fictional-demo-city.gov.in/test-only-road",
        source_is_official: true,
        verified: true,
      },
    }),
    "Submitted source link (not independently verified)"
  );
});

test("formatProjectSourceLabel: official true AND verified false -> official site, not yet confirmed", () => {
  assert.equal(
    formatProjectSourceLabel({
      provenance: {
        source_url: "https://tnreginet.gov.in/portal/",
        source_is_official: true,
        verified: false,
      },
    }),
    "Source: tnreginet.gov.in — official site, not yet confirmed"
  );
});

test("formatProjectSourceLabel: official false AND verified true -> news report, not an official source", () => {
  assert.equal(
    formatProjectSourceLabel({
      provenance: {
        source_url: "https://newstodaynet.com/2026/07/27/centre-rejects-metro/",
        source_is_official: false,
        verified: true,
      },
    }),
    "Source: newstodaynet.com — news report, not an official source"
  );
});

test("formatProjectSourceLabel: official false AND verified false -> not yet confirmed", () => {
  assert.equal(
    formatProjectSourceLabel({
      provenance: {
        source_url: "https://example.com/item",
        source_is_official: false,
        verified: false,
      },
    }),
    "Source: example.com — not yet confirmed"
  );
});

test("formatProjectSourceLabel: missing provenance -> Source not recorded", () => {
  assert.equal(formatProjectSourceLabel({}), "Source not recorded");
  assert.equal(formatProjectSourceLabel({ provenance: null, source_url: "https://example.com" }), "Source not recorded");
});

test("resolveSafeOrigin defaults missing provenance to unverified and formats statuses in words", () => {
  assert.equal(resolveSafeOrigin({ provenance: { origin: "synthetic" } }), "synthetic");
  assert.equal(resolveSafeOrigin({}), "unverified");
  assert.equal(resolveSafeOrigin({ provenance: { origin: "bogus" } }), "unverified");
  assert.equal(formatProjectStatusText("on_hold"), "On hold");
  assert.equal(formatProjectStatusText("proposed"), "Proposed");
  assert.equal(formatProjectStatusText("under_construction"), "Under construction");
});
