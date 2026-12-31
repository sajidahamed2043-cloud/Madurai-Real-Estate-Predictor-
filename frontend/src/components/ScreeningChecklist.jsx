import React, { useEffect, useState } from "react";
import { screenDocumentWithClient } from "../api/httpClient";
import {
  SCREENING_AID_NOTICE,
  mapScreeningStatusLabel,
} from "../verify/verifyLogic";
import EvidenceBadge from "./EvidenceBadge";
import { ErrorState, LoadingState } from "./RequestStates";

const LAND_TYPE_OPTIONS = ["residential", "commercial", "agricultural"];

function statusMeta(status) {
  const label = mapScreeningStatusLabel(status);
  if (label === "Matched") {
    return { cls: "screening-status screening-status-matched", icon: "✓", label };
  }
  if (label === "Needs attention") {
    return {
      cls: "screening-status screening-status-attention",
      icon: "!",
      label,
    };
  }
  return {
    cls: "screening-status screening-status-cannot",
    icon: "?",
    label,
  };
}

export default function ScreeningChecklist({
  doc,
  localities = [],
  valuationInputs = null,
  onScreeningResult = null,
}) {
  const hasValuationInputs =
    valuationInputs != null &&
    valuationInputs.localityId != null &&
    String(valuationInputs.localityId).trim() !== "" &&
    valuationInputs.landType &&
    Number(valuationInputs.areaSqft) > 0;

  const [localityId, setLocalityId] = useState(
    hasValuationInputs
      ? String(valuationInputs.localityId)
      : localities.length > 0
      ? String(localities[0].locality_id)
      : "1"
  );
  const [landType, setLandType] = useState(
    hasValuationInputs ? String(valuationInputs.landType) : "residential"
  );
  const [areaSqft, setAreaSqft] = useState(
    hasValuationInputs ? String(valuationInputs.areaSqft) : ""
  );

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);

  // Sync from latest valuation inputs when available
  useEffect(() => {
    if (hasValuationInputs) {
      setLocalityId(String(valuationInputs.localityId));
      setLandType(String(valuationInputs.landType));
      setAreaSqft(String(valuationInputs.areaSqft));
    }
  }, [
    hasValuationInputs,
    valuationInputs?.localityId,
    valuationInputs?.landType,
    valuationInputs?.areaSqft,
  ]);

  // Reset checklist result if a different document is loaded
  useEffect(() => {
    setResult(null);
    setError(null);
  }, [doc?.id]);

  if (!doc || doc.review_status !== "confirmed") {
    return null;
  }

  async function runScreen(e) {
    if (e) e.preventDefault();
    const parsedArea = parseFloat(areaSqft);
    const parsedLocId = parseInt(localityId, 10);
    if (!Number.isFinite(parsedLocId) || parsedLocId <= 0) {
      setError({ userMessage: "Select a locality before running the consistency check." });
      return;
    }
    if (!Number.isFinite(parsedArea) || parsedArea <= 0) {
      setError({ userMessage: "Enter a positive area in sq ft before running the consistency check." });
      return;
    }

    onScreeningResult?.(null);
    setResult(null);
    setLoading(true);
    setError(null);
    try {
      const res = await screenDocumentWithClient(doc.id, {
        locality_id: parsedLocId,
        land_type: landType,
        area_sqft: parsedArea,
      });
      setResult(res);
      if (onScreeningResult) {
        onScreeningResult({
          ...res,
          comparedInputs: {
            localityId: parsedLocId,
            localityName: selectedLocName,
            landType,
            areaSqft: parsedArea,
          },
        });
      }
    } catch (err) {
      setResult(null);
      onScreeningResult?.(null);
      setError(err || { userMessage: "Could not run document consistency screening." });
    } finally {
      setLoading(false);
    }
  }

  const selectedLocName =
    localities.find((l) => String(l.locality_id) === String(localityId))?.locality_name ||
    `Locality #${localityId}`;

  return (
    <div
      className="screening-card"
      role="region"
      aria-label="Patta and Chitta consistency screening checklist"
    >
      <div className="screening-header">
        <div className="evidence-inline-row">
          <h4 className="screening-title">Consistency Screening Checklist</h4>
          <EvidenceBadge
            kind="rule_based"
            sourceNote="Rule-based consistency comparison between confirmed document fields and entered valuation inputs"
          />
        </div>
      </div>

      <p className="screening-disclaimer" role="note">
        <strong>{SCREENING_AID_NOTICE}</strong>
      </p>

      <form onSubmit={runScreen} className="screening-form">
        {hasValuationInputs ? (
          <p className="screening-context-line">
            Comparing against current valuation inputs:{" "}
            <strong>{selectedLocName}</strong> · <strong>{landType}</strong> ·{" "}
            <strong>{Number(areaSqft).toLocaleString("en-IN")} sq ft</strong>
          </p>
        ) : (
          <div className="screening-inline-inputs">
            <label className="form-field">
              <span>Locality</span>
              <select
                value={localityId}
                onChange={(e) => setLocalityId(e.target.value)}
                required
              >
                {localities.map((loc) => (
                  <option key={loc.locality_id} value={loc.locality_id}>
                    {loc.locality_name}
                  </option>
                ))}
              </select>
            </label>
            <label className="form-field">
              <span>Land Type</span>
              <select
                value={landType}
                onChange={(e) => setLandType(e.target.value)}
                required
              >
                {LAND_TYPE_OPTIONS.map((lt) => (
                  <option key={lt} value={lt}>
                    {lt}
                  </option>
                ))}
              </select>
            </label>
            <label className="form-field">
              <span>Area (sq ft)</span>
              <input
                type="number"
                step="any"
                min="1"
                placeholder="e.g. 2400"
                value={areaSqft}
                onChange={(e) => setAreaSqft(e.target.value)}
                required
              />
            </label>
          </div>
        )}

        <div className="screening-actions">
          <button type="submit" className="btn-primary" disabled={loading}>
            {loading ? "Checking..." : "Compare with my valuation inputs"}
          </button>
        </div>
      </form>

      {loading && (
        <div style={{ marginTop: "0.5rem" }}>
          <LoadingState label="Checking consistency against your inputs…" compact />
        </div>
      )}

      {error && (
        <div style={{ marginTop: "0.5rem" }}>
          <ErrorState
            error={error}
            fallbackMessage="Could not run document consistency screening."
            onRetry={() => runScreen()}
          />
        </div>
      )}

      {result && (
        <div className="screening-results">
          <div className="screening-summary-bar" aria-label="Consistency check summary">
            <span className="screening-status screening-status-matched">
              <span aria-hidden="true">✓</span> Matched: {result.summary.matched}
            </span>
            <span className="screening-status screening-status-attention">
              <span aria-hidden="true">!</span> Needs attention: {result.summary.needs_attention}
            </span>
            <span className="screening-status screening-status-cannot">
              <span aria-hidden="true">?</span> Not checked: {result.summary.cannot_verify}
            </span>
          </div>

          <ul className="screening-list">
            {result.checks.map((chk) => {
              const meta = statusMeta(chk.status);
              return (
                <li key={chk.id} className="screening-item">
                  <div className="screening-item-top">
                    <strong className="screening-item-label">{chk.label}</strong>
                    <span className={meta.cls}>
                      <span aria-hidden="true">{meta.icon}</span> {meta.label}
                    </span>
                  </div>
                  <p className="screening-item-detail">{chk.detail}</p>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}
