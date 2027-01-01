/**
 * Shared plain-JS HTTP client for Madurai Land Price Intelligence.
 *
 * Features:
 * - Single base URL source (`VITE_API_BASE_URL` with `http://127.0.0.1:8001` default)
 * - Per-call timeout via `AbortController` (default 15s, overridable per request)
 * - Typed `ApiError` with stable `kind`:
 *     `offline` | `timeout` | `aborted` | `validation` | `client` | `server` | `parse`
 * - User-safe error messages that never expose raw `/api/...` paths
 * - Request ID extraction (`X-Request-Id` header or JSON `request_id`)
 * - Automatic retry (up to 2 retries with short backoff) ONLY for idempotent `GET`
 *   on `offline`, `timeout`, or `server` (5xx); never retries `POST`/`PATCH`
 * - In-flight de-duplication of identical `GET` requests (per-caller abort safe)
 * - Preserves `X-Admin-Key` and multipart `FormData` header behaviour
 */

export const DEFAULT_TIMEOUT_MS = 15_000;
export const SLOW_TIMEOUT_MS = 30_000;
export const DEFAULT_MAX_GET_RETRIES = 2;
export const DEFAULT_RETRY_BASE_DELAY_MS = 250;

export const ERROR_KINDS = Object.freeze({
  OFFLINE: "offline",
  TIMEOUT: "timeout",
  ABORTED: "aborted",
  VALIDATION: "validation",
  CLIENT: "client",
  SERVER: "server",
  PARSE: "parse",
});

const RAW_API_PATH_RE = /\/api(?:\/v\d+)?\/[A-Za-z0-9_\-/{}.?&=]+/g;

export function resolveApiBaseUrl(overrideBaseUrl) {
  if (typeof overrideBaseUrl === "string" && overrideBaseUrl.trim() !== "") {
    return overrideBaseUrl.trim().replace(/\/+$/, "");
  }
  const viteVal =
    typeof import.meta !== "undefined" &&
    import.meta.env &&
    import.meta.env.VITE_API_BASE_URL;
  const nodeVal =
    typeof process !== "undefined" &&
    process.env &&
    process.env.VITE_API_BASE_URL;
  const raw = viteVal || nodeVal || "http://127.0.0.1:8001";
  return String(raw).replace(/\/+$/, "");
}

export const API_BASE_URL = resolveApiBaseUrl();

let selectedCity = "madurai";
export function setApiCity(city) { selectedCity = city; }

export function sanitizeUserMessage(text, fallback = "Something went wrong. Please try again.") {
  if (!text || typeof text !== "string") {
    return fallback;
  }
  const stripped = text.replace(RAW_API_PATH_RE, "the server").replace(/\s{2,}/g, " ").trim();
  return stripped || fallback;
}

export class ApiError extends Error {
  constructor({
    kind,
    status = 0,
    message,
    requestId = null,
    detail = null,
    code = null,
    plot = null,
    fieldErrors = null,
    retryAfter = null,
  }) {
    const safeMsg = sanitizeUserMessage(message);
    super(safeMsg);
    this.name = "ApiError";
    this.kind = kind;
    this.status = status;
    this.userMessage = safeMsg;
    this.requestId = requestId || null;
    this.detail = detail;
    this.code = code;
    this.plot = plot;
    this.fieldErrors = fieldErrors;
    this.retryAfter = retryAfter;
    this.isNetworkError = kind === ERROR_KINDS.OFFLINE;
  }
}

export function buildAdminHeaders(adminKey) {
  if (typeof adminKey === "string" && adminKey.trim() !== "") {
    return { "X-Admin-Key": adminKey.trim() };
  }
  return {};
}

function extractRequestId(headers, parsedBody) {
  if (headers && typeof headers.get === "function") {
    const h = headers.get("x-request-id") || headers.get("X-Request-Id");
    if (h && String(h).trim()) {
      return String(h).trim();
    }
  }
  if (parsedBody && typeof parsedBody === "object" && typeof parsedBody.request_id === "string") {
    return parsedBody.request_id.trim() || null;
  }
  return null;
}

function isFormDataBody(body) {
  return typeof FormData !== "undefined" && body instanceof FormData;
}

