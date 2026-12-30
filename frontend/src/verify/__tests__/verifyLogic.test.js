import assert from "node:assert/strict";
import test from "node:test";
import {
  applyConfirmedArea,
  applyConfirmedFields,
  classifyUploadError,
  convertAreaToSqft,
  countExtractedFields,
  formatUploadTimeLocal,
  hasExtractedFields,
  mapScreeningStatusLabel,
  validateUploadFile,
} from "../verifyLogic.js";

test("validateUploadFile catches missing, wrong type, empty, and too-large files", () => {
  assert.equal(validateUploadFile(null)?.kind, "empty");
  assert.equal(validateUploadFile({ name: "doc.exe", size: 100 })?.kind, "wrong_type");
  assert.equal(validateUploadFile({ name: "doc.png", size: 0 })?.kind, "empty");
  assert.equal(validateUploadFile({ name: "doc.pdf", size: 11 * 1024 * 1024 })?.kind, "too_large");
  assert.equal(validateUploadFile({ name: "sample_patta.png", size: 4096 }), null);
});

test("classifyUploadError distinguishes offline, ocr_unavailable, wrong_type, too_large, unreadable", () => {
  assert.equal(classifyUploadError({ kind: "offline" }).kind, "offline");
  assert.equal(classifyUploadError({ status: 503, message: "Tesseract not found" }).kind, "ocr_unavailable");
  assert.deepEqual(classifyUploadError({ status: 503, message: "Simulated API failure." }), {
    kind: "server",
    message: "Simulated API failure.",
  });
  assert.equal(classifyUploadError({ status: 413, message: "Payload too large" }).kind, "too_large");
  assert.equal(classifyUploadError({ status: 400, message: "Unsupported file type" }).kind, "wrong_type");
  assert.equal(classifyUploadError({ status: 400, message: "Image unreadable" }).kind, "unreadable");
});

test("hasExtractedFields and countExtractedFields count the 4 core structured fields", () => {
  assert.equal(hasExtractedFields({}), false);
  assert.deepEqual(countExtractedFields({}), { read: 0, total: 4 });
  assert.equal(hasExtractedFields({ survey_number: "123/4A" }), true);
  assert.deepEqual(
    countExtractedFields({
      locality_name: "Simmakkal",
      survey_number: "123/4A",
      extracted_area_value: 3.5,
      land_classification: "residential",
    }),
    { read: 4, total: 4 }
  );
});

test("area correction: OCR reads 35 cent, user corrects to 3.5 cent -> 1524.6 sq ft for autofill", () => {
  const ocrDoc = {
    id: 2,
    locality_name: "Simmakkal",
    extracted_area_value: 35,
    extracted_area_unit: "cent",
    land_classification: "residential",
  };
  assert.equal(convertAreaToSqft(35, "cent"), 15246);
  const corrected = applyConfirmedArea(ocrDoc, "3.5", "cent");
  assert.equal(corrected.extracted_area_value, 3.5);
  assert.equal(corrected.extracted_area_unit, "cent");
  assert.equal(convertAreaToSqft(corrected.extracted_area_value, corrected.extracted_area_unit), 1524.6);
});

test("applyConfirmedFields overrides OCR survey, locality, class, and area", () => {
  const ocrDoc = {
    id: 2,
    locality_id: 1,
    locality_name: "Simmakkal",
    survey_number: "123/44",
    extracted_area_value: 35,
    extracted_area_unit: "cent",
    land_classification: "agricultural",
  };
  const confirmed = applyConfirmedFields(ocrDoc, {
    localityId: "2",
    localityName: "Anna Nagar",
    surveyNumber: "123 / 4a",
    landClassification: "Residential",
    areaValue: "3.5",
    areaUnit: "cent",
  });
  assert.equal(confirmed.locality_id, 2);
  assert.equal(confirmed.locality_name, "Anna Nagar");
  assert.equal(confirmed.survey_number, "123/4A");
  assert.equal(confirmed.land_classification, "residential");
  assert.equal(confirmed.extracted_area_value, 3.5);
  assert.equal(convertAreaToSqft(confirmed.extracted_area_value, confirmed.extracted_area_unit), 1524.6);
});

test("formatUploadTimeLocal parses naive UTC server timestamps identically to explicit Z", () => {
  const opts = { timeZone: "Asia/Kolkata", hour12: false };
  const naive = formatUploadTimeLocal("2026-12-23T10:30:00", opts);
  const explicitZ = formatUploadTimeLocal("2026-12-23T10:30:00Z", opts);
  assert.equal(naive, explicitZ);
  assert.ok(naive.includes("16:00"), `Expected IST 16:00 for 10:30 UTC, got: ${naive}`);
  assert.equal(formatUploadTimeLocal(""), "");
});

test("mapScreeningStatusLabel keeps missing/unknown checks as Not checked, never passed", () => {
  assert.equal(mapScreeningStatusLabel("Matched"), "Matched");
  assert.equal(mapScreeningStatusLabel("Needs attention"), "Needs attention");
  assert.equal(mapScreeningStatusLabel("Cannot verify"), "Not checked");
  assert.equal(mapScreeningStatusLabel(undefined), "Not checked");
});
