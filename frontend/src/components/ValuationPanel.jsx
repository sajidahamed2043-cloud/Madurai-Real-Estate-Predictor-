import React, { useEffect, useMemo, useState } from "react";
import {
  DEFAULT_PARCEL_FEATURES,
  checkFairPrice,
  predictValuation,
} from "../api/client";

const LAND_TYPE_OPTIONS = ["residential", "commercial", "agricultural"];

const NUMERIC_FIELDS = new Set([
  "latitude",
  "longitude",
  "area_sqft",
  "road_width_ft",
  "dist_main_road_km",
  "dist_bus_stand_km",
  "dist_railway_km",
  "dist_hospital_km",
  "dist_school_km",
  "dist_commercial_hub_km",
  "dist_city_centre_km",
  "nearest_project_distance_km",
  "nearest_project_stage_weight",
  "nearest_project_weighted_influence",
  "weighted_influence_within_3km",
  "weighted_influence_within_5km",
  "dist_nearest_metro_km",
  "dist_nearest_ring_road_km",
  "dist_nearest_it_park_km",
  "dist_nearest_hospital_project_km",
]);

const INT_FIELDS = new Set([
  "project_count_within_3km",
  "project_count_within_5km",
]);

function coercePayload(form) {
  const payload = {};
  for (const [key, val] of Object.entries(form)) {
    if (INT_FIELDS.has(key)) {
      payload[key] = parseInt(val, 10);
    } else if (NUMERIC_FIELDS.has(key)) {
      payload[key] = parseFloat(val);
    } else {
      payload[key] = val;
    }
  }
  return payload;
}

