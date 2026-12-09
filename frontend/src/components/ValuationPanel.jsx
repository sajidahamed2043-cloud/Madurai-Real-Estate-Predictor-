import React, { useEffect, useState } from "react";
import { checkFairPrice, predictValuation } from "../api/client";
import { useParcelLocationForm } from "../hooks/useParcelLocationForm";
import EvidenceBadge from "./EvidenceBadge";
import ParcelLocationInputs from "./ParcelLocationInputs";
import ReliabilityCard from "./ReliabilityCard";
import ThreeWayComparison from "./ThreeWayComparison";

const ML_ESTIMATE_NOTE =
  "LightGBM without locality name, trained on synthetic parcels; ranges from split conformal calibration";

function formatInr(value) {
  return Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

function formatVerdictLabel(verdict) {
  return String(verdict || "").replace(/_/g, " ").toUpperCase();
}

export default function ValuationPanel({
  localities = [],
  localitiesError = "",
  confirmedDocument = null,
  onInputsChange = null,
  onValuationResult = null,
  onOpenReport = null,
}) {
  const formState = useParcelLocationForm(localities);

  useEffect(() => {
    if (!onInputsChange) return;
    onInputsChange({
      localityId: formState.localityId,
      landType: formState.landType,
      areaSqft: formState.areaSqft,
    });
  }, [onInputsChange, formState.localityId, formState.landType, formState.areaSqft]);

  const [predictLoading, setPredictLoading] = useState(false);
  const [predictError, setPredictError] = useState("");
  const [predictResult, setPredictResult] = useState(null);

  const [askingPrice, setAskingPrice] = useState("8500");
  const [fairLoading, setFairLoading] = useState(false);
  const [fairError, setFairError] = useState("");
  const [fairResult, setFairResult] = useState(null);

  const hasConfirmedPatta =
    confirmedDocument != null && confirmedDocument.review_status === "confirmed";

  const currentLocalityName =
    formState.context?.locality_name ||
    localities.find((l) => String(l.locality_id) === String(formState.localityId))
      ?.locality_name ||
    `Locality #${formState.localityId}`;

  async function handlePredictSubmit(e) {
    e.preventDefault();
    setPredictLoading(true);
    setPredictError("");
    try {
      const res = await predictValuation(formState.buildPredictPayload());
      setPredictResult(res);
      if (onValuationResult) {
        onValuationResult({
          inputs: {
            localityId: formState.localityId,
            localityName: currentLocalityName,
            landType: formState.landType,
            areaSqft: formState.areaSqft,
            roadWidthFt: formState.roadWidthFt,
          },
          result: res,
        });
      }
    } catch (err) {
      setPredictResult(null);
      setPredictError(err.message);
    } finally {
      setPredictLoading(false);
    }
  }

  async function handleFairPriceSubmit(e) {
    e.preventDefault();
    setFairLoading(true);
    setFairError("");
    try {
      const payload = {
        ...formState.buildPredictPayload(),
        asking_price_per_sqft: parseFloat(askingPrice),
      };
      const res = await checkFairPrice(payload);
      setFairResult(res);
      if (onValuationResult) {
        onValuationResult({
          inputs: {
            localityId: formState.localityId,
            localityName: currentLocalityName,
            landType: formState.landType,
            areaSqft: formState.areaSqft,
            roadWidthFt: formState.roadWidthFt,
            askingPrice: parseFloat(askingPrice),
          },
          result: res,
        });
      }
    } catch (err) {
      setFairResult(null);
      setFairError(err.message);
    } finally {
      setFairLoading(false);
    }
  }

  const hasAnyValuation = Boolean(fairResult || predictResult);

  const areaNum = parseFloat(formState.areaSqft) || 0;
  const totalEstimated =
    predictResult != null ? predictResult.predicted_price_per_sqft * areaNum : null;

  return (
    <section className="panel-card">
      <div className="panel-header">
        <h2>Parcel Valuation &amp; Fair-Price Check</h2>
        <div className="evidence-inline-row">
          <span className="demo-chip">Synthetic demo data only</span>
          {onOpenReport && (
            <button
              type="button"
              className="btn-secondary"
              disabled={!hasAnyValuation}
              title={
                hasAnyValuation
                  ? "Open a clean printable A4 valuation report"
                  : "Run a valuation or fair-price check first to create a report"
              }
              onClick={onOpenReport}
            >
              Create report
            </button>
          )}
        </div>
      </div>

      {localitiesError && (
        <div className="alert-error">
          Could not load localities list ({localitiesError}).
        </div>
      )}

      {hasConfirmedPatta && (
        <div className="patta-autofill-bar">
          <div>
            <strong>Confirmed Patta/Chitta #{confirmedDocument.id}</strong> available
            {confirmedDocument.locality_name ? ` (${confirmedDocument.locality_name})` : ""}
          </div>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => formState.autofillFromConfirmedPatta(confirmedDocument)}
          >
            Autofill from Patta/Chitta
          </button>
        </div>
      )}

      {formState.autofillMessage && (
        <div className="prefill-banner" role="status">
          {formState.autofillMessage}
        </div>
      )}

      <form onSubmit={handlePredictSubmit} className="panel-form">
        <ParcelLocationInputs localities={localities} formState={formState} />

        <div className="form-actions">
          <button
            type="submit"
            className="btn-primary"
            disabled={predictLoading || formState.contextLoading}
          >
            {predictLoading ? "Predicting..." : "Predict Valuation"}
          </button>
        </div>
      </form>

      {predictError && <div className="alert-error">{predictError}</div>}

      {predictResult && (
        <div className="result-box">
          <div className="metric-grid">
            <div className="metric-card">
              <div className="metric-label evidence-inline-row">
                <span>Predicted Price / sq ft</span>
                <EvidenceBadge kind="ml_estimate" sourceNote={ML_ESTIMATE_NOTE} />
              </div>
              <div className="metric-value">
                ₹{formatInr(predictResult.predicted_price_per_sqft)}
              </div>
            </div>
            <div className="metric-card">
              <div className="metric-label evidence-inline-row">
                <span>Estimated Total ({areaNum} sq ft)</span>
                <EvidenceBadge kind="ml_estimate" sourceNote={ML_ESTIMATE_NOTE} />
              </div>
              <div className="metric-value">₹{formatInr(totalEstimated)}</div>
            </div>
          </div>
          <ReliabilityCard
            reliability={predictResult.reliability}
            comparables={predictResult.comparables}
            predictedPrice={predictResult.predicted_price_per_sqft}
          />
        </div>
      )}

      <hr className="panel-divider" />

      <h3 className="subsection-title">Fair-Price Check</h3>
      <form onSubmit={handleFairPriceSubmit} className="panel-form">
        <div className="form-grid">
          <label className="form-field">
            <span className="evidence-inline-row">
              <span>Asking Price (₹ / sq ft)</span>
              <EvidenceBadge
                kind="user_entered"
                sourceNote="Asking price entered by the user for comparison"
              />
            </span>
            <input
              type="number"
              step="any"
              value={askingPrice}
              onChange={(e) => setAskingPrice(e.target.value)}
              required
            />
          </label>
        </div>
        <div className="form-actions">
          <button
            type="submit"
            className="btn-primary"
            disabled={fairLoading || formState.contextLoading}
          >
            {fairLoading ? "Checking..." : "Check Fair Price"}
          </button>
        </div>
      </form>

      {fairError && <div className="alert-error">{fairError}</div>}

      {fairResult && (
        <div className="result-box">
          <div className="verdict-row">
            <span className={`verdict-badge verdict-${fairResult.verdict}`}>
              {formatVerdictLabel(fairResult.verdict)}
            </span>
            <EvidenceBadge
              kind="rule_based"
              sourceNote="Graded verdict derived from split conformal 80% and 90% interval boundaries"
            />
            <EvidenceBadge kind="user_entered" label="Asking: User input" />
            <span className="verdict-meta">
              Asking: ₹{formatInr(fairResult.asking_price_per_sqft)} / sq ft | Model: ₹
              {formatInr(fairResult.predicted_price_per_sqft)} / sq ft | Gap:{" "}
              {fairResult.price_gap_pct > 0 ? "+" : ""}
              {fairResult.price_gap_pct}%
            </span>
          </div>
          <div className="metric-grid" style={{ marginTop: "0.65rem", marginBottom: "0.55rem" }}>
            <div className="metric-card">
              <div className="metric-label evidence-inline-row">
                <span>80% Typical Range (Fair Band)</span>
                <EvidenceBadge kind="ml_estimate" sourceNote={ML_ESTIMATE_NOTE} />
              </div>
              <div className="metric-value side-panel-value-sm">
                ₹{formatInr(fairResult.interval_80_low ?? fairResult.band_low)} – ₹
                {formatInr(fairResult.interval_80_high ?? fairResult.band_high)} / sq ft
              </div>
            </div>
            {fairResult.interval_90_low != null && fairResult.interval_90_high != null && (
              <div className="metric-card">
                <div className="metric-label evidence-inline-row">
                  <span>90% Wider Range</span>
                  <EvidenceBadge kind="ml_estimate" sourceNote={ML_ESTIMATE_NOTE} />
                </div>
                <div className="metric-value side-panel-value-sm">
                  ₹{formatInr(fairResult.interval_90_low)} – ₹
                  {formatInr(fairResult.interval_90_high)} / sq ft
                </div>
              </div>
            )}
          </div>
          <ThreeWayComparison
            guideline={fairResult.guideline}
            askingPrice={fairResult.asking_price_per_sqft}
            predictedPrice={fairResult.predicted_price_per_sqft}
            interval80Low={fairResult.interval_80_low ?? fairResult.band_low}
            interval80High={fairResult.interval_80_high ?? fairResult.band_high}
          />
          <ReliabilityCard
            reliability={fairResult.reliability}
            comparables={fairResult.comparables}
            predictedPrice={fairResult.predicted_price_per_sqft}
          />
          {fairResult.calibration && (
            <p className="muted-note">
              Calibration: <code>{fairResult.calibration.method}</code> (n=
              {fairResult.calibration.n_calibration} held-out parcels, ±
              {(fairResult.calibration.q_80 * 100).toFixed(1)}% / ±
              {(fairResult.calibration.q_90 * 100).toFixed(1)}%).
            </p>
          )}
          <p className="muted-note">
            Ranges show typical variation among synthetic parcels in covered localities. They are
            not a market guarantee and do not apply outside the 18 covered localities.
          </p>
          <ul className="explanation-list">
            {fairResult.explanation.map((item) => (
              <li key={item.feature}>
                <strong>{item.feature}</strong>: {item.sentence}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
