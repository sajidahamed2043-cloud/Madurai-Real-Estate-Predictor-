import React, { useState } from "react";
import {
  ALL_LAND_TYPES,
  DERIVED_24_FIELDS,
  STRING_DERIVED_FIELDS,
} from "../hooks/useParcelLocationForm";
import EvidenceBadge from "./EvidenceBadge";
import { resolveEvidenceKindFromProvenance } from "../utils/sourceProvenance";

const LANDMARK_DISPLAY_ORDER = [
  { key: "main_road", feature: "dist_main_road_km", label: "Main Road (major junction)" },
  { key: "bus_stand", feature: "dist_bus_stand_km", label: "Bus Stand" },
  { key: "railway", feature: "dist_railway_km", label: "Railway Station" },
  { key: "hospital", feature: "dist_hospital_km", label: "Major Hospital" },
  { key: "school", feature: "dist_school_km", label: "Major School" },
  { key: "commercial_hub", feature: "dist_commercial_hub_km", label: "Commercial Hub" },
  { key: "city_centre", feature: "dist_city_centre_km", label: "City Centre" },
];

function formatSharesSummary(shares) {
  if (!shares) {
    return "";
  }
  const parts = ALL_LAND_TYPES.filter((lt) => Number(shares[lt] || 0) > 0).map(
    (lt) => `${Math.round(Number(shares[lt]) * 100)}% ${lt}`
  );
  return parts.length > 0 ? `In this area: ${parts.join(", ")}` : "";
}