function formatInr(value) {
  return Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

export default function ValuationPanel({ localities = [], localitiesError = "" }) {
  const [form, setForm] = useState({ ...DEFAULT_PARCEL_FEATURES });
  const [showAdvanced, setShowAdvanced] = useState(false);

  const [predictLoading, setPredictLoading] = useState(false);
  const [predictError, setPredictError] = useState("");
  const [predictResult, setPredictResult] = useState(null);

  const [askingPrice, setAskingPrice] = useState("8500");
  const [tolerancePct, setTolerancePct] = useState("10");
  const [fairLoading, setFairLoading] = useState(false);
  const [fairError, setFairError] = useState("");
  const [fairResult, setFairResult] = useState(null);

  const selectedLocality = useMemo(
    () => localities.find((loc) => loc.locality_name === form.locality_name) || null,
    [localities, form.locality_name]
  );

  useEffect(() => {
    if (selectedLocality && selectedLocality.zone_type && form.zone_type !== selectedLocality.zone_type) {
      setForm((prev) => ({ ...prev, zone_type: selectedLocality.zone_type }));
    }
  }, [selectedLocality, form.zone_type]);

  function handleFieldChange(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  function handleLocalityChange(localityName) {
    const matched = localities.find((loc) => loc.locality_name === localityName);
    setForm((prev) => ({
      ...prev,
      locality_name: localityName,
      zone_type: matched?.zone_type ?? prev.zone_type,
    }));
  }

  async function handlePredictSubmit(e) {
    e.preventDefault();
    setPredictLoading(true);
    setPredictError("");
    try {
      const res = await predictValuation(coercePayload(form));
      setPredictResult(res);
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
        ...coercePayload(form),
        asking_price_per_sqft: parseFloat(askingPrice),
        tolerance_pct: tolerancePct === "" ? null : parseFloat(tolerancePct),
      };
      const res = await checkFairPrice(payload);
      setFairResult(res);
    } catch (err) {
      setFairResult(null);
      setFairError(err.message);
    } finally {
      setFairLoading(false);
    }
  }

  const areaNum = parseFloat(form.area_sqft) || 0;
  const totalEstimated =
    predictResult != null ? predictResult.predicted_price_per_sqft * areaNum : null;

  return (
    <section className="panel-card">
      <div className="panel-header">
        <h2>Parcel Valuation &amp; Fair-Price Check</h2>
        <span className="demo-chip">Synthetic demo data only</span>
      </div>

      {localitiesError && (
        <div className="alert-error">
          Could not load localities list ({localitiesError}). Enter locality name manually.
        </div>
      )}

      <form onSubmit={handlePredictSubmit} className="panel-form">
        <div className="form-grid">
          <label className="form-field">
            <span>Locality</span>
            {localities.length > 0 ? (
              <select
                value={form.locality_name}
                onChange={(e) => handleLocalityChange(e.target.value)}
              >
                {localities.map((loc) => (
                  <option key={loc.locality_id} value={loc.locality_name}>
                    {loc.locality_name}
                  </option>
                ))}
              </select>
            ) : (
              <input
                type="text"
                value={form.locality_name}
                onChange={(e) => handleLocalityChange(e.target.value)}
                required
              />
            )}
          </label>

          <div className="form-field">
            <span>Zone Type (auto-derived)</span>
            <div className="readonly-field" aria-readonly="true">
              <span>{form.zone_type}</span>
              {selectedLocality?.urban_rural && (
                <span
                  className={`classification-badge classification-${selectedLocality.urban_rural}`}
                >
                  {selectedLocality.urban_rural.toUpperCase()}
                </span>
              )}
            </div>
          </div>

          <label className="form-field">
            <span>Land Type</span>
            <select
              value={form.land_type}
              onChange={(e) => handleFieldChange("land_type", e.target.value)}
            >
              {LAND_TYPE_OPTIONS.map((lt) => (
                <option key={lt} value={lt}>
                  {lt}
                </option>
              ))}
            </select>
          </label>

          <label className="form-field">
            <span>Plot Area (sq ft)</span>
            <input
              type="number"
              step="any"
              value={form.area_sqft}
              onChange={(e) => handleFieldChange("area_sqft", e.target.value)}
              required
            />
          </label>

          <label className="form-field">
            <span>Road Width (ft)</span>
            <input
              type="number"
              step="any"
              value={form.road_width_ft}
              onChange={(e) => handleFieldChange("road_width_ft", e.target.value)}
              required
            />
          </label>

          <label className="form-field">
            <span>Dist. Main Road (km)</span>
            <input
              type="number"
              step="any"
              value={form.dist_main_road_km}
              onChange={(e) => handleFieldChange("dist_main_road_km", e.target.value)}
              required
            />
          </label>

          <label className="form-field">
            <span>Dist. Bus Stand (km)</span>
            <input
              type="number"
              step="any"
              value={form.dist_bus_stand_km}
              onChange={(e) => handleFieldChange("dist_bus_stand_km", e.target.value)}
              required
            />
          </label>

          <label className="form-field">
            <span>Dist. Railway (km)</span>
            <input
              type="number"
              step="any"
              value={form.dist_railway_km}
              onChange={(e) => handleFieldChange("dist_railway_km", e.target.value)}
              required
            />
          </label>

          <label className="form-field">
            <span>Dist. Hospital (km)</span>
            <input
              type="number"
              step="any"
              value={form.dist_hospital_km}
              onChange={(e) => handleFieldChange("dist_hospital_km", e.target.value)}
              required
            />
          </label>

          <label className="form-field">
            <span>Dist. School (km)</span>
            <input
              type="number"
              step="any"
              value={form.dist_school_km}
              onChange={(e) => handleFieldChange("dist_school_km", e.target.value)}
              required
            />
          </label>

          <label className="form-field">
            <span>Dist. Commercial Hub (km)</span>
            <input
              type="number"
              step="any"
              value={form.dist_commercial_hub_km}
              onChange={(e) => handleFieldChange("dist_commercial_hub_km", e.target.value)}
              required
            />
          </label>

          <label className="form-field">
            <span>Dist. City Centre (km)</span>
            <input
              type="number"
              step="any"
              value={form.dist_city_centre_km}
              onChange={(e) => handleFieldChange("dist_city_centre_km", e.target.value)}
              required
            />
          </label>
        </div>

        <button
          type="button"
          className="btn-secondary"
          onClick={() => setShowAdvanced((v) => !v)}
        >
          {showAdvanced ? "Hide" : "Show"} Advanced Coordinates &amp; Proximity Fields (17)
        </button>

        {showAdvanced && (
          <div className="form-grid advanced-grid">
            {[
              "latitude",
              "longitude",
              "nearest_project_name",
              "nearest_project_category",
              "nearest_project_stage_as_of_date",
              "nearest_project_location_precision",
              "nearest_project_distance_km",
              "nearest_project_stage_weight",
              "nearest_project_weighted_influence",
              "project_count_within_3km",
              "project_count_within_5km",
              "weighted_influence_within_3km",
              "weighted_influence_within_5km",
              "dist_nearest_metro_km",
              "dist_nearest_ring_road_km",
              "dist_nearest_it_park_km",
              "dist_nearest_hospital_project_km",
            ].map((field) => (
              <label key={field} className="form-field">
                <span>{field}</span>
                <input
                  type={NUMERIC_FIELDS.has(field) || INT_FIELDS.has(field) ? "number" : "text"}
                  step="any"
                  value={form[field]}
                  onChange={(e) => handleFieldChange(field, e.target.value)}
                  required
                />
              </label>
            ))}
          </div>
        )}

        <div className="form-actions">
          <button type="submit" className="btn-primary" disabled={predictLoading}>
            {predictLoading ? "Predicting..." : "Predict Valuation"}
          </button>
        </div>
      </form>

      {predictError && <div className="alert-error">{predictError}</div>}

      {predictResult && (
        <div className="result-box">
          <div className="metric-grid">
            <div className="metric-card">
              <div className="metric-label">Predicted Price / sq ft</div>
              <div className="metric-value">
                ₹{formatInr(predictResult.predicted_price_per_sqft)}
              </div>
            </div>
            <div className="metric-card">
              <div className="metric-label">
                Estimated Total ({areaNum} sq ft)
              </div>
              <div className="metric-value">₹{formatInr(totalEstimated)}</div>
            </div>
          </div>
        </div>
      )}

      <hr className="panel-divider" />

      <h3 className="subsection-title">Fair-Price Check</h3>
      <form onSubmit={handleFairPriceSubmit} className="panel-form">
        <div className="form-grid">
          <label className="form-field">
            <span>Asking Price (₹ / sq ft)</span>
            <input
              type="number"
              step="any"
              value={askingPrice}
              onChange={(e) => setAskingPrice(e.target.value)}
              required
            />
          </label>
          <label className="form-field">
            <span>Tolerance Band (%)</span>
            <input
              type="number"
              step="any"
              value={tolerancePct}
              onChange={(e) => setTolerancePct(e.target.value)}
            />
          </label>
        </div>
        <div className="form-actions">
          <button type="submit" className="btn-primary" disabled={fairLoading}>
            {fairLoading ? "Checking..." : "Check Fair Price"}
          </button>
        </div>
      </form>

      {fairError && <div className="alert-error">{fairError}</div>}

      {fairResult && (
        <div className="result-box">
          <div className="verdict-row">
            <span className={`verdict-badge verdict-${fairResult.verdict}`}>
              {fairResult.verdict.toUpperCase()}
            </span>
            <span className="verdict-meta">
              Asking: ₹{formatInr(fairResult.asking_price_per_sqft)} / sq ft | Model: ₹
              {formatInr(fairResult.predicted_price_per_sqft)} / sq ft | Gap:{" "}
              {fairResult.price_gap_pct > 0 ? "+" : ""}
              {fairResult.price_gap_pct}%
            </span>
          </div>
          <p className="muted-note">
            Fair band: ₹{formatInr(fairResult.band_low)} – ₹{formatInr(fairResult.band_high)} / sq ft
            ({fairResult.scope})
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
