import assert from "node:assert/strict";
import test from "node:test";
import {
  ApiError,
  ERROR_KINDS,
  ROUTE_CONTRACT,
  fetchDocumentWithClient,
  fetchLocalitiesWithClient,
  fetchLocalityBriefWithClient,
  fetchLocalityContextWithClient,
  fetchPlanRulesWithClient,
  fetchProjectsWithClient,
  fetchReportMetaWithClient,
  fetchSystemStatus,
  postAcquisitionCostWithClient,
  postBudgetFinderWithClient,
  postComparePlotsWithClient,
  postFairPriceWithClient,
  postPinValuationWithClient,
  postInfraScenariosWithClient,
  postPlanEnvelopeWithClient,
  postSensitivityWithClient,
  reviewDocumentWithClient,
  screenDocumentWithClient,
  uploadDocumentWithClient,
} from "../httpClient.js";

function makeResponse({
  ok = true,
  status = 200,
  statusText = "OK",
  body = "",
  headers = {},
} = {}) {
  const normalized = {};
  for (const [k, v] of Object.entries(headers)) {
    normalized[k.toLowerCase()] = String(v);
  }
  return {
    ok,
    status,
    statusText,
    headers: {
      get(name) {
        return normalized[String(name).toLowerCase()] ?? null;
      },
    },
    async text() {
      return typeof body === "string" ? body : JSON.stringify(body);
    },
  };
}

async function withMockedFetch(mockFn, run) {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = mockFn;
  try {
    return await run();
  } finally {
    globalThis.fetch = originalFetch;
  }
}

test("postFairPriceWithClient sends POST JSON body verbatim with Content-Type header and no extra keys", async () => {
  let seenUrl = null;
  let seenInit = null;
  const payload = {
    locality_name: "Simmakkal",
    zone_type: "core",
    land_type: "residential",
    area_sqft: 1500,
    road_width_ft: 30,
  };

  const mockReply = { predicted_price_per_sqft: 9450, verdict: null };

  const result = await withMockedFetch(
    async (url, init) => {
      seenUrl = url;
      seenInit = init;
      return makeResponse({ status: 200, body: mockReply });
    },
    () => postFairPriceWithClient(payload)
  );

  assert.equal(seenInit.method, "POST");
  assert.ok(
    seenUrl.endsWith("/api/v1/valuation/fair-price"),
    `Unexpected URL: ${seenUrl}`
  );
  assert.equal(seenInit.headers["Content-Type"], "application/json");
  assert.equal(typeof seenInit.body, "string", "POST body must be a JSON string, not an object");
  assert.deepEqual(JSON.parse(seenInit.body), payload);
  assert.equal(Object.prototype.hasOwnProperty.call(JSON.parse(seenInit.body), "asking_price_per_sqft"), false);
  assert.equal(Object.prototype.hasOwnProperty.call(JSON.parse(seenInit.body), "tolerance_pct"), false);
  assert.deepEqual(result, mockReply);
});

test("postFairPriceWithClient maps 422 validation errors with fieldErrors and strips raw paths", async () => {
  await withMockedFetch(
    async () =>
      makeResponse({
        ok: false,
        status: 422,
        statusText: "Unprocessable Entity",
        headers: { "X-Request-Id": "req-fp-422" },
        body: {
          detail: [
            { loc: ["body", "asking_price_per_sqft"], msg: "Input should be greater than 0" },
          ],
        },
      }),
    () =>
      assert.rejects(
        () => postFairPriceWithClient({ area_sqft: 1500, asking_price_per_sqft: -1 }),
        (err) => {
          assert.ok(err instanceof ApiError);
          assert.equal(err.kind, ERROR_KINDS.VALIDATION);
          assert.equal(err.status, 422);
          assert.equal(err.requestId, "req-fp-422");
          assert.deepEqual(err.fieldErrors, {
            asking_price_per_sqft: "Input should be greater than 0",
          });
          assert.ok(!err.message.includes("/api/v1/"));
          return true;
        }
      )
  );
});