function sleepMs(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function raceWithCallerSignal(promise, signal) {
  if (!signal) {
    return promise;
  }
  if (signal.aborted) {
    return Promise.reject(
      new ApiError({
        kind: ERROR_KINDS.ABORTED,
        status: 0,
        message: "Request was cancelled.",
      })
    );
  }
  return new Promise((resolve, reject) => {
    const onAbort = () => {
      reject(
        new ApiError({
          kind: ERROR_KINDS.ABORTED,
          status: 0,
          message: "Request was cancelled.",
        })
      );
    };
    signal.addEventListener("abort", onAbort, { once: true });
    promise.then(
      (val) => {
        signal.removeEventListener("abort", onAbort);
        resolve(val);
      },
      (err) => {
        signal.removeEventListener("abort", onAbort);
        reject(err);
      }
    );
  });
}

function buildHttpError(response, rawBody) {
  const status = response.status;
  let parsed = null;
  let detailMessage = "";
  let detailCode = null;
  let detailPlot = null;
  let fieldErrors = null;

  if (rawBody) {
    try {
      parsed = JSON.parse(rawBody);
      if (typeof parsed?.detail === "string") {
        detailMessage = parsed.detail;
      } else if (parsed?.detail && typeof parsed.detail === "object" && !Array.isArray(parsed.detail)) {
        detailCode = parsed.detail.code || null;
        detailPlot = parsed.detail.plot || null;
        detailMessage = parsed.detail.message || "";
      } else if (Array.isArray(parsed?.detail)) {
        fieldErrors = {};
        detailMessage = parsed.detail
          .map((item) => {
            const locParts = Array.isArray(item?.loc)
              ? item.loc.filter((p) => p !== "body" && p !== "query" && p !== "path")
              : [];
            const loc = locParts.join(".");
            const fieldKey = locParts.length > 0 ? String(locParts[locParts.length - 1]) : "";
            const msg = item?.msg || "Invalid value";
            if (fieldKey && !fieldErrors[fieldKey]) {
              fieldErrors[fieldKey] = msg;
            }
            return loc ? `${loc}: ${msg}` : msg;
          })
          .join("; ");
      }
    } catch {
      detailMessage = rawBody;
    }
  }

  const requestId = extractRequestId(response.headers, parsed);
  const retryAfterHeader =
    response.headers && typeof response.headers.get === "function"
      ? response.headers.get("Retry-After")
      : null;
  const retryAfterParsed =
    retryAfterHeader != null ? Number.parseInt(retryAfterHeader, 10) : Number.NaN;
  const retryAfter =
    !Number.isNaN(retryAfterParsed) && retryAfterParsed > 0 ? retryAfterParsed : null;

  let kind = ERROR_KINDS.CLIENT;
  let defaultMessage = "The request could not be completed.";
  if (status === 422) {
    kind = ERROR_KINDS.VALIDATION;
    defaultMessage = "Please check the entered values and try again.";
  } else if (status >= 500) {
    kind = ERROR_KINDS.SERVER;
    defaultMessage = "The server encountered a temporary problem. Please try again.";
  } else if (status === 401 || status === 403) {
    defaultMessage = "Authorization is required for this action.";
  } else if (status === 404) {
    defaultMessage = "The requested record was not found.";
  } else if (status === 429) {
    defaultMessage = "Please wait before running this action again.";
  }

  const message = sanitizeUserMessage(detailMessage || defaultMessage, defaultMessage);
  return new ApiError({
    kind,
    status,
    message,
    requestId,
    detail: detailMessage || response.statusText || defaultMessage,
    code: detailCode,
    plot: detailPlot,
    fieldErrors: fieldErrors && Object.keys(fieldErrors).length > 0 ? fieldErrors : null,
    retryAfter,
  });
}

export function createApiClient({
  baseUrl = API_BASE_URL,
  fetchImpl = (...args) => fetch(...args),
  defaultTimeoutMs = DEFAULT_TIMEOUT_MS,
  maxGetRetries = DEFAULT_MAX_GET_RETRIES,
  retryBaseDelayMs = DEFAULT_RETRY_BASE_DELAY_MS,
  isOnlineFn = () =>
    typeof navigator === "undefined" || navigator.onLine !== false,
} = {}) {
  const normalizedBase = resolveApiBaseUrl(baseUrl);
  const inFlightGets = new Map();

  async function executeSingleAttempt(url, method, headers, body, timeoutMs, directSignal) {
    if (directSignal?.aborted) {
      throw new ApiError({
        kind: ERROR_KINDS.ABORTED,
        status: 0,
        message: "Request was cancelled.",
      });
    }

    if (!isOnlineFn()) {
      throw new ApiError({
        kind: ERROR_KINDS.OFFLINE,
        status: 0,
        message: "You appear to be offline. Check your connection and try again.",
      });
    }

    const controller = new AbortController();
    let timedOut = false;
    let abortedByCaller = false;

    const onCallerAbort = () => {
      abortedByCaller = true;
      controller.abort();
    };
    if (directSignal) {
      directSignal.addEventListener("abort", onCallerAbort, { once: true });
    }

    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, timeoutMs);

    let response;
    try {
      const fetchInit = {
        method,
        headers,
        signal: controller.signal,
      };
      if (body !== undefined) {
        fetchInit.body = body;
      }
      response = await fetchImpl(url, fetchInit);
    } catch (err) {
      if (abortedByCaller || directSignal?.aborted) {
        throw new ApiError({
          kind: ERROR_KINDS.ABORTED,
          status: 0,
          message: "Request was cancelled.",
        });
      }
      if (timedOut) {
        throw new ApiError({
          kind: ERROR_KINDS.TIMEOUT,
          status: 0,
          message: "The server took too long to respond. Please try again.",
        });
      }
      throw new ApiError({
        kind: ERROR_KINDS.OFFLINE,
        status: 0,
        message: "Cannot reach the valuation server. Check that the backend is running.",
        detail: err?.message || "Network error",
      });
    } finally {
      clearTimeout(timer);
      if (directSignal) {
        directSignal.removeEventListener("abort", onCallerAbort);
      }
    }

    const rawBody = await response.text();
    if (!response.ok) {
      throw buildHttpError(response, rawBody);
    }

    if (!rawBody) {
      return null;
    }

    try {
      return JSON.parse(rawBody);
    } catch {
      throw new ApiError({
        kind: ERROR_KINDS.PARSE,
        status: response.status,
        message: "Received an unreadable response from the server.",
        requestId: extractRequestId(response.headers, null),
      });
    }
  }

  async function runWithRetry(url, method, headers, body, timeoutMs, directSignal) {
    const isIdempotentGet = method === "GET";
    const maxRetries = isIdempotentGet ? maxGetRetries : 0;
    let attempt = 0;

    while (true) {
      try {
        return await executeSingleAttempt(url, method, headers, body, timeoutMs, directSignal);
      } catch (err) {
        const retryable =
          isIdempotentGet &&
          attempt < maxRetries &&
          !directSignal?.aborted &&
          (err.kind === ERROR_KINDS.OFFLINE ||
            err.kind === ERROR_KINDS.TIMEOUT ||
            err.kind === ERROR_KINDS.SERVER);

        if (!retryable) {
          throw err;
        }
        const delay = retryBaseDelayMs * Math.pow(2, attempt);
        attempt += 1;
        if (delay > 0) {
          await sleepMs(delay);
        }
      }
    }
  }

  function request(path, options = {}) {
    const method = String(options.method || "GET").toUpperCase();
    const scopedPath = selectedCity === "madurai" ? path
      : `${path}${path.includes("?") ? "&" : "?"}city=${encodeURIComponent(selectedCity)}`;
    const url = `${normalizedBase}${scopedPath.startsWith("/") ? scopedPath : `/${scopedPath}`}`;
    const timeoutMs =
      typeof options.timeoutMs === "number" && options.timeoutMs > 0
        ? options.timeoutMs
        : defaultTimeoutMs;
    const callerSignal = options.signal || null;

    if (callerSignal?.aborted) {
      return Promise.reject(
        new ApiError({
          kind: ERROR_KINDS.ABORTED,
          status: 0,
          message: "Request was cancelled.",
        })
      );
    }

    let payloadBody = options.body;
    const hasJsonOption = Object.prototype.hasOwnProperty.call(options, "json");
    if (hasJsonOption) {
      payloadBody = JSON.stringify(options.json);
    }

    const shouldSetJsonHeader =
      payloadBody !== undefined && !isFormDataBody(payloadBody);

    const mergedHeaders = {
      ...(shouldSetJsonHeader ? { "Content-Type": "application/json" } : {}),
      ...(options.adminKey ? buildAdminHeaders(options.adminKey) : {}),
      ...(options.headers || {}),
    };

    if (method === "GET" && options.dedupe !== false) {
      const headerKey = Object.keys(mergedHeaders)
        .sort()
        .map((k) => `${k.toLowerCase()}:${mergedHeaders[k]}`)
        .join("|");
      const dedupeKey = `GET:${url}:${headerKey}`;

      let sharedPromise = inFlightGets.get(dedupeKey);
      if (!sharedPromise) {
        // Shared promise runs without binding to a single caller's signal so one unmounting
        // component does not cancel a sibling subscriber awaiting the same GET.
        sharedPromise = runWithRetry(url, method, mergedHeaders, undefined, timeoutMs, null).finally(
          () => {
            inFlightGets.delete(dedupeKey);
          }
        );
        inFlightGets.set(dedupeKey, sharedPromise);
      }
      return raceWithCallerSignal(sharedPromise, callerSignal);
    }

    return runWithRetry(url, method, mergedHeaders, payloadBody, timeoutMs, callerSignal);
  }

  return {
    baseUrl: normalizedBase,
    request,
    get(path, options = {}) {
      return request(path, { ...options, method: "GET" });
    },
    post(path, options = {}) {
      return request(path, { ...options, method: "POST" });
    },
    patch(path, options = {}) {
      return request(path, { ...options, method: "PATCH" });
    },
  };
}

