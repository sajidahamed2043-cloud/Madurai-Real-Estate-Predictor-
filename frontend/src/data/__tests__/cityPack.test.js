import assert from "node:assert/strict";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { readFileSync } from "node:fs";
import { readCityPack } from "../../../cityPackPlugin.js";

test("frontend uses the shared validated loader and preserves locality order and fields", () => {
  const pack = readCityPack();
  assert.equal(pack.localities[0].name, "Simmakkal");
  assert.deepEqual(pack.localities[0], {
    name: "Simmakkal", latitude: 9.926, longitude: 78.1215, zone_type: "core",
  });
  assert.equal(pack.localities.at(-1).name, "Othakadai");
  assert.deepEqual(pack.map_center, [9.9252, 78.1198]);
  const golden = JSON.parse(readFileSync(new URL("../../../../tests/fixtures/city_pack/golden.json", import.meta.url), "utf8"));
  const rows = golden.find(item => item.label === "localities").body.localities;
  const expected = rows.map(row => ({
    name: row.locality_name, latitude: row.latitude, longitude: row.longitude, zone_type: row.zone_type,
  }));
  const byName = rows => [...rows].sort((a, b) => a.name.localeCompare(b.name));
  assert.deepEqual(byName(pack.localities), byName(expected));
});

test("the same frontend build adapter accepts a two-locality fixture", () => {
  const path = fileURLToPath(new URL("../../../../tests/fixtures/city_pack/tiny", import.meta.url));
  const pack = readCityPack(path);
  assert.deepEqual(pack.localities.map(row => row.name), ["Fixture North", "Fixture South"]);
  assert.deepEqual(pack.map_center, [11, 77]);
});
