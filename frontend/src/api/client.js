/**
 * Fetch-based API client for Madurai Land Price Intelligence (/api/v1).
 * Throws an Error with `.status` and backend detail message on any non-2xx response,
 * or a clear reachability error when the backend cannot be contacted.
 */

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8001"
).replace(/\/+$/, "");

export const DEFAULT_PARCEL_FEATURES = {
  locality_name: "Simmakkal",
  zone_type: "core",
  land_type: "commercial",
  nearest_project_name: "Madurai Metro Rail Corridor Phase 1",
  nearest_project_category: "metro",
  nearest_project_stage_as_of_date: "approved",
  nearest_project_location_precision: "corridor_waypoint",
  latitude: 9.9277,
  longitude: 78.1158,
  area_sqft: 904.8,
  road_width_ft: 40.0,
  dist_main_road_km: 0.984,
  dist_bus_stand_km: 1.379,
  dist_railway_km: 1.5949,
  dist_hospital_km: 1.0359,
  dist_school_km: 0.6965,
  dist_commercial_hub_km: 0.984,
  dist_city_centre_km: 0.984,
  nearest_project_distance_km: 1.1264,
  nearest_project_stage_weight: 0.4,
  nearest_project_weighted_influence: 0.2277,
  project_count_within_3km: 5,
  project_count_within_5km: 6,
  weighted_influence_within_3km: 1.6039,
  weighted_influence_within_5km: 1.6209,
  dist_nearest_metro_km: 1.1264,
  dist_nearest_ring_road_km: 7.2978,
  dist_nearest_it_park_km: 5.8873,
  dist_nearest_hospital_project_km: 12.0262,
};

async function parseResponse(response) {
  const rawBody = await response.text();
  if (!response.ok) {
    let detailMessage = rawBody;
    try {
      const parsed = JSON.parse(rawBody);
      if (typeof parsed.detail === "string") {
        detailMessage = parsed.detail;
      } else if (Array.isArray(parsed.detail)) {
        detailMessage = parsed.detail
          .map((item) => {
            const loc = Array.isArray(item.loc) ? item.loc.join(".") : "";
            return loc ? `${loc}: ${item.msg}` : item.msg || JSON.stringify(item);
          })
          .join("; ");
      }
    } catch {
      // Keep raw response body if not JSON
    }
    const err = new Error(`HTTP ${response.status}: ${detailMessage || response.statusText}`);
    err.status = response.status;
    err.detail = detailMessage || response.statusText;
    throw err;
  }

  return rawBody ? JSON.parse(rawBody) : null;
}

async function performFetch(url, options) {
  try {
    return await fetch(url, options);
  } catch (networkErr) {
    const err = new Error(
      `Backend unreachable at ${API_BASE_URL} (${networkErr?.message || "network error"}). Confirm the FastAPI server is running.`
    );
    err.status = 0;
    err.isNetworkError = true;
    throw err;
  }
}

async function requestJson(path, options = {}) {
  const url = `${API_BASE_URL}${path}`;
  const response = await performFetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });
  return parseResponse(response);
}

/** GET /api/health */
export async function fetchHealthStatus() {
  const data = await requestJson("/api/health", { method: "GET" });
  return {
    status: data?.status || "unknown",
    dbConnected: Boolean(data?.db_connected),
    dbBackend: data?.db_backend || "unknown",
  };
}

/** GET /api/v1/localities */
export async function fetchLocalities() {
  return requestJson("/api/v1/localities", { method: "GET" });
}

/** GET /api/v1/localities/{id}/context */
export async function fetchLocalityContext(localityId) {
  return requestJson(`/api/v1/localities/${encodeURIComponent(localityId)}/context`, {
    method: "GET",
  });
}

/** POST /api/v1/valuation/predict */
export async function predictValuation(parcelFeatures) {
  return requestJson("/api/v1/valuation/predict", {
    method: "POST",
    body: JSON.stringify(parcelFeatures),
  });
}

/** POST /api/v1/valuation/fair-price */
export async function checkFairPrice(fairPricePayload) {
  return requestJson("/api/v1/valuation/fair-price", {
    method: "POST",
    body: JSON.stringify(fairPricePayload),
  });
}

/** POST /api/v1/simulation/infra-uplift */
export async function simulateInfraUplift(simPayload) {
  return requestJson("/api/v1/simulation/infra-uplift", {
    method: "POST",
    body: JSON.stringify(simPayload),
  });
}

/** GET /api/v1/infrastructure/projects */
export async function fetchSeededProjects() {
  return requestJson("/api/v1/infrastructure/projects", { method: "GET" });
}

/** POST /api/v1/documents/upload (multipart/form-data) */
export async function uploadDocument(file, optionalFields = {}) {
  const formData = new FormData();
  formData.append("file", file);

  const fieldMap = {
    user_locality: optionalFields.user_locality,
    user_survey_number: optionalFields.user_survey_number,
    user_area: optionalFields.user_area,
    user_classification: optionalFields.user_classification,
  };
  for (const [key, val] of Object.entries(fieldMap)) {
    if (val != null && String(val).trim() !== "") {
      formData.append(key, String(val).trim());
    }
  }

  // Do NOT set Content-Type manually so the browser injects the multipart boundary.
  const url = `${API_BASE_URL}/api/v1/documents/upload`;
  const response = await performFetch(url, {
    method: "POST",
    body: formData,
  });
  return parseResponse(response);
}

/** GET /api/v1/documents/{id} */
export async function fetchDocument(id) {
  return requestJson(`/api/v1/documents/${encodeURIComponent(id)}`, { method: "GET" });
}

/** POST /api/v1/documents/{id}/review */
export async function reviewDocument(id, action) {
  return requestJson(`/api/v1/documents/${encodeURIComponent(id)}/review`, {
    method: "POST",
    body: JSON.stringify({ action }),
  });
}
