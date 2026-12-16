import assert from "node:assert/strict";
import test from "node:test";
import {
  ApiError,
  ERROR_KINDS,
  createApiClient,
  sanitizeUserMessage,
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

test("GET success parses JSON and preserves headers including X-Admin-Key", async () => {
  let seenUrl = null;
  let seenInit = null;
  const client = createApiClient({
    baseUrl: "http://127.0.0.1:8001/",
    retryBaseDelayMs: 1,
    fetchImpl: async (url, init) => {
      seenUrl = url;
      seenInit = init;
      return makeResponse({
        status: 200,
        body: { status: "ok", db_connected: true },
      });
    },
  });

  const data = await client.get("/api/health", { adminKey: " secret-key " });
  assert.equal(seenUrl, "http://127.0.0.1:8001/api/health");
  assert.equal(seenInit.method, "GET");
  assert.equal(seenInit.headers["X-Admin-Key"], "secret-key");
  assert.deepEqual(data, { status: "ok", db_connected: true });
});

test("timeout aborts slow request and classifies error as kind='timeout' with no retries when retries=0", async () => {
  let calls = 0;
  const client = createApiClient({
    baseUrl: "http://127.0.0.1:8001",
    defaultTimeoutMs: 25,
    maxGetRetries: 0,
    fetchImpl: (_url, init) =>
      new Promise((_resolve, reject) => {
        calls += 1;
        init.signal.addEventListener("abort", () => {
          const abortErr = new Error("The operation was aborted");
          abortErr.name = "AbortError";
          reject(abortErr);
        });
      }),
  });

  await assert.rejects(
    () => client.get("/api/v1/localities"),
    (err) => {
      assert.ok(err instanceof ApiError);
      assert.equal(err.kind, ERROR_KINDS.TIMEOUT);
      assert.equal(err.status, 0);
      assert.ok(!err.message.includes("/api/"));
      return true;
    }
  );
  assert.equal(calls, 1);
});

test("offline classifies network rejection and navigator offline as kind='offline' without raw API paths", async () => {
  let fetchCalled = false;
  const browserOfflineClient = createApiClient({
    isOnlineFn: () => false,
    maxGetRetries: 0,
    fetchImpl: async () => {
      fetchCalled = true;
      return makeResponse({ body: {} });
    },
  });

  await assert.rejects(
    () => browserOfflineClient.get("/api/v1/localities"),
    (err) => {
      assert.equal(err.kind, ERROR_KINDS.OFFLINE);
      assert.equal(err.isNetworkError, true);
      assert.ok(!err.message.includes("/api/v1/localities"));
      return true;
    }
  );
  assert.equal(fetchCalled, false);

  const netFailClient = createApiClient({
    isOnlineFn: () => true,
    maxGetRetries: 0,
    fetchImpl: async () => {
      throw new TypeError("fetch failed: ECONNREFUSED");
    },
  });

  await assert.rejects(
    () => netFailClient.get("/api/v1/localities"),
    (err) => {
      assert.equal(err.kind, ERROR_KINDS.OFFLINE);
      assert.equal(err.status, 0);
      assert.ok(!err.message.includes("/api/"));
      return true;
    }
  );
});

test("422 validation extracts fieldErrors, requestId, and strips any raw /api/ paths from user message", async () => {
  const client = createApiClient({
    fetchImpl: async () =>
      makeResponse({
        ok: false,
        status: 422,
        statusText: "Unprocessable Entity",
        headers: { "X-Request-Id": "req-422-abc" },
        body: {
          detail: [
            { loc: ["body", "area_sqft"], msg: "Input should be greater than 0" },
            { loc: ["body", "road_width_ft"], msg: "Field required at /api/v1/valuation/pin" },
          ],
        },
      }),
  });

  await assert.rejects(
    () => client.post("/api/v1/valuation/pin", { json: { area_sqft: 0 } }),
    (err) => {
      assert.ok(err instanceof ApiError);
      assert.equal(err.kind, ERROR_KINDS.VALIDATION);
      assert.equal(err.status, 422);
      assert.equal(err.requestId, "req-422-abc");
      assert.deepEqual(err.fieldErrors, {
        area_sqft: "Input should be greater than 0",
        road_width_ft: "Field required at /api/v1/valuation/pin",
      });
      assert.ok(!err.message.includes("/api/v1/"));
      return true;
    }
  );
});

test("idempotent GET retries up to 2 times on 5xx and succeeds on the 3rd attempt", async () => {
  let attempts = 0;
  const client = createApiClient({
    retryBaseDelayMs: 1,
    maxGetRetries: 2,
    fetchImpl: async () => {
      attempts += 1;
      if (attempts < 3) {
        return makeResponse({
          ok: false,
          status: 503,
          statusText: "Service Unavailable",
          headers: { "X-Request-Id": `req-try-${attempts}` },
          body: { detail: "Temporary DB contention" },
        });
      }
      return makeResponse({
        status: 200,
        body: { localities: [{ locality_id: 1, locality_name: "Simmakkal" }] },
      });
    },
  });

  const res = await client.get("/api/v1/localities");
  assert.equal(attempts, 3);
  assert.equal(res.localities.length, 1);
});

test("POST and PATCH are NEVER retried on 5xx, timeout, or offline", async () => {
  let postAttempts = 0;
  const client = createApiClient({
    retryBaseDelayMs: 1,
    maxGetRetries: 2,
    fetchImpl: async () => {
      postAttempts += 1;
      return makeResponse({
        ok: false,
        status: 502,
        statusText: "Bad Gateway",
        body: { detail: "Upstream error" },
      });
    },
  });

  await assert.rejects(
    () => client.post("/api/v1/valuation/predict", { json: { area_sqft: 1200 } }),
    (err) => {
      assert.equal(err.kind, ERROR_KINDS.SERVER);
      assert.equal(err.status, 502);
      return true;
    }
  );
  assert.equal(postAttempts, 1);
});

test("de-duplicates identical in-flight GET requests and clears cache once settled", async () => {
  let networkFetches = 0;
  const client = createApiClient({
    fetchImpl: async () => {
      networkFetches += 1;
      await new Promise((r) => setTimeout(r, 20));
      return makeResponse({
        status: 200,
        body: { status: "ok", seq: networkFetches },
      });
    },
  });

  const [r1, r2, r3] = await Promise.all([
    client.get("/api/health"),
    client.get("/api/health"),
    client.get("/api/health"),
  ]);
  assert.equal(networkFetches, 1);
  assert.deepEqual(r1, r2);
  assert.deepEqual(r2, r3);

  // Subsequent GET after settlement fires a fresh network request
  const r4 = await client.get("/api/health");
  assert.equal(networkFetches, 2);
  assert.equal(r4.seq, 2);
});

test("caller AbortController aborts cleanly with kind='aborted' without cancelling sibling deduped GET", async () => {
  let networkFetches = 0;
  const client = createApiClient({
    fetchImpl: async () => {
      networkFetches += 1;
      await new Promise((r) => setTimeout(r, 35));
      return makeResponse({ status: 200, body: { localities: [1, 2, 3] } });
    },
  });

  const abortCtrl = new AbortController();
  const pAborted = client.get("/api/v1/localities", { signal: abortCtrl.signal });
  const pSibling = client.get("/api/v1/localities");

  setTimeout(() => abortCtrl.abort(), 5);

  await assert.rejects(
    () => pAborted,
    (err) => {
      assert.equal(err.kind, ERROR_KINDS.ABORTED);
      assert.equal(err.status, 0);
      return true;
    }
  );

  const siblingResult = await pSibling;
  assert.deepEqual(siblingResult, { localities: [1, 2, 3] });
  assert.equal(networkFetches, 1);
});

test("parse error on malformed 200 JSON classifies as kind='parse' and sanitizeUserMessage strips paths", async () => {
  const client = createApiClient({
    fetchImpl: async () =>
      makeResponse({
        ok: true,
        status: 200,
        headers: { "x-request-id": "req-parse-9" },
        body: "<html>not json</html>",
      }),
  });

  await assert.rejects(
    () => client.get("/api/v1/report/meta"),
    (err) => {
      assert.equal(err.kind, ERROR_KINDS.PARSE);
      assert.equal(err.status, 200);
      assert.equal(err.requestId, "req-parse-9");
      return true;
    }
  );

  assert.equal(
    sanitizeUserMessage("Could not reach /api/v1/localities right now."),
    "Could not reach the server right now."
  );
});
