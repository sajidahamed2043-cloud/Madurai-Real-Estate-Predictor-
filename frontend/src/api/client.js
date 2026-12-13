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
    let detailCode = null;
    let detailPlot = null;
    let fieldErrors = null;
    try {
      const parsed = JSON.parse(rawBody);
      if (typeof parsed.detail === "string") {
        detailMessage = parsed.detail;
      } else if (parsed.detail && typeof parsed.detail === "object" && !Array.isArray(parsed.detail)) {
        detailCode = parsed.detail.code || null;
        detailPlot = parsed.detail.plot || null;
        detailMessage = parsed.detail.message || JSON.stringify(parsed.detail);
      } else if (Array.isArray(parsed.detail)) {
        fieldErrors = {};
        detailMessage = parsed.detail
          .map((item) => {
            const locParts = Array.isArray(item.loc) ? item.loc : [];
            const loc = locParts.join(".");
            const fieldKey =
              locParts.length > 0 ? String(locParts[locParts.length - 1]) : "";
            const msg = item.msg || JSON.stringify(item);
            if (fieldKey && !fieldErrors[fieldKey]) {
              fieldErrors[fieldKey] = msg;
            }
            return loc ? `${loc}: ${msg}` : msg;
          })
          .join("; ");
      }
    } catch {
      // Keep raw response body if not JSON
    }
    const retryAfterHeader = response.headers.get("Retry-After");
    const retryAfterParsed =
      retryAfterHeader != null ? Number.parseInt(retryAfterHeader, 10) : NaN;
    const err = new Error(`HTTP ${response.status}: ${detailMessage || response.statusText}`);
    err.status = response.status;
    err.detail = detailMessage || response.statusText;
    if (detailCode) {
      err.code = detailCode;
    }
    if (detailPlot) {
      err.plot = detailPlot;
    }
    if (fieldErrors && Object.keys(fieldErrors).length > 0) {
      err.fieldErrors = fieldErrors;
    }
    if (!Number.isNaN(retryAfterParsed) && retryAfterParsed > 0) {
      err.retryAfter = retryAfterParsed;
    }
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
  const { headers: optionHeaders, ...restOptions } = options;
  const mergedHeaders = {
    ...(restOptions.body !== undefined ? { "Content-Type": "application/json" } : {}),
    ...(optionHeaders || {}),
  };
  const response = await performFetch(url, {
    ...restOptions,
    headers: mergedHeaders,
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

/** POST /api/v1/valuation/pin */
export async function valuatePin(pinPayload) {
  return requestJson("/api/v1/valuation/pin", {
    method: "POST",
    body: JSON.stringify(pinPayload),
  });
}

/** POST /api/v1/valuation/compare */
export async function comparePlots(comparePayload) {
  return requestJson("/api/v1/valuation/compare", {
    method: "POST",
    body: JSON.stringify(comparePayload),
  });
}

/** GET /api/v1/report/meta */
export async function fetchReportMeta() {
  return requestJson("/api/v1/report/meta", { method: "GET" });
}

/** POST /api/v1/simulation/infra-uplift */
export async function simulateInfraUplift(simPayload) {
  return requestJson("/api/v1/simulation/infra-uplift", {
    method: "POST",
    body: JSON.stringify(simPayload),
  });
}

/** POST /api/v1/simulation/scenarios (What-If v2) */
export async function simulateInfraScenarios(scenarioPayload) {
  return requestJson("/api/v1/simulation/scenarios", {
    method: "POST",
    body: JSON.stringify(scenarioPayload),
  });
}

function buildAdminHeaders(adminKey) {
  if (typeof adminKey === "string" && adminKey.trim() !== "") {
    return { "X-Admin-Key": adminKey.trim() };
  }
  return {};
}

/** GET /api/v1/infrastructure/projects */
export async function fetchSeededProjects(localityId = null) {
  const qs =
    localityId != null && String(localityId).trim() !== ""
      ? `?locality_id=${encodeURIComponent(localityId)}`
      : "";
  return requestJson(`/api/v1/infrastructure/projects${qs}`, { method: "GET" });
}

/** GET /api/v1/infrastructure/notices */
export async function fetchInfrastructureNotices({
  reviewStatus = "pending",
  includeSample = false,
  localityId = null,
  limit = 20,
  offset = 0,
} = {}) {
  const params = new URLSearchParams();
  params.set("review_status", reviewStatus);
  params.set("include_sample", includeSample ? "true" : "false");
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  if (localityId != null && String(localityId).trim() !== "") {
    params.set("locality_id", String(localityId));
  }
  return requestJson(`/api/v1/infrastructure/notices?${params.toString()}`, {
    method: "GET",
  });
}

/** GET /api/v1/infrastructure/notices/{id} */
export async function fetchInfrastructureNotice(noticeId) {
  return requestJson(`/api/v1/infrastructure/notices/${encodeURIComponent(noticeId)}`, {
    method: "GET",
  });
}

/** POST /api/v1/infrastructure/notices */
export async function createManualNotice(payload, adminKey = "") {
  return requestJson("/api/v1/infrastructure/notices", {
    method: "POST",
    headers: buildAdminHeaders(adminKey),
    body: JSON.stringify(payload),
  });
}

/** PATCH /api/v1/infrastructure/notices/{id} */
export async function patchInfrastructureNotice(noticeId, payload, adminKey = "") {
  return requestJson(`/api/v1/infrastructure/notices/${encodeURIComponent(noticeId)}`, {
    method: "PATCH",
    headers: buildAdminHeaders(adminKey),
    body: JSON.stringify(payload),
  });
}

/** POST /api/v1/infrastructure/notices/{id}/approve */
export async function approveInfrastructureNotice(noticeId, adminKey = "") {
  return requestJson(
    `/api/v1/infrastructure/notices/${encodeURIComponent(noticeId)}/approve`,
    {
      method: "POST",
      headers: buildAdminHeaders(adminKey),
    }
  );
}

/** POST /api/v1/infrastructure/notices/{id}/reject */
export async function rejectInfrastructureNotice(noticeId, adminKey = "") {
  return requestJson(
    `/api/v1/infrastructure/notices/${encodeURIComponent(noticeId)}/reject`,
    {
      method: "POST",
      headers: buildAdminHeaders(adminKey),
    }
  );
}

/** GET /api/v1/infrastructure/scrape/runs */
export async function fetchScrapeRuns(limit = 10) {
  return requestJson(`/api/v1/infrastructure/scrape/runs?limit=${encodeURIComponent(limit)}`, {
    method: "GET",
  });
}

/** POST /api/v1/infrastructure/scrape/run */
export async function triggerScrapeRun({ dryRun = false } = {}, adminKey = "") {
  return requestJson("/api/v1/infrastructure/scrape/run", {
    method: "POST",
    headers: buildAdminHeaders(adminKey),
    body: JSON.stringify({ dry_run: Boolean(dryRun) }),
  });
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

/** POST /api/v1/documents/{id}/screen */
export async function screenDocument(id, payload) {
  return requestJson(`/api/v1/documents/${encodeURIComponent(id)}/screen`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