test("fetchLocalityContextWithClient sends GET with no body and URL-encodes localityId", async () => {
  let seenUrl = null;
  let seenInit = null;

  const data = await withMockedFetch(
    async (url, init) => {
      seenUrl = url;
      seenInit = init;
      return makeResponse({
        status: 200,
        body: { locality_id: 6, locality_name: "Anna Nagar" },
      });
    },
    () => fetchLocalityContextWithClient("6")
  );

  assert.equal(seenInit.method, "GET");
  assert.equal(seenInit.body, undefined);
  assert.ok(
    seenUrl.endsWith("/api/v1/localities/6/context"),
    `Unexpected URL: ${seenUrl}`
  );
  assert.deepEqual(data, { locality_id: 6, locality_name: "Anna Nagar" });
});

test("fetchLocalityContextWithClient maps 404 client errors cleanly", async () => {
  await withMockedFetch(
    async () =>
      makeResponse({
        ok: false,
        status: 404,
        statusText: "Not Found",
        body: { detail: "Locality #999 not found." },
      }),
    () =>
      assert.rejects(
        () => fetchLocalityContextWithClient(999),
        (err) => {
          assert.ok(err instanceof ApiError);
          assert.equal(err.kind, ERROR_KINDS.CLIENT);
          assert.equal(err.status, 404);
          return true;
        }
      )
  );
});

test("fetchLocalitiesWithClient sends GET with no body and maps 500 server errors", async () => {
  let seenUrl = null;
  let seenInit = null;

  const data = await withMockedFetch(
    async (url, init) => {
      seenUrl = url;
      seenInit = init;
      return makeResponse({ status: 200, body: { localities: [] } });
    },
    () => fetchLocalitiesWithClient()
  );

  assert.equal(seenInit.method, "GET");
  assert.equal(seenInit.body, undefined);
  assert.ok(seenUrl.endsWith("/api/v1/localities"), `Unexpected URL: ${seenUrl}`);
  assert.deepEqual(data, { localities: [] });

  await withMockedFetch(
    async () =>
      makeResponse({
        ok: false,
        status: 500,
        statusText: "Internal Server Error",
        headers: { "X-Request-Id": "req-loc-500" },
        body: { detail: "Database error" },
      }),
    () =>
      assert.rejects(
        () => fetchLocalitiesWithClient({ retries: 0 }),
        (err) => {
          assert.ok(err instanceof ApiError);
          assert.equal(err.kind, ERROR_KINDS.SERVER);
          assert.equal(err.status, 500);
          assert.equal(err.requestId, "req-loc-500");
          return true;
        }
      )
  );
});

test("fetchSystemStatus sends GET with no body and normalizes status payload safely", async () => {
  let seenUrl = null;
  let seenInit = null;

  const status = await withMockedFetch(
    async (url, init) => {
      seenUrl = url;
      seenInit = init;
      return makeResponse({
        status: 200,
        body: {
          status: "ok",
          db_connected: true,
          db_backend: "sqlite",
          environment: "development",
          model_loaded: true,
          model_variant: "no_locality",
          training_data_origin: "synthetic",
          server_time: "2026-12-19T06:40:00Z",
        },
      });
    },
    () => fetchSystemStatus()
  );

  assert.equal(seenInit.method, "GET");
  assert.equal(seenInit.body, undefined);
  assert.ok(seenUrl.endsWith("/api/health"), `Unexpected URL: ${seenUrl}`);
  assert.deepEqual(status, {
    status: "ok",
    dbConnected: true,
    dbBackend: "sqlite",
    environment: "development",
    modelLoaded: true,
    modelVariant: "no_locality",
    trainingDataOrigin: "synthetic",
    serverTime: "2026-12-19T06:40:00Z",
  });
});