export default function ParcelLocationInputs({ localities = [], formState }) {
  const [showAdvanced, setShowAdvanced] = useState(false);

  const {
    localityId,
    handleLocalityChange,
    context,
    contextLoading,
    contextError,
    landType,
    setLandType,
    areaSqft,
    setAreaSqft,
    roadWidthFt,
    setRoadWidthFt,
    effectiveDerived,
    overriddenKeys,
    setDerivedOverride,
    resetDerivedField,
    resetAllOverrides,
  } = formState;

  const allowedLandTypes = context?.allowed_land_types || ALL_LAND_TYPES;
  const unsupportedLandTypes = ALL_LAND_TYPES.filter(
    (lt) => !allowedLandTypes.includes(lt)
  );
  const sharesText = formatSharesSummary(context?.land_type_shares);
  const landmarks = context?.nearest_landmarks || null;

  return (
    <>
      {contextError && (
        <div className="alert-error" role="alert">
          Could not load auto-derived locality context ({contextError}).
        </div>
      )}

      {/* 4 Core User Inputs */}
      <div className="form-grid">
        <label className="form-field">
          <span>Locality</span>
          {localities.length > 0 ? (
            <select
              value={localityId}
              onChange={(e) => handleLocalityChange(e.target.value)}
            >
              {localities.map((loc) => (
                <option key={loc.locality_id} value={String(loc.locality_id)}>
                  {loc.locality_name}
                </option>
              ))}
            </select>
          ) : (
            <input type="text" value={context?.locality_name || "Simmakkal"} readOnly />
          )}
          {context && (
            <span className="field-hint">
              Zone: <strong>{context.zone_type}</strong> ({context.urban_rural})
            </span>
          )}
        </label>

        <label className="form-field">
          <span>Land Type</span>
          <select value={landType} onChange={(e) => setLandType(e.target.value)}>
            {ALL_LAND_TYPES.map((lt) => {
              const isAllowed = allowedLandTypes.includes(lt);
              return (
                <option key={lt} value={lt} disabled={!isAllowed}>
                  {isAllowed ? lt : `${lt} — No training data for this land type in this area`}
                </option>
              );
            })}
          </select>
          {sharesText && (
            <span className="field-hint evidence-inline-row">
              <span>{sharesText}</span>
              <EvidenceBadge
                kind={resolveEvidenceKindFromProvenance(context?.provenance)}
                sourceNote="Land-type share computed from training parcels"
              />
            </span>
          )}
          {unsupportedLandTypes.length > 0 && (
            <span className="field-hint">
              No training data for {unsupportedLandTypes.join(", ")} in this area.
            </span>
          )}
        </label>

        <label className="form-field">
          <span>Plot Area (sq ft)</span>
          <input
            type="number"
            step="any"
            min="1"
            value={areaSqft}
            onChange={(e) => setAreaSqft(e.target.value)}
            required
          />
        </label>

        <label className="form-field">
          <span>Road Width (ft)</span>
          <input
            type="number"
            step="any"
            min="1"
            value={roadWidthFt}
            onChange={(e) => setRoadWidthFt(e.target.value)}
            required
          />
        </label>
      </div>

      {/* Auto-derived from location card */}
      <div className="auto-derived-card">
        <div className="auto-derived-header">
          <div className="evidence-inline-row">
            <h3 className="auto-derived-title">Auto-derived from location</h3>
            <EvidenceBadge
              kind={resolveEvidenceKindFromProvenance(context?.provenance)}
              sourceNote="Approximate reference points computed from locality centroid"
            />
            <EvidenceBadge
              kind="seeded_project"
              date={context?.as_of_date || "2026-10-01"}
              sourceNote="15 infrastructure proximity features from training-time seeded project snapshot"
            />
          </div>
          {contextLoading && <span className="zone-chip">Loading context…</span>}
          {!contextLoading && overriddenKeys.size > 0 && (
            <span className="override-chip">
              {overriddenKeys.size} field{overriddenKeys.size === 1 ? "" : "s"} overridden
            </span>
          )}
        </div>

        {landmarks ? (
          <ul className="landmark-list">
            {LANDMARK_DISPLAY_ORDER.map(({ key, feature, label }) => {
              const lm = landmarks[key];
              const isOverridden = overriddenKeys.has(feature);
              const displayedKm = isOverridden
                ? Number(effectiveDerived[feature]).toFixed(2)
                : lm
                ? Number(lm.distance_km).toFixed(2)
                : "—";
              return (
                <li key={key} className="landmark-row">
                  <span className="landmark-label">
                    {label}
                    {isOverridden && <span className="override-tag">overridden</span>}
                  </span>
                  <span className="landmark-detail">
                    {lm ? lm.name : "—"} — <strong>{displayedKm} km</strong>
                  </span>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="muted-note" style={{ margin: 0 }}>
            Select a locality to auto-fill reference distances and infrastructure features.
          </p>
        )}

        {context?.note && (
          <p className="muted-note" style={{ marginTop: "0.55rem", marginBottom: 0 }}>
            {context.note}
          </p>
        )}
      </div>

      {/* Collapsed Advanced Override Drawer (24 derived fields) */}
      <div className="advanced-drawer-controls">
        <button
          type="button"
          className="btn-secondary"
          onClick={() => setShowAdvanced((v) => !v)}
          aria-expanded={showAdvanced}
        >
          {showAdvanced ? "Hide" : "Inspect / override all derived values (advanced)"} (24)
        </button>
        {overriddenKeys.size > 0 && (
          <button
            type="button"
            className="btn-reset-sm"
            onClick={resetAllOverrides}
          >
            Reset all to auto
          </button>
        )}
      </div>

      {showAdvanced && (
        <div className="advanced-grid">
          <div className="form-grid">
            {DERIVED_24_FIELDS.slice(0, 9).map((field) => {
              const isOverridden = overriddenKeys.has(field);
              const isString = STRING_DERIVED_FIELDS.has(field);
              return (
                <label key={field} className="form-field">
                  <span className="override-label-row">
                    <span>{field}</span>
                    {isOverridden && (
                      <span className="override-inline-actions">
                        <span className="override-tag">overridden</span>
                        <button
                          type="button"
                          className="btn-reset-xs"
                          onClick={(e) => {
                            e.preventDefault();
                            resetDerivedField(field);
                          }}
                        >
                          Reset
                        </button>
                      </span>
                    )}
                  </span>
                  <input
                    type={isString ? "text" : "number"}
                    step="any"
                    value={effectiveDerived[field] ?? ""}
                    onChange={(e) => setDerivedOverride(field, e.target.value)}
                    required
                  />
                </label>
              );
            })}
          </div>

          <p className="muted-note" style={{ marginTop: "0.85rem", marginBottom: "0.55rem" }}>
            Project fields are a training-time snapshot as of{" "}
            <strong>{context?.as_of_date || "2026-10-01"}</strong>. Stages may differ from current
            status, see the Projects &amp; Notices tab.
          </p>

          <div className="form-grid">
            {DERIVED_24_FIELDS.slice(9).map((field) => {
              const isOverridden = overriddenKeys.has(field);
              const isString = STRING_DERIVED_FIELDS.has(field);
              return (
                <label key={field} className="form-field">
                  <span className="override-label-row">
                    <span>{field}</span>
                    {isOverridden && (
                      <span className="override-inline-actions">
                        <span className="override-tag">overridden</span>
                        <button
                          type="button"
                          className="btn-reset-xs"
                          onClick={(e) => {
                            e.preventDefault();
                            resetDerivedField(field);
                          }}
                        >
                          Reset
                        </button>
                      </span>
                    )}
                  </span>
                  <input
                    type={isString ? "text" : "number"}
                    step="any"
                    value={effectiveDerived[field] ?? ""}
                    onChange={(e) => setDerivedOverride(field, e.target.value)}
                    required
                  />
                </label>
              );
            })}
          </div>
        </div>
      )}
    </>
  );
}
