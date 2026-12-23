import React, { useEffect, useState } from "react";
import {
  fetchDocumentWithClient,
  reviewDocumentWithClient,
  uploadDocumentWithClient,
} from "../api/httpClient";
import {
  ALLOWED_UPLOAD_EXTENSIONS,
  AREA_DECIMAL_WARNING_NOTE,
  AREA_UNIT_TO_SQFT,
  VERIFY_MACHINE_READ_NOTE,
  VERIFY_NO_FIELDS_FOUND_NOTE,
  applyConfirmedArea,
  classifyUploadError,
  convertAreaToSqft,
  countExtractedFields,
  hasExtractedFields,
  validateUploadFile,
} from "../verify/verifyLogic";
import EvidenceBadge from "./EvidenceBadge";
import { ErrorState, LoadingState, OfflineState } from "./RequestStates";
import ScreeningChecklist from "./ScreeningChecklist";

const CLASSIFICATION_OPTIONS = [
  { value: "", label: "— Not specified —" },
  { value: "residential", label: "residential" },
  { value: "commercial", label: "commercial" },
  { value: "agricultural", label: "agricultural" },
  { value: "industrial", label: "industrial" },
];

const AREA_UNIT_OPTIONS = Object.keys(AREA_UNIT_TO_SQFT);