export const apiClient = createApiClient();

import routeContract from "./routeContract.json" with { type: "json" };

export const ROUTE_CONTRACT = routeContract;

function callRoute(routeKey, params = {}, options = {}) {
  const entry = ROUTE_CONTRACT[routeKey];
  if (!entry) {
    throw new Error(`Unknown route contract key: ${routeKey}`);
  }
  const path = entry.path.replace(/\{([^}]+)\}/g, (_, name) => {
    if (!Object.prototype.hasOwnProperty.call(params, name)) {
      throw new Error(`Missing path param "${name}" for route "${routeKey}"`);
    }
    return encodeURIComponent(String(params[name]));
  });
  return apiClient.request(path, {
    ...options,
    method: entry.method,
  });
}

/** GET /api/health — extended additive status endpoint */
export async function fetchSystemStatus(options = {}) {
  const data = await callRoute("fetchSystemStatus", {}, {
    timeoutMs: 8_000,
    ...options,
  });
  return {
    status: data?.status || "degraded",
    dbConnected: Boolean(data?.db_connected),
    dbBackend: data?.db_backend || "unknown",
    environment: data?.environment || "unknown",
    modelLoaded: Boolean(data?.model_loaded),
    modelVariant: data?.model_variant || null,
    trainingDataOrigin: data?.training_data_origin || "unverified",
    serverTime: data?.server_time || null,
  };
}

