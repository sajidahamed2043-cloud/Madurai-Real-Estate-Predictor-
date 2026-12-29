import { apiClient } from "./httpClient";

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
  return apiClient.request(`/api/v1/infrastructure/projects${qs}`, { method: "GET" });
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
  return apiClient.request(`/api/v1/infrastructure/notices?${params.toString()}`, {
    method: "GET",
  });
}

/** GET /api/v1/infrastructure/notices/{id} */
export async function fetchInfrastructureNotice(noticeId) {
  return apiClient.request(`/api/v1/infrastructure/notices/${encodeURIComponent(noticeId)}`, {
    method: "GET",
  });
}

/** POST /api/v1/infrastructure/notices */
export async function createManualNotice(payload, adminKey = "") {
  return apiClient.request("/api/v1/infrastructure/notices", {
    method: "POST",
    headers: buildAdminHeaders(adminKey),
    body: JSON.stringify(payload),
  });
}

/** PATCH /api/v1/infrastructure/notices/{id} */
export async function patchInfrastructureNotice(noticeId, payload, adminKey = "") {
  return apiClient.request(`/api/v1/infrastructure/notices/${encodeURIComponent(noticeId)}`, {
    method: "PATCH",
    headers: buildAdminHeaders(adminKey),
    body: JSON.stringify(payload),
  });
}

/** POST /api/v1/infrastructure/notices/{id}/approve */
export async function approveInfrastructureNotice(noticeId, adminKey = "") {
  return apiClient.request(
    `/api/v1/infrastructure/notices/${encodeURIComponent(noticeId)}/approve`,
    {
      method: "POST",
      headers: buildAdminHeaders(adminKey),
    }
  );
}

/** POST /api/v1/infrastructure/notices/{id}/reject */
export async function rejectInfrastructureNotice(noticeId, adminKey = "") {
  return apiClient.request(
    `/api/v1/infrastructure/notices/${encodeURIComponent(noticeId)}/reject`,
    {
      method: "POST",
      headers: buildAdminHeaders(adminKey),
    }
  );
}

/** GET /api/v1/infrastructure/scrape/runs */
export async function fetchScrapeRuns(limit = 10) {
  return apiClient.request(`/api/v1/infrastructure/scrape/runs?limit=${encodeURIComponent(limit)}`, {
    method: "GET",
  });
}

/** POST /api/v1/infrastructure/scrape/run */
export async function triggerScrapeRun({ dryRun = false } = {}, adminKey = "") {
  return apiClient.request("/api/v1/infrastructure/scrape/run", {
    method: "POST",
    headers: buildAdminHeaders(adminKey),
    body: JSON.stringify({ dry_run: Boolean(dryRun) }),
  });
}