export default function DocumentsPanel({
  localities = [],
  onShowLocalityOnMap = null,
  onDocumentConfirmed = null,
  valuationInputs = null,
  onScreeningResult = null,
}) {
  const [selectedFile, setSelectedFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [fileError, setFileError] = useState("");

  // Optional user-entered comparison fields
  const [userLocality, setUserLocality] = useState("");
  const [userSurveyNumber, setUserSurveyNumber] = useState("");
  const [userArea, setUserArea] = useState("");
  const [userClassification, setUserClassification] = useState("");

  // Upload & extraction state
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState(null);
  const [doc, setDoc] = useState(null);

  // Area verification & confirmation state
  const [editAreaValue, setEditAreaValue] = useState("");
  const [editAreaUnit, setEditAreaUnit] = useState("cent");
  const [areaChecked, setAreaChecked] = useState(false);

  // Review state
  const [reviewing, setReviewing] = useState(false);
  const [reviewError, setReviewError] = useState(null);
  const [reviewNotice, setReviewNotice] = useState("");

  // Create and revoke browser-local object URL preview (never uploaded separately or stored)
  useEffect(() => {
    if (!selectedFile) {
      setPreviewUrl("");
      return undefined;
    }
    const url = URL.createObjectURL(selectedFile);
    setPreviewUrl(url);
    return () => {
      URL.revokeObjectURL(url);
    };
  }, [selectedFile]);

  function handleFileChange(e) {
    const file = e.target.files?.[0] || null;
    setUploadError(null);
    setReviewError(null);
    setReviewNotice("");
    if (!file) {
      setSelectedFile(null);
      setFileError("");
      return;
    }
    const validationErr = validateUploadFile(file);
    if (validationErr) {
      setSelectedFile(null);
      setFileError(validationErr.message);
    } else {
      setSelectedFile(file);
      setFileError("");
    }
  }

  async function runUpload(file) {
    setUploading(true);
    setFileError("");
    setUploadError(null);
    setReviewError(null);
    setReviewNotice("");
    setAreaChecked(false);

    try {
      const response = await uploadDocumentWithClient(file, {
        user_locality: userLocality,
        user_survey_number: userSurveyNumber,
        user_area: userArea,
        user_classification: userClassification,
      });
      setDoc(response);
      setEditAreaValue(
        response?.extracted_area_value != null ? String(response.extracted_area_value) : ""
      );
      setEditAreaUnit(response?.extracted_area_unit || "cent");
    } catch (err) {
      setDoc(null);
      const classified = classifyUploadError(err);
      setUploadError({
        ...err,
        kind: classified.kind,
        userMessage: classified.message,
      });
    } finally {
      setUploading(false);
    }
  }

  async function handleUploadSubmit(e) {
    e.preventDefault();
    const validationErr = validateUploadFile(selectedFile);
    if (validationErr) {
      setFileError(validationErr.message);
      return;
    }
    await runUpload(selectedFile);
  }

  async function handleReview(action) {
    if (!doc || doc.review_status !== "pending") {
      return;
    }
    if (action === "confirm" && !areaChecked) {
      setReviewError({
        userMessage: "Tick the area confirmation box after checking it against your document.",
      });
      return;
    }
    setReviewing(true);
    setReviewError(null);
    setReviewNotice("");

    const previousWarnings = doc.validation_warnings || [];
    const reviewOptions = {};
    if (action === "confirm") {
      const parsedVal = Number(editAreaValue);
      if (Number.isFinite(parsedVal) && parsedVal > 0) {
        reviewOptions.confirmed_area_value = parsedVal;
        reviewOptions.confirmed_area_unit = editAreaUnit;
      }
    }

    try {
      const updated = await reviewDocumentWithClient(doc.id, action, reviewOptions);
      const withArea =
        action === "confirm"
          ? applyConfirmedArea(updated, editAreaValue, editAreaUnit)
          : updated;
      const merged = {
        ...withArea,
        validation_warnings: previousWarnings,
      };
      setDoc(merged);
      if (updated.review_status === "confirmed" && onDocumentConfirmed) {
        onDocumentConfirmed(merged);
      }
      setReviewNotice(
        action === "confirm"
          ? `Document #${updated.id} confirmed by user review (input consistency only — not official government verification).`
          : `Document #${updated.id} marked as rejected.`
      );
    } catch (err) {
      if (err?.status === 409) {
        setReviewNotice(
          err.detail || err.message || "This document has already been reviewed."
        );
        try {
          const refreshed = await fetchDocumentWithClient(doc.id);
          setDoc({
            ...refreshed,
            validation_warnings: previousWarnings,
          });
        } catch {
          // Keep current state if follow-up refresh fails
        }
      } else {
        setReviewError(err || { userMessage: "Failed to submit document review." });
      }
    } finally {
      setReviewing(false);
    }
  }

  const fieldCounts = countExtractedFields(doc);
  const convertedSqft = convertAreaToSqft(editAreaValue, editAreaUnit);
  const isPdf = Boolean(selectedFile && String(selectedFile.name || "").toLowerCase().endsWith(".pdf"));
  const isPending = doc?.review_status === "pending";
  const canConfirm = Boolean(isPending && !reviewing && areaChecked);
  const canShowOnMap = Boolean(doc && doc.locality_id != null && onShowLocalityOnMap);

  return (
    <section className="panel-card">
      <div className="panel-header">
        <h2>Patta / Chitta Document Extraction</h2>
        <span className="demo-chip">English-only OCR · Input consistency only</span>
      </div>

      <p className="muted-note">
        Upload a scanned patta/chitta image or PDF (first page rasterized server-side). Rule-based
        extraction checks input consistency only and does <strong>not</strong> verify document
        authenticity or legal title against Tamil Nadu government registries.
      </p>

      <div className="privacy-banner" role="note">
        Privacy: Raw OCR text and owner names are never stored or returned. Text is processed in
        memory only to extract structured plot fields, then discarded.
      </div>

      <form onSubmit={handleUploadSubmit} className="panel-form">
        <div className="doc-upload-box">
          <label className="form-field">
            <span>Patta / Chitta File (Image or PDF, max 10 MB)</span>
            <input
              type="file"
              accept={ALLOWED_UPLOAD_EXTENSIONS.join(",")}
              onChange={handleFileChange}
              className="file-input"
            />
          </label>
          {selectedFile && (
            <p className="muted-note" style={{ marginTop: "0.35rem", marginBottom: 0 }}>
              Selected: <strong>{selectedFile.name}</strong> (
              {(selectedFile.size / 1024).toFixed(1)} KB)
            </p>
          )}
        </div>

        {fileError && (
          <div className="alert-error" role="alert">
            {fileError}
          </div>
        )}

        <fieldset className="doc-compare-fieldset">
          <legend className="doc-compare-legend">Compare with what I entered (optional)</legend>
          <div className="form-grid">
            <label className="form-field">
              <span>Locality</span>
              <select
                value={userLocality}
                onChange={(e) => setUserLocality(e.target.value)}
              >
                <option value="">— None —</option>
                {localities.map((loc) => (
                  <option key={loc.locality_id} value={loc.locality_name}>
                    {loc.locality_name}
                  </option>
                ))}
              </select>
            </label>

            <label className="form-field">
              <span>Survey Number</span>
              <input
                type="text"
                placeholder="e.g. 123/4A"
                value={userSurveyNumber}
                onChange={(e) => setUserSurveyNumber(e.target.value)}
              />
            </label>

            <label className="form-field">
              <span>Area</span>
              <input
                type="text"
                placeholder="e.g. 2400 sqft or 3.5 cents"
                value={userArea}
                onChange={(e) => setUserArea(e.target.value)}
              />
            </label>

            <label className="form-field">
              <span>Land Classification</span>
              <select
                value={userClassification}
                onChange={(e) => setUserClassification(e.target.value)}
              >
                {CLASSIFICATION_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </fieldset>

        <div className="form-actions">
          <button
            type="submit"
            className="btn-primary"
            disabled={uploading || !selectedFile}
          >
            {uploading ? "Extracting via OCR..." : "Upload & Extract"}
          </button>
        </div>
      </form>

      {uploading && (
        <div style={{ marginTop: "0.75rem" }}>
          <LoadingState label="Reading document with OCR (English only)…" compact />
        </div>
      )}

      {uploadError && (
        <div style={{ marginTop: "0.75rem" }}>
          {uploadError.kind === "offline" ? (
            <OfflineState
              message={uploadError.userMessage}
              note="Start or reconnect the backend server and retry the upload."
              onRetry={selectedFile ? () => runUpload(selectedFile) : null}
            />
          ) : (
            <ErrorState
              error={uploadError}
              fallbackMessage="Upload failed. Please try again."
              onRetry={selectedFile ? () => runUpload(selectedFile) : null}
            />
          )}
        </div>
      )}

      {doc && (
        <div className="result-box">
          <div className="doc-result-header">
            <div>
              <div className="evidence-inline-row">
                <h3 className="subsection-title" style={{ margin: 0 }}>
                  Extracted Fields (Document #{doc.id})
                </h3>
                <EvidenceBadge
                  kind={doc.review_status === "confirmed" ? "doc_confirmed" : "doc_unverified"}
                  date={doc.upload_timestamp ? String(doc.upload_timestamp).slice(0, 10) : ""}
                />
              </div>
              <p className="muted-note" style={{ margin: "0.2rem 0 0" }}>
                {fieldCounts.read} of {fieldCounts.total} fields read · Uploaded{" "}
                {new Date(doc.upload_timestamp).toLocaleString()}
              </p>
            </div>
            <span className={`review-status-badge review-${doc.review_status}`}>
              Status: {doc.review_status.toUpperCase()}
            </span>
          </div>

          <div className="privacy-banner" role="note" style={{ marginTop: "0.6rem" }}>
            {VERIFY_MACHINE_READ_NOTE}
          </div>

          {!hasExtractedFields(doc) && (
            <div className="warning-callout" role="alert">
              <strong>No fields found.</strong> {VERIFY_NO_FIELDS_FOUND_NOTE}
            </div>
          )}

          {Array.isArray(doc.validation_warnings) && doc.validation_warnings.length > 0 && (
            <div className="warning-callout" role="alert">
              <strong>Comparison warnings (non-blocking):</strong>
              <ul className="warning-list">
                {doc.validation_warnings.map((w, idx) => (
                  <li key={idx}>{w}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Side-by-side local preview (browser object URL, never stored) + extracted fields */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: previewUrl ? "minmax(220px, 1fr) 1.4fr" : "1fr",
              gap: "1rem",
              alignItems: "start",
              marginTop: "0.85rem",
            }}
          >
            {previewUrl && (
              <div
                className="metric-card"
                style={{ padding: "0.6rem", background: "var(--color-surface, #fff)" }}
              >
                <div className="metric-label" style={{ marginBottom: "0.4rem" }}>
                  Local Document Preview (not stored)
                </div>
                {isPdf ? (
                  <p className="muted-note" style={{ margin: 0 }}>
                    PDF selected: <strong>{selectedFile?.name}</strong>. Open your local file to
                    compare decimals visually.
                  </p>
                ) : (
                  <img
                    src={previewUrl}
                    alt="Local preview of selected patta/chitta sample"
                    style={{
                      width: "100%",
                      height: "auto",
                      maxHeight: "260px",
                      objectFit: "contain",
                      border: "1px solid var(--color-border, #e2d9c8)",
                      borderRadius: "4px",
                      display: "block",
                    }}
                  />
                )}
              </div>
            )}

            <div>
              <div className="metric-grid" style={{ marginTop: 0 }}>
                <div className="metric-card">
                  <div className="metric-label">Matched Locality</div>
                  <div className="metric-value side-panel-value-sm">
                    {doc.locality_name || (
                      <span className="metric-muted">No confident match</span>
                    )}
                  </div>
                </div>

                <div className="metric-card">
                  <div className="metric-label">Survey Number</div>
                  <div className="metric-value side-panel-value-sm">
                    {doc.survey_number || <span className="metric-muted">Not detected</span>}
                  </div>
                </div>

                <div className="metric-card">
                  <div className="metric-label">Land Classification</div>
                  <div className="metric-value side-panel-value-sm">
                    {doc.land_classification || <span className="metric-muted">Not detected</span>}
                  </div>
                </div>
              </div>

              {/* Editable Area verification box */}
              <div
                className="metric-card"
                style={{ marginTop: "0.75rem", padding: "0.75rem" }}
              >
                <div className="metric-label">
                  Area — Check &amp; Correct Before Confirming
                </div>
                <p className="muted-note" style={{ margin: "0.25rem 0 0.5rem" }}>
                  {AREA_DECIMAL_WARNING_NOTE}
                </p>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "center" }}>
                  <input
                    type="number"
                    step="any"
                    min="0"
                    aria-label="Confirmed document area value"
                    placeholder="e.g. 3.5"
                    value={editAreaValue}
                    disabled={!isPending}
                    onChange={(e) => {
                      setEditAreaValue(e.target.value);
                      setAreaChecked(false);
                    }}
                    style={{ width: "120px" }}
                  />
                  <select
                    aria-label="Confirmed document area unit"
                    value={editAreaUnit}
                    disabled={!isPending}
                    onChange={(e) => {
                      setEditAreaUnit(e.target.value);
                      setAreaChecked(false);
                    }}
                    style={{ width: "110px" }}
                  >
                    {AREA_UNIT_OPTIONS.map((u) => (
                      <option key={u} value={u}>
                        {u}
                      </option>
                    ))}
                  </select>
                  <span style={{ fontVariantNumeric: "tabular-nums", fontWeight: 600 }}>
                    {convertedSqft != null
                      ? `= ${convertedSqft.toLocaleString("en-IN")} sq ft`
                      : "Enter area to convert to sq ft"}
                  </span>
                </div>
                {isPending && (
                  <label
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: "0.5rem",
                      marginTop: "0.6rem",
                      cursor: "pointer",
                      fontSize: "0.9rem",
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={areaChecked}
                      onChange={(e) => setAreaChecked(e.target.checked)}
                    />
                    <span>I checked the area against my document</span>
                  </label>
                )}
              </div>
            </div>
          </div>

          {/* Review + Show on Map Actions */}
          <div className="doc-actions-row">
            <button
              type="button"
              className="btn-confirm"
              disabled={!canConfirm}
              title={
                isPending && !areaChecked
                  ? "Tick 'I checked the area against my document' to enable confirmation"
                  : undefined
              }
              onClick={() => handleReview("confirm")}
            >
              {reviewing ? "Saving..." : "Confirm Extraction"}
            </button>

            <button
              type="button"
              className="btn-reject"
              disabled={!isPending || reviewing}
              onClick={() => handleReview("reject")}
            >
              Reject
            </button>

            <button
              type="button"
              className="btn-primary"
              disabled={!canShowOnMap}
              title={
                canShowOnMap
                  ? "Fly to the matched locality centroid on the Madurai map"
                  : "Disabled because no locality could be confidently matched"
              }
              onClick={() => onShowLocalityOnMap(doc.locality_id, doc.locality_name)}
            >
              Show on map
            </button>
          </div>

          {reviewNotice && (
            <div className="prefill-banner" style={{ marginTop: "0.75rem", marginBottom: 0 }}>
              {reviewNotice}
            </div>
          )}

          {reviewError && (
            <div style={{ marginTop: "0.75rem" }}>
              <ErrorState
                error={reviewError}
                fallbackMessage="Failed to submit document review."
              />
            </div>
          )}

          <ScreeningChecklist
            doc={doc}
            localities={localities}
            valuationInputs={valuationInputs}
            onScreeningResult={onScreeningResult}
          />
        </div>
      )}
    </section>
  );
}