/** GET /api/v1/localities — shared client version for pilot migration */
export async function fetchLocalitiesWithClient(options = {}) {
  return callRoute("fetchLocalitiesWithClient", {}, options);
}

/** GET /api/v1/infrastructure/projects — seeded & approved notice projects */
export async function fetchProjectsWithClient(options = {}) {
  return callRoute("fetchProjectsWithClient", {}, options);
}

/** GET /api/v1/localities/{locality_id}/brief — deterministic fact-only locality brief */
export async function fetchLocalityBriefWithClient(localityId, options = {}) {
  return callRoute("fetchLocalityBriefWithClient", { locality_id: localityId }, options);
}

/** GET /api/v1/localities/{locality_id}/context — auto-derived locality context */
export async function fetchLocalityContextWithClient(localityId, options = {}) {
  return callRoute("fetchLocalityContextWithClient", { locality_id: localityId }, options);
}

export function postPinValuationWithClient(payload, options = {}) {
  return callRoute("postPinValuationWithClient", {}, { json: payload, timeoutMs: 25000, ...options });
}

/** POST /api/v1/valuation/fair-price — unified estimate, range, guideline & SHAP */
export async function postFairPriceWithClient(payload, options = {}) {
  return callRoute("postFairPriceWithClient", {}, {
    json: payload,
    timeoutMs: 25_000,
    ...options,
  });
}

/** POST /api/v1/valuation/acquisition-cost — config-driven TN duty & fee breakdown */
export async function postAcquisitionCostWithClient(payload, options = {}) {
  return callRoute("postAcquisitionCostWithClient", {}, {
    json: payload,
    timeoutMs: 15_000,
    ...options,
  });
}

