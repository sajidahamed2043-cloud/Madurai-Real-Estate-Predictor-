import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { DEFAULT_PARCEL_FEATURES, fetchLocalityContext } from "../api/client";

export const ALL_LAND_TYPES = ["residential", "commercial", "agricultural"];

// Exact conversion factors to sq ft (backend/documents/compare.py does not perform unit conversion).
export const AREA_TO_SQFT_FACTORS = {
  sqft: 1.0,
  acre: 43560.0,
  cent: 435.6,
  ground: 2400.0,
  sqm: 10.7639,
};

export function convertAreaToSqft(value, unit) {
  if (value == null || Number.isNaN(Number(value))) {
    return null;
  }
  const normUnit = String(unit || "sqft").trim().toLowerCase();
  const factor = AREA_TO_SQFT_FACTORS[normUnit];
  if (!factor) {
    return null;
  }
  return Math.round(Number(value) * factor * 10) / 10;
}

export const DERIVED_24_FIELDS = [
  "latitude",
  "longitude",
  "dist_main_road_km",
  "dist_bus_stand_km",
  "dist_railway_km",
  "dist_hospital_km",
  "dist_school_km",
  "dist_commercial_hub_km",
  "dist_city_centre_km",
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
];

export const INT_DERIVED_FIELDS = new Set([
  "project_count_within_3km",
  "project_count_within_5km",
]);

export const STRING_DERIVED_FIELDS = new Set([
  "nearest_project_name",
  "nearest_project_category",
  "nearest_project_stage_as_of_date",
  "nearest_project_location_precision",
]);

/**
 * Shared hook for ValuationPanel and ExplanationPanel:
 * fetches GET /api/v1/localities/{id}/context, manages the 4 user inputs + 24 derived fields
 * with per-field overrides/resets, enforces allowed_land_types, and supports confirmed Patta autofill.
 */
