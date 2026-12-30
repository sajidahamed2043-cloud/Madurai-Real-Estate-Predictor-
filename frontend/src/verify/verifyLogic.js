/**
 * Pure validation, error-classification, area-conversion, and copy helpers for the
 * Phase 7b Verify screen (Documents, Screening Checklist, and Printable Report). No React/JSX.
 */

export const ALLOWED_UPLOAD_EXTENSIONS = Object.freeze([
  ".png",
  ".jpg",
  ".jpeg",
  ".tif",
  ".tiff",
  ".bmp",
  ".webp",
  ".gif",
  ".pdf",
]);

export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024; // 10 MB

export const AREA_UNIT_TO_SQFT = Object.freeze({
  sqft: 1,
  sqm: 10.7639,
  acre: 43560,
  cent: 435.6,
  ground: 2400,
});

export const KNOWN_LAND_CLASSIFICATIONS = Object.freeze([
  "residential",
  "commercial",
  "agricultural",
  "industrial",
  "unknown",
]);

/**
 * Format a server upload timestamp in the user's local timezone.
 * Treats naive ISO strings (no trailing Z or +/-offset) as UTC.
 */
export function formatUploadTimeLocal(timestamp, options = undefined) {
  if (!timestamp) return "";
  let raw = String(timestamp).trim();
  if (/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/.test(raw) && !/(Z|[+-]\d{2}:\d{2})$/i.test(raw)) {
    raw = raw.replace(" ", "T") + "Z";
  }
  const date = new Date(raw);
  if (Number.isNaN(date.getTime())) return String(timestamp);
  return date.toLocaleString(undefined, options);
}

/**
 * Apply all four user-confirmed fields onto the document object so downstream screening,
 * Valuate autofill, and report views use confirmed values only.
 */
export function applyConfirmedFields(doc, fields = {}) {
  if (!doc || typeof doc !== "object") return null;
  const next = { ...doc };
  if (fields.localityId != null && String(fields.localityId).trim() !== "") {
    next.locality_id = Number(fields.localityId);
  }
  if (fields.localityName != null && String(fields.localityName).trim() !== "") {
    next.locality_name = String(fields.localityName).trim();
  }
  if (fields.surveyNumber != null && String(fields.surveyNumber).trim() !== "") {
    next.survey_number = String(fields.surveyNumber).replace(/\s*\/\s*/g, "/").trim().toUpperCase();
  }
  if (fields.landClassification != null && String(fields.landClassification).trim() !== "") {
    next.land_classification = String(fields.landClassification).trim().toLowerCase();
  }
  return applyConfirmedArea(next, fields.areaValue, fields.areaUnit);
}

export const VERIFY_MACHINE_READ_NOTE =
  "Machine-read (English only). Check every field against your document before confirming.";

export const VERIFY_NO_FIELDS_FOUND_NOTE =
  "No fields could be read from this file. Check image clarity or enter fields manually before confirming.";

export const AREA_DECIMAL_WARNING_NOTE =
  "OCR can drop a decimal point. Compare with your document.";

export const SCREENING_AID_NOTICE =
  "Screening aid only — compares extracted text with your inputs. It is not legal verification or proof of title.";

export function getFileExtension(filename) {
  const s = String(filename || "");
  const idx = s.lastIndexOf(".");
  return idx >= 0 ? s.slice(idx).toLowerCase() : "";
}

/**
 * Client-side file validation returning `null` when valid, or `{ kind, message }`.
 */
export function validateUploadFile(file) {
  if (!file) {
    return {
      kind: "empty",
      message: "Choose an image or PDF patta/chitta sample file to upload.",
    };
  }
  const ext = getFileExtension(file.name);
  if (!ALLOWED_UPLOAD_EXTENSIONS.includes(ext)) {
    return {
      kind: "wrong_type",
      message: `Unsupported file type (${ext || "unknown"}). Upload PNG, JPG, TIFF, BMP, WEBP, GIF, or PDF.`,
    };
  }
  if (file.size === 0) {
    return {
      kind: "empty",
      message: "The selected file is empty (0 bytes).",
    };
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    const mb = (file.size / (1024 * 1024)).toFixed(1);
    return {
      kind: "too_large",
      message: `File is too large (${mb} MB). Maximum size is 10 MB.`,
    };
  }
  return null;
}

/**
 * Map API/network upload errors to plain user-safe messages for every upload error state.
 */
export function classifyUploadError(err) {
  const status = Number(err?.status || 0);
  const rawMsg = String(err?.message || "").toLowerCase();
  if (err?.kind === "offline") {
    return {
      kind: "offline",
      message: "Cannot upload while the backend is offline.",
    };
  }
  if (
    rawMsg.includes("tesseract") ||
    rawMsg.includes("pymupdf") ||
    rawMsg.includes("pdf support is unavailable") ||
    rawMsg.includes("ocr reader is unavailable")
  ) {
    return {
      kind: "ocr_unavailable",
      message: "OCR reader is unavailable on this machine (Tesseract or PDF support is missing).",
    };
  }
  if (status === 413 || rawMsg.includes("too large")) {
    return {
      kind: "too_large",
      message: "File is too large. Maximum supported upload size is 10 MB.",
    };
  }
  if (rawMsg.includes("unsupported") || rawMsg.includes("extension")) {
    return {
      kind: "wrong_type",
      message: "Unsupported file type. Upload a clear image or PDF file.",
    };
  }
  if (status === 400 || rawMsg.includes("unreadable") || rawMsg.includes("corrupt")) {
    return {
      kind: "unreadable",
      message: "Could not read this file. Try a clearer image or a different scan.",
    };
  }
  return {
    kind: "server",
    message: err?.message || "Upload failed. Please try again.",
  };
}

/**
 * Count how many of the 4 core structured fields were read.
 */
export function countExtractedFields(doc) {
  if (!doc || typeof doc !== "object") return { read: 0, total: 4 };
  let read = 0;
  if (doc.locality_name && String(doc.locality_name).trim()) read += 1;
  if (doc.survey_number && String(doc.survey_number).trim()) read += 1;
  if (doc.extracted_area_value != null) read += 1;
  if (doc.land_classification && String(doc.land_classification).trim()) read += 1;
  return { read, total: 4 };
}

/**
 * Returns false when OCR found none of the core structured fields.
 */
export function hasExtractedFields(doc) {
  return countExtractedFields(doc).read > 0;
}

/**
 * Convert an editable area value + unit to sq ft (returns null if invalid/empty).
 */
export function convertAreaToSqft(value, unit) {
  const num = Number(value);
  const factor = AREA_UNIT_TO_SQFT[String(unit || "").toLowerCase()];
  if (!Number.isFinite(num) || num <= 0 || !factor) return null;
  return Math.round(num * factor * 100) / 100;
}

/**
 * Build the confirmed document object sent to review & Valuate autofill so the user's
 * corrected area (not the raw OCR value) is always what downstream features receive.
 */
export function applyConfirmedArea(doc, areaValue, areaUnit) {
  if (!doc || typeof doc !== "object") return null;
  const num = Number(areaValue);
  if (Number.isFinite(num) && num > 0 && AREA_UNIT_TO_SQFT[String(areaUnit || "").toLowerCase()]) {
    return {
      ...doc,
      extracted_area_value: num,
      extracted_area_unit: String(areaUnit).toLowerCase(),
    };
  }
  return { ...doc };
}

/**
 * Map screening check status: missing/cannot-verify items stay "Not checked" (never passed).
 */
export function mapScreeningStatusLabel(status) {
  if (status === "Matched") return "Matched";
  if (status === "Needs attention") return "Needs attention";
  return "Not checked";
}
