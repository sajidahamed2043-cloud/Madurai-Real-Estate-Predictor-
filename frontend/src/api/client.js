/**
 * Fetch-based API client for Madurai Land Price Intelligence (/api/v1).
 * Throws an Error containing HTTP status and response body on any non-2xx response.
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

async function requestJson(path, options = {}) {
  const url = `${API_BASE_URL}${path}`;
  const response = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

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
    throw new Error(`HTTP ${response.status}: ${detailMessage || response.statusText}`);
  }

  return rawBody ? JSON.parse(rawBody) : null;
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
