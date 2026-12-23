import assert from "node:assert/strict";
import test from "node:test";
import {
  MAX_UPLOAD_BYTES,
  classifyUploadError,
  hasExtractedFields,
  mapScreeningStatusLabel,
  validateUploadFile,
} from "../verifyLogic.js";

test("validateUploadFile catches missing, wrong type, empty, and too-large files", () => {
  assert.equal(validateUploadFile(null).kind, "empty");
  assert.equal(validateUploadFile({ name: "doc.exe", size: 100 }).kind, "wrong_type");
  assert.equal(validateUploadFile({ name: "scan.png", size: 0 }).kind, "empty");
  assert.equal(validateUploadFile({ name: "big.pdf", size: MAX_UPLOAD_BYTES + 1 }).kind, "too_large");
  assert.equal(validateUploadFile({ name: "sample_patta.png", size: 2048 }), null);
});

test("classifyUploadError distinguishes offline, ocr_unavailable, wrong_type, too_large, unreadable", () => {
  assert.equal(classifyUploadError({ kind: "offline" }).kind, "offline");
  assert.equal(classifyUploadError({ status: 503, message: "Tesseract OCR unavailable" }).kind, "ocr_unavailable");
  assert.equal(classifyUploadError({ status: 413, message: "File too large" }).kind, "too_large");
  assert.equal(classifyUploadError({ status: 400, message: "Unsupported file extension" }).kind, "wrong_type");
  assert.equal(classifyUploadError({ status: 400, message: "Corrupt image bytes" }).kind, "unreadable");
});

test("hasExtractedFields flags documents with no readable structured fields", () => {
  assert.equal(hasExtractedFields({}), false);
  assert.equal(hasExtractedFields({ locality_name: null, survey_number: "", extracted_area_value: null }), false);
  assert.equal(hasExtractedFields({ locality_name: "Simmakkal" }), true);
  assert.equal(hasExtractedFields({ survey_number: "123/4A" }), true);
});

test("mapScreeningStatusLabel keeps missing/unknown checks as Not checked, never passed", () => {
  assert.equal(mapScreeningStatusLabel("Matched"), "Matched");
  assert.equal(mapScreeningStatusLabel("Needs attention"), "Needs attention");
  assert.equal(mapScreeningStatusLabel("Cannot verify"), "Not checked");
  assert.equal(mapScreeningStatusLabel(undefined), "Not checked");
  assert.equal(mapScreeningStatusLabel(null), "Not checked");
});