test("postAcquisitionCostWithClient sends POST JSON body verbatim with Content-Type header and no extra keys", async () => {
  let seenUrl = null;
  let seenInit = null;
  const payload = { price_per_sqft: 5000, area_sqft: 1000 };
  const mockReply = { configured: true, stamp_duty_amount: 350000, registration_fee_amount: 100000 };

  const result = await withMockedFetch(
    async (url, init) => {
      seenUrl = url;
      seenInit = init;
      return makeResponse({ status: 200, body: mockReply });
    },
    () => postAcquisitionCostWithClient(payload)
  );

  assert.equal(seenInit.method, "POST");
  assert.ok(seenUrl.endsWith("/api/v1/valuation/acquisition-cost"), `Unexpected URL: ${seenUrl}`);
  assert.equal(seenInit.headers["Content-Type"], "application/json");
  assert.equal(typeof seenInit.body, "string");
  assert.deepEqual(JSON.parse(seenInit.body), payload);
  assert.equal(Object.prototype.hasOwnProperty.call(JSON.parse(seenInit.body), "guideline_value_per_sqft"), false);
  assert.deepEqual(result, mockReply);
});

test("postAcquisitionCostWithClient maps 422 field errors cleanly", async () => {
  await withMockedFetch(
    async () =>
      makeResponse({
        ok: false,
        status: 422,
        statusText: "Unprocessable Entity",
        headers: { "X-Request-Id": "req-acq-422" },
        body: {
          detail: [{ loc: ["body", "price_per_sqft"], msg: "Input should be greater than 0" }],
        },
      }),
    () =>
      assert.rejects(
        () => postAcquisitionCostWithClient({ price_per_sqft: 0, area_sqft: 1000 }),
        (err) => {
          assert.ok(err instanceof ApiError);
          assert.equal(err.kind, ERROR_KINDS.VALIDATION);
          assert.equal(err.status, 422);
          assert.equal(err.requestId, "req-acq-422");
          assert.deepEqual(err.fieldErrors, { price_per_sqft: "Input should be greater than 0" });
          return true;
        }
      )
  );
});

test("postSensitivityWithClient sends POST JSON body verbatim with Content-Type header and no extra keys", async () => {
  let seenUrl = null;
  let seenInit = null;
  const payload = { locality_name: "Simmakkal", area_sqft: 1500, road_width_ft: 30, vary: "road_width" };
  const mockReply = { vary: "road_width", points: [] };

  const result = await withMockedFetch(
    async (url, init) => {
      seenUrl = url;
      seenInit = init;
      return makeResponse({ status: 200, body: mockReply });
    },
    () => postSensitivityWithClient(payload)
  );

  assert.equal(seenInit.method, "POST");
  assert.ok(seenUrl.endsWith("/api/v1/valuation/sensitivity"), `Unexpected URL: ${seenUrl}`);
  assert.equal(seenInit.headers["Content-Type"], "application/json");
  assert.equal(typeof seenInit.body, "string");
  assert.deepEqual(JSON.parse(seenInit.body), payload);
  assert.deepEqual(result, mockReply);
});

test("fetchProjectsWithClient sends GET with no body and maps 500 server errors cleanly (09 fallback)", async () => {
  let seenUrl = null;
  let seenInit = null;

  const okReply = { projects: [{ name: "Metro Phase 1", locality_id: 18 }] };
  const result = await withMockedFetch(
    async (url, init) => {
      seenUrl = url;
      seenInit = init;
      return makeResponse({ status: 200, body: okReply });
    },
    () => fetchProjectsWithClient({ retries: 0 })
  );

  assert.equal(seenInit.method, "GET");
  assert.equal(seenInit.body, undefined);
  assert.ok(seenUrl.endsWith("/api/v1/infrastructure/projects"), `Unexpected URL: ${seenUrl}`);
  assert.deepEqual(result, okReply);

  await withMockedFetch(
    async () =>
      makeResponse({
        ok: false,
        status: 500,
        statusText: "Internal Server Error",
        headers: { "x-request-id": "req-proj-500" },
        body: { detail: "Simulated projects failure" },
      }),
    () =>
      assert.rejects(
        () => fetchProjectsWithClient({ retries: 0 }),
        (err) => {
          assert.ok(err instanceof ApiError);
          assert.equal(err.kind, ERROR_KINDS.SERVER);
          assert.equal(err.status, 500);
          assert.equal(err.requestId, "req-proj-500");
          return true;
        }
      )
  );
});