export function useParcelLocationForm(localities = []) {
  const initialLocalityId =
    localities.length > 0 ? String(localities[0].locality_id) : "1";

  const [localityId, setLocalityId] = useState(initialLocalityId);
  const [context, setContext] = useState(null);
  const [contextLoading, setContextLoading] = useState(false);
  const [contextError, setContextError] = useState("");

  // User-only inputs
  const [landType, setLandType] = useState(DEFAULT_PARCEL_FEATURES.land_type);
  const [areaSqft, setAreaSqft] = useState(String(DEFAULT_PARCEL_FEATURES.area_sqft));
  const [roadWidthFt, setRoadWidthFt] = useState(String(DEFAULT_PARCEL_FEATURES.road_width_ft));

  // Manual overrides on any of the 24 auto-derived fields
  const [overrides, setOverrides] = useState({});
  const [autofillMessage, setAutofillMessage] = useState("");

  // Pending Patta autofill intent when switching locality asynchronously
  const pendingPattaRef = useRef(null);

  // Keep localityId synced if localities arrive after initial mount
  useEffect(() => {
    if (localities.length > 0) {
      const exists = localities.some((l) => String(l.locality_id) === String(localityId));
      if (!exists) {
        setLocalityId(String(localities[0].locality_id));
      }
    }
  }, [localities, localityId]);

  const applyPendingPattaIfAny = useCallback((ctxData) => {
    const pending = pendingPattaRef.current;
    if (!pending) {
      return false;
    }
    pendingPattaRef.current = null;

    const notes = [];
    if (pending.convertedArea != null) {
      setAreaSqft(String(pending.convertedArea));
      notes.push(
        `area ${pending.rawArea} ${pending.rawUnit} → ${pending.convertedArea} sq ft`
      );
    }

    const allowed = ctxData?.allowed_land_types || ALL_LAND_TYPES;
    const defaultType = ctxData?.default_land_type || "residential";
    if (pending.landClassification) {
      const lc = String(pending.landClassification).toLowerCase();
      if (allowed.includes(lc)) {
        setLandType(lc);
        notes.push(`land type "${lc}"`);
      } else {
        setLandType(defaultType);
        notes.push(
          `land type "${lc}" has no training data in ${ctxData?.locality_name || "this area"} — kept "${defaultType}"`
        );
      }
    } else {
      setLandType(defaultType);
    }

    setAutofillMessage(
      `Autofilled from confirmed Patta/Chitta #${pending.docId}` +
        (pending.localityName ? ` (${pending.localityName})` : "") +
        (notes.length > 0 ? `: ${notes.join("; ")}.` : ".")
    );
    return true;
  }, []);

  useEffect(() => {
    if (!localityId) {
      return;
    }
    let cancelled = false;
    setContextLoading(true);
    setContextError("");

    fetchLocalityContext(localityId)
      .then((data) => {
        if (cancelled) {
          return;
        }
        setContext(data);
        setOverrides({});

        const appliedPatta = applyPendingPattaIfAny(data);
        if (!appliedPatta) {
          setLandType(data.default_land_type || "residential");
          if (data.typical_area_sqft != null) {
            setAreaSqft(String(data.typical_area_sqft));
          }
          if (data.typical_road_width_ft != null) {
            setRoadWidthFt(String(data.typical_road_width_ft));
          }
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setContextError(err?.message || "Failed to load locality context.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setContextLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [localityId, applyPendingPattaIfAny]);

  const baseDerived = useMemo(() => {
    const src = context?.model_features || DEFAULT_PARCEL_FEATURES;
    const out = {};
    for (const field of DERIVED_24_FIELDS) {
      out[field] = src[field];
    }
    return out;
  }, [context]);

  const effectiveDerived = useMemo(
    () => ({ ...baseDerived, ...overrides }),
    [baseDerived, overrides]
  );

  const overriddenKeys = useMemo(() => new Set(Object.keys(overrides)), [overrides]);

  function handleLocalityChange(newLocalityId) {
    setAutofillMessage("");
    setLocalityId(String(newLocalityId));
  }

  function setDerivedOverride(field, value) {
    setOverrides((prev) => {
      const baseVal = baseDerived[field];
      if (String(value) === String(baseVal)) {
        const next = { ...prev };
        delete next[field];
        return next;
      }
      return { ...prev, [field]: value };
    });
  }

  function resetDerivedField(field) {
    setOverrides((prev) => {
      if (!(field in prev)) {
        return prev;
      }
      const next = { ...prev };
      delete next[field];
      return next;
    });
  }

  function resetAllOverrides() {
    setOverrides({});
  }

  function autofillFromConfirmedPatta(confirmedDoc) {
    if (!confirmedDoc || confirmedDoc.review_status !== "confirmed") {
      return;
    }
    const convertedArea =
      confirmedDoc.extracted_area_value != null
        ? convertAreaToSqft(
            confirmedDoc.extracted_area_value,
            confirmedDoc.extracted_area_unit
          )
        : null;

    const payload = {
      docId: confirmedDoc.id,
      localityName: confirmedDoc.locality_name,
      rawArea: confirmedDoc.extracted_area_value,
      rawUnit: confirmedDoc.extracted_area_unit || "sqft",
      convertedArea,
      landClassification: confirmedDoc.land_classification,
    };

    const targetLocId =
      confirmedDoc.locality_id != null ? String(confirmedDoc.locality_id) : null;

    if (targetLocId && targetLocId !== String(localityId)) {
      pendingPattaRef.current = payload;
      setLocalityId(targetLocId);
    } else {
      pendingPattaRef.current = payload;
      applyPendingPattaIfAny(context);
    }
  }

  function buildPredictPayload() {
    const selectedFromList = localities.find(
      (l) => String(l.locality_id) === String(localityId)
    );
    const payload = {
      locality_name:
        context?.locality_name ||
        selectedFromList?.locality_name ||
        DEFAULT_PARCEL_FEATURES.locality_name,
      zone_type:
        context?.zone_type ||
        selectedFromList?.zone_type ||
        DEFAULT_PARCEL_FEATURES.zone_type,
      land_type: landType,
      area_sqft: parseFloat(areaSqft),
      road_width_ft: parseFloat(roadWidthFt),
    };

    for (const field of DERIVED_24_FIELDS) {
      const rawVal = effectiveDerived[field];
      if (STRING_DERIVED_FIELDS.has(field)) {
        payload[field] = String(rawVal);
      } else if (INT_DERIVED_FIELDS.has(field)) {
        payload[field] = parseInt(rawVal, 10);
      } else {
        payload[field] = parseFloat(rawVal);
      }
    }

    return payload;
  }

  return {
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
    baseDerived,
    effectiveDerived,
    overriddenKeys,
    setDerivedOverride,
    resetDerivedField,
    resetAllOverrides,
    autofillFromConfirmedPatta,
    autofillMessage,
    buildPredictPayload,
  };
}
