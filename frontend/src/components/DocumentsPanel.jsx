import { VerificationSteps } from "../ui/Illustration";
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
  KNOWN_LAND_CLASSIFICATIONS,
  VERIFY_MACHINE_READ_NOTE,
  VERIFY_NO_FIELDS_FOUND_NOTE,
  applyConfirmedFields,
  classifyUploadError,
  convertAreaToSqft,
  countExtractedFields,
  formatUploadTimeLocal,
  hasExtractedFields,
  validateUploadFile,
} from "../verify/verifyLogic";
import EvidenceBadge from "./EvidenceBadge";
import { ErrorState, LoadingState, OfflineState } from "./RequestStates";
import ScreeningChecklist from "./ScreeningChecklist";

const CLASSIFICATION_OPTIONS = [
  { value: "", label: "— Not specified —" },
  ...KNOWN_LAND_CLASSIFICATIONS.map((c) => ({ value: c, label: c })),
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

  // Editable confirmed fields (all four must be checked before confirm)
  const [editLocalityId, setEditLocalityId] = useState("");
  const [editSurveyNumber, setEditSurveyNumber] = useState("");
  const [editClassification, setEditClassification] = useState("");
  const [editAreaValue, setEditAreaValue] = useState("");
  const [editAreaUnit, setEditAreaUnit] = useState("cent");
  const [allFieldsChecked, setAllFieldsChecked] = useState(false);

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
    setAllFieldsChecked(false);

    try {
      const response = await uploadDocumentWithClient(file, {
        user_locality: userLocality,
        user_survey_number: userSurveyNumber,
        user_area: userArea,
        user_classification: userClassification,
      });
      onDocumentConfirmed?.(null);
      setDoc(response);
      setEditLocalityId(response?.locality_id != null ? String(response.locality_id) : "");
      setEditSurveyNumber(response?.survey_number || "");
      setEditClassification(response?.land_classification || "");
      setEditAreaValue(
        response?.extracted_area_value != null ? String(response.extracted_area_value) : ""
      );
      setEditAreaUnit(response?.extracted_area_unit || "cent");
    } catch (err) {
      onDocumentConfirmed?.(null);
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
    if (action === "confirm" && !allFieldsChecked) {
      setReviewError({
        userMessage: "Tick 'I checked all four fields against my document' before confirming.",
      });
      return;
    }
    setReviewing(true);
    setReviewError(null);
    setReviewNotice("");

    const previousWarnings = doc.validation_warnings || [];
    const reviewOptions = {};
    if (action === "confirm") {
      const parsedArea = Number(editAreaValue);
      if (Number.isFinite(parsedArea) && parsedArea > 0) {
        reviewOptions.confirmed_area_value = parsedArea;
        reviewOptions.confirmed_area_unit = editAreaUnit;
      }
      if (editSurveyNumber.trim() !== "") {
        reviewOptions.confirmed_survey_number = editSurveyNumber.trim();
      }
      if (editLocalityId !== "") {
        reviewOptions.confirmed_locality_id = Number(editLocalityId);
      }
      if (editClassification !== "") {
        reviewOptions.confirmed_land_classification = editClassification;
      }
    }

    const chosenLocName =
      localities.find((l) => String(l.locality_id) === String(editLocalityId))?.locality_name ||
      doc.locality_name;

    try {
      const updated = await reviewDocumentWithClient(doc.id, action, reviewOptions);
      const withConfirmed =
        action === "confirm"
          ? applyConfirmedFields(updated, {
              localityId: editLocalityId,
              localityName: chosenLocName,
              surveyNumber: editSurveyNumber,
              landClassification: editClassification,
              areaValue: editAreaValue,
              areaUnit: editAreaUnit,
            })
          : updated;
      const merged = {
        ...withConfirmed,
        validation_warnings: previousWarnings,
      };
      setDoc(merged);
      onDocumentConfirmed?.(merged.review_status === "confirmed" ? merged : null);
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
          onDocumentConfirmed?.(refreshed.review_status === "confirmed" ? refreshed : null);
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
  const canConfirm = Boolean(isPending && !reviewing && allFieldsChecked);
  const canShowOnMap = Boolean(doc && doc.locality_id != null && onShowLocalityOnMap);

  return (
    <section className="panel-card">
      <div className="panel-header">
        <h2>Patta / Chitta Document Extraction</h2>
        <span className="demo-chip">English-only OCR · Input consistency only</span>
      </div>

      <VerificationSteps status={doc?.review_status} checked={allFieldsChecked}/>
      <p className="muted-note" style={{ fontWeight: 600 }}>
        Upload a scanned patta/chitta image or PDF (first page rasterized server-side). Rule-based
        extraction checks input consistency only and does not verify document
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

        <details className="doc-compare-fieldset">
          <summary className="doc-compare-legend" style={{ cursor: "pointer" }}>
            Optional: compare with details you already have
          </summary>
          <div className="form-grid" style={{ marginTop: "0.75rem" }}>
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
        </details>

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
                {formatUploadTimeLocal(doc.upload_timestamp)}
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

          {/* Side-by-side local preview (browser object URL, never stored) + editable fields */}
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
                    compare visually.
                  </p>
                ) : (
                  <img
                    src={previewUrl}
                    alt="Local preview of selected patta/chitta sample"
                    style={{
                      width: "100%",
                      height: "auto",
                      maxHeight: "280px",
                      objectFit: "contain",
                      border: "1px solid var(--color-border, #e2d9c8)",
                      borderRadius: "4px",
                      display: "block",
                    }}
                  />
                )}
              </div>
            )}

            <div className="metric-card" style={{ padding: "0.8rem" }}>
              <div className="metric-label" style={{ marginBottom: "0.5rem" }}>
                Check &amp; Correct All Four Fields Before Confirming
              </div>

              <div className="form-grid">
                <label className="form-field">
                  <span>Locality</span>
                  <select
                    aria-label="Confirmed locality"
                    value={editLocalityId}
                    disabled={!isPending}
                    onChange={(e) => {
                      setEditLocalityId(e.target.value);
                      setAllFieldsChecked(false);
                    }}
                  >
                    <option value="">— Not matched —</option>
                    {localities.map((loc) => (
                      <option key={loc.locality_id} value={String(loc.locality_id)}>
                        {loc.locality_name}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="form-field">
                  <span>Survey Number</span>
                  <input
                    type="text"
                    aria-label="Confirmed survey number"
                    placeholder="e.g. 123/4A"
                    value={editSurveyNumber}
                    disabled={!isPending}
                    onChange={(e) => {
                      setEditSurveyNumber(e.target.value);
                      setAllFieldsChecked(false);
                    }}
                  />
                </label>

                <label className="form-field">
                  <span>Land Classification</span>
                  <select
                    aria-label="Confirmed land classification"
                    value={editClassification}
                    disabled={!isPending}
                    onChange={(e) => {
                      setEditClassification(e.target.value);
                      setAllFieldsChecked(false);
                    }}
                  >
                    {CLASSIFICATION_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <div style={{ marginTop: "0.75rem" }}>
                <p className="muted-note" style={{ margin: "0 0 0.4rem" }}>
                  {AREA_DECIMAL_WARNING_NOTE}
                </p>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "flex-end" }}>
                  <label className="form-field" style={{ width: "130px" }}>
                    <span>Area Value</span>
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
                        setAllFieldsChecked(false);
                      }}
                    />
                  </label>
                  <label className="form-field" style={{ width: "110px" }}>
                    <span>Unit</span>
                    <select
                      aria-label="Confirmed document area unit"
                      value={editAreaUnit}
                      disabled={!isPending}
                      onChange={(e) => {
                        setEditAreaUnit(e.target.value);
                        setAllFieldsChecked(false);
                      }}
                    >
                      {AREA_UNIT_OPTIONS.map((u) => (
                        <option key={u} value={u}>
                          {u}
                        </option>
                      ))}
                    </select>
                  </label>
                  <span style={{ fontVariantNumeric: "tabular-nums", fontWeight: 600, paddingBottom: "0.45rem" }}>
                    {convertedSqft != null
                      ? `= ${convertedSqft.toLocaleString("en-IN")} sq ft`
                      : "Enter area to convert to sq ft"}
                  </span>
                </div>
              </div>

              {isPending && (
                <label
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: "0.5rem",
                    marginTop: "0.75rem",
                    cursor: "pointer",
                    fontSize: "0.9rem",
                  }}
                >
                  <input
                    type="checkbox"
                    checked={allFieldsChecked}
                    onChange={(e) => setAllFieldsChecked(e.target.checked)}
                  />
                  <span>I checked all four fields against my document</span>
                </label>
              )}
            </div>
          </div>

          {/* Review + Show on Map Actions */}
          <div className="doc-actions-row">
            <button
              type="button"
              className="btn-confirm"
              disabled={!canConfirm}
              title={
                isPending && !allFieldsChecked
                  ? "Tick 'I checked all four fields against my document' to enable confirmation"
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
