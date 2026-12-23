/**
 * Pure validation, error-classification, and copy helpers for the Phase 7b Verify screen
 * (Documents, Screening Checklist, and Printable Report). No React/JSX.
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

export const VERIFY_MACHINE_READ_NOTE =
  "Machine-read (English only). Check every field against your document before confirming.";

export const VERIFY_NO_FIELDS_FOUND_NOTE =
  "No fields could be read from this file. Check image clarity or enter fields manually before confirming.";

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
  if (status === 503 || rawMsg.includes("tesseract") || rawMsg.includes("pymupdf") || rawMsg.includes("ocr")) {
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
 * Returns false when OCR found none of the core structured fields.
 */
export function hasExtractedFields(doc) {
  if (!doc || typeof doc !== "object") return false;
  return Boolean(
    (doc.locality_name && String(doc.locality_name).trim()) ||
      (doc.survey_number && String(doc.survey_number).trim()) ||
      doc.extracted_area_value != null ||
      (doc.land_classification && String(doc.land_classification).trim())
  );
}

/**
 * Map screening check status: missing/cannot-verify items stay "Not checked" (never passed).
 */
export function mapScreeningStatusLabel(status) {
  if (status === "Matched") return "Matched";
  if (status === "Needs attention") return "Needs attention";
  return "Not checked";
}