/** POST /api/v1/valuation/sensitivity — batched one-at-a-time sensitivity curve */
export async function postSensitivityWithClient(payload, options = {}) {
  return callRoute("postSensitivityWithClient", {}, {
    json: payload,
    timeoutMs: 15_000,
    ...options,
  });
}

/** POST /api/v1/valuation/compare — two-plot side-by-side comparison */
export async function postComparePlotsWithClient(payload, options = {}) {
  return callRoute("postComparePlotsWithClient", {}, {
    json: payload,
    timeoutMs: 15_000,
    ...options,
  });
}

/** POST /api/v1/simulation/scenarios — What-If v2 Low/Base/High scenario overlay */
export async function postInfraScenariosWithClient(payload, options = {}) {
  return callRoute("postInfraScenariosWithClient", {}, {
    json: payload,
    timeoutMs: 15_000,
    ...options,
  });
}

/** POST /api/v1/valuation/budget-finder — rank localities by budget on total cost */
export async function postBudgetFinderWithClient(payload, options = {}) {
  return callRoute("postBudgetFinderWithClient", {}, {
    json: payload,
    timeoutMs: 15_000,
    ...options,
  });
}

/** POST /api/v1/documents/upload — multipart patta/chitta OCR upload */
export async function uploadDocumentWithClient(file, userFields = {}, options = {}) {
  const formData = new FormData();
  formData.append("file", file);
  for (const key of ["user_locality", "user_survey_number", "user_area", "user_classification"]) {
    const val = userFields[key];
    if (val != null && String(val).trim() !== "") {
      formData.append(key, String(val).trim());
    }
  }
  return callRoute("uploadDocumentWithClient", {}, {
    body: formData,
    timeoutMs: 45_000,
    ...options,
  });
}

/** GET /api/v1/documents/{document_id} — fetch redacted document record */
export async function fetchDocumentWithClient(documentId, options = {}) {
  return callRoute("fetchDocumentWithClient", { document_id: documentId }, options);
}

/** POST /api/v1/documents/{document_id}/review — confirm or reject extracted document */
export async function reviewDocumentWithClient(documentId, action, options = {}) {
  const {
    confirmed_area_value,
    confirmed_area_unit,
    confirmed_survey_number,
    confirmed_locality_id,
    confirmed_land_classification,
    ...rest
  } = options;
  const payload = { action };
  if (confirmed_area_value != null && Number.isFinite(Number(confirmed_area_value)) && Number(confirmed_area_value) > 0) {
    payload.confirmed_area_value = Number(confirmed_area_value);
  }
  if (confirmed_area_unit) {
    payload.confirmed_area_unit = String(confirmed_area_unit).toLowerCase();
  }
  if (confirmed_survey_number != null && String(confirmed_survey_number).trim() !== "") {
    payload.confirmed_survey_number = String(confirmed_survey_number).trim();
  }
  if (confirmed_locality_id != null && String(confirmed_locality_id).trim() !== "") {
    payload.confirmed_locality_id = Number(confirmed_locality_id);
  }
  if (confirmed_land_classification != null && String(confirmed_land_classification).trim() !== "") {
    payload.confirmed_land_classification = String(confirmed_land_classification).trim().toLowerCase();
  }
  return callRoute("reviewDocumentWithClient", { document_id: documentId }, {
    json: payload,
    timeoutMs: 15_000,
    ...rest,
  });
}

/** POST /api/v1/documents/{document_id}/screen — rule-based consistency screening */
export async function screenDocumentWithClient(documentId, payload, options = {}) {
  return callRoute("screenDocumentWithClient", { document_id: documentId }, {
    json: payload,
    timeoutMs: 15_000,
    ...options,
  });
}

/** GET /api/v1/report/meta — printable report metadata & provenance */
export async function fetchReportMetaWithClient(options = {}) {
  return callRoute("fetchReportMetaWithClient", {}, options);
}

/** GET /api/v1/plan/rules — TNCDBR 2019 planning rules metadata */
export async function fetchPlanRulesWithClient(options = {}) {
  return callRoute("fetchPlanRulesWithClient", {}, options);
}

/** POST /api/v1/plan/envelope — Decimal rectangular buildable envelope */
export async function postPlanEnvelopeWithClient(payload, options = {}) {
  return callRoute("postPlanEnvelopeWithClient", {}, {
    json: payload,
    timeoutMs: 15_000,
    ...options,
  });
}