test("reviewDocumentWithClient sends POST JSON { action } to /documents/{id}/review", async () => {
  let seenUrl = null;
  let seenInit = null;
  const mockReply = { id: 2, review_status: "confirmed" };

  const result = await withMockedFetch(
    async (url, init) => {
      seenUrl = url;
      seenInit = init;
      return makeResponse({ status: 200, body: mockReply });
    },
    () => reviewDocumentWithClient(2, "confirm")
  );

  assert.equal(seenInit.method, "POST");
  assert.ok(seenUrl.endsWith("/api/v1/documents/2/review"), `Unexpected URL: ${seenUrl}`);
  assert.equal(seenInit.headers["Content-Type"], "application/json");
  assert.deepEqual(JSON.parse(seenInit.body), { action: "confirm" });
  assert.deepEqual(result, mockReply);
});

test("screenDocumentWithClient sends POST JSON payload and fetchReportMetaWithClient sends GET", async () => {
  let seenUrl = null;
  let seenInit = null;
  const screenPayload = { locality_id: 1, land_type: "residential", area_sqft: 1500 };
  await withMockedFetch(
    async (url, init) => {
      seenUrl = url;
      seenInit = init;
      return makeResponse({ status: 200, body: { document_id: 2, checks: [] } });
    },
    () => screenDocumentWithClient(2, screenPayload)
  );
  assert.equal(seenInit.method, "POST");
  assert.ok(seenUrl.endsWith("/api/v1/documents/2/screen"), `Unexpected URL: ${seenUrl}`);
  assert.deepEqual(JSON.parse(seenInit.body), screenPayload);

  await withMockedFetch(
    async (url, init) => {
      seenUrl = url;
      seenInit = init;
      return makeResponse({ status: 200, body: { app_name: "Madurai" } });
    },
    () => fetchReportMetaWithClient()
  );
  assert.equal(seenInit.method, "GET");
  assert.equal(seenInit.body, undefined);
  assert.ok(seenUrl.endsWith("/api/v1/report/meta"), `Unexpected URL: ${seenUrl}`);
});

test("uploadDocumentWithClient sends multipart FormData with file field and NO JSON content-type header", async () => {
  let seenUrl = null;
  let seenInit = null;
  const fakeFile = new Blob(["SAMPLE"], { type: "image/png" });

  await withMockedFetch(
    async (url, init) => {
      seenUrl = url;
      seenInit = init;
      return makeResponse({ status: 201, body: { id: 1, review_status: "pending" } });
    },
    () => uploadDocumentWithClient(fakeFile, { user_locality: "Simmakkal", user_area: "" })
  );

  assert.equal(seenInit.method, ROUTE_CONTRACT.uploadDocumentWithClient.method);
  assert.ok(seenUrl.endsWith(ROUTE_CONTRACT.uploadDocumentWithClient.path));
  assert.ok(seenInit.body instanceof FormData, "upload body must be FormData");
  assert.ok(seenInit.body.has("file"), "FormData must contain field 'file'");
  assert.equal(seenInit.body.get("user_locality"), "Simmakkal");
  assert.equal(seenInit.body.has("user_area"), false, "empty optional fields must be omitted");
  const ctHeader = seenInit.headers?.["Content-Type"] ?? seenInit.headers?.["content-type"];
  assert.equal(ctHeader, undefined, "multipart upload must NOT set Content-Type: application/json");
});

test("fetchDocumentWithClient sends GET with no body to encoded document path", async () => {
  let seenUrl = null;
  let seenInit = null;

  await withMockedFetch(
    async (url, init) => {
      seenUrl = url;
      seenInit = init;
      return makeResponse({ status: 200, body: { id: 42 } });
    },
    () => fetchDocumentWithClient(42)
  );

  assert.equal(seenInit.method, ROUTE_CONTRACT.fetchDocumentWithClient.method);
  assert.equal(seenInit.body, undefined);
  assert.ok(seenUrl.endsWith("/api/v1/documents/42"));
});

test("routeContract.json matches every httpClient wrapper's method and path", async () => {
  const calls = [
    ["fetchSystemStatus", () => fetchSystemStatus(), "/api/health"],
    ["fetchLocalitiesWithClient", () => fetchLocalitiesWithClient(), "/api/v1/localities"],
    ["fetchProjectsWithClient", () => fetchProjectsWithClient(), "/api/v1/infrastructure/projects"],
    ["fetchLocalityBriefWithClient", () => fetchLocalityBriefWithClient(3), "/api/v1/localities/3/brief"],
    ["fetchLocalityContextWithClient", () => fetchLocalityContextWithClient(3), "/api/v1/localities/3/context"],
    ["postPinValuationWithClient", () => postPinValuationWithClient({ lat: 9.9252, lng: 78.1198, area_sqft: 1500, land_type: "residential" }), "/api/v1/valuation/pin"],
    ["postFairPriceWithClient", () => postFairPriceWithClient({ area_sqft: 1500 }), "/api/v1/valuation/fair-price"],
    ["postAcquisitionCostWithClient", () => postAcquisitionCostWithClient({ area_sqft: 1500 }), "/api/v1/valuation/acquisition-cost"],
    ["postSensitivityWithClient", () => postSensitivityWithClient({ vary: "road_width" }), "/api/v1/valuation/sensitivity"],
    ["postComparePlotsWithClient", () => postComparePlotsWithClient({}), "/api/v1/valuation/compare"],
    ["postInfraScenariosWithClient", () => postInfraScenariosWithClient({}), "/api/v1/simulation/scenarios"],
    ["postBudgetFinderWithClient", () => postBudgetFinderWithClient({}), "/api/v1/valuation/budget-finder"],
    ["uploadDocumentWithClient", () => uploadDocumentWithClient(new Blob(["x"])), "/api/v1/documents/upload"],
    ["fetchDocumentWithClient", () => fetchDocumentWithClient(7), "/api/v1/documents/7"],
    ["reviewDocumentWithClient", () => reviewDocumentWithClient(7, "confirm"), "/api/v1/documents/7/review"],
    ["screenDocumentWithClient", () => screenDocumentWithClient(7, {}), "/api/v1/documents/7/screen"],
    ["fetchReportMetaWithClient", () => fetchReportMetaWithClient(), "/api/v1/report/meta"],
    ["fetchPlanRulesWithClient", () => fetchPlanRulesWithClient(), "/api/v1/plan/rules"],
    ["postPlanEnvelopeWithClient", () => postPlanEnvelopeWithClient({}), "/api/v1/plan/envelope"],
  ];

  assert.deepEqual(
    calls.map(([name]) => name).sort(),
    Object.keys(ROUTE_CONTRACT).sort(),
    "Every entry in routeContract.json must be tested here"
  );

  for (const [name, invoke, expectedSuffix] of calls) {
    let seenUrl = null;
    let seenMethod = null;
    await withMockedFetch(
      async (url, init) => {
        seenUrl = url;
        seenMethod = init.method;
        return makeResponse({ status: 200, body: {} });
      },
      invoke
    );
    assert.equal(seenMethod, ROUTE_CONTRACT[name].method, `${name} method mismatch`);
    assert.ok(seenUrl.endsWith(expectedSuffix), `${name} URL mismatch: ${seenUrl}`);
  }
});
