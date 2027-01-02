import assert from "node:assert/strict";
import test from "node:test";
import { ApiError, ERROR_KINDS } from "../../api/httpClient.js";
import {
  REQUEST_ACTIONS,
  REQUEST_STATES,
  createInitialRequestState,
  requestStateReducer,
} from "../requestStateMachine.js";

test("idle to loading transition", () => {
  const initial = createInitialRequestState({ immediate: false });
  assert.equal(initial.state, REQUEST_STATES.IDLE);
  assert.equal(initial.data, null);
  assert.equal(initial.isRefetching, false);

  const loading = requestStateReducer(initial, { type: REQUEST_ACTIONS.START });
  assert.equal(loading.state, REQUEST_STATES.LOADING);
  assert.equal(loading.data, null);
  assert.equal(loading.error, null);
  assert.equal(loading.isRefetching, false);
});

test("loading to success transition with non-empty data", () => {
  const loading = createInitialRequestState({ immediate: true });
  const payload = { localities: [{ locality_id: 1, locality_name: "Simmakkal" }] };
  const next = requestStateReducer(loading, {
    type: REQUEST_ACTIONS.SUCCESS,
    data: payload,
    isEmpty: (d) => !d?.localities || d.localities.length === 0,
  });

  assert.equal(next.state, REQUEST_STATES.SUCCESS);
  assert.deepEqual(next.data, payload);
  assert.equal(next.error, null);
  assert.equal(next.isRefetching, false);
});

test("success with an empty result maps to empty using caller's declared empty rule", () => {
  const loading = createInitialRequestState({ immediate: true });
  const emptyPayload = { localities: [] };
  const next = requestStateReducer(loading, {
    type: REQUEST_ACTIONS.SUCCESS,
    data: emptyPayload,
    isEmpty: (d) => !Array.isArray(d?.localities) || d.localities.length === 0,
  });

  assert.equal(next.state, REQUEST_STATES.EMPTY);
  assert.deepEqual(next.data, emptyPayload);
  assert.equal(next.error, null);
  assert.equal(next.isRefetching, false);
});

test("loading to error transition for server/client/timeout errors", () => {
  const loading = createInitialRequestState({ immediate: true });
  const serverErr = new ApiError({
    kind: ERROR_KINDS.SERVER,
    status: 500,
    message: "Server error",
    requestId: "req-500-xyz",
  });

  const next = requestStateReducer(loading, {
    type: REQUEST_ACTIONS.ERROR,
    error: serverErr,
  });

  assert.equal(next.state, REQUEST_STATES.ERROR);
  assert.equal(next.error, serverErr);
  assert.equal(next.data, null);
  assert.equal(next.isRefetching, false);
});

test("offline errors map to state='offline'", () => {
  const loading = createInitialRequestState({ immediate: true });
  const offlineErr = new ApiError({
    kind: ERROR_KINDS.OFFLINE,
    status: 0,
    message: "Cannot reach the valuation server.",
  });

  const next = requestStateReducer(loading, {
    type: REQUEST_ACTIONS.ERROR,
    error: offlineErr,
  });

  assert.equal(next.state, REQUEST_STATES.OFFLINE);
  assert.equal(next.error, offlineErr);
  assert.equal(next.isRefetching, false);
});

test("data is kept visible while refetching", () => {
  const existingData = { localities: [{ locality_id: 1, locality_name: "Simmakkal" }] };
  const successState = {
    state: REQUEST_STATES.SUCCESS,
    data: existingData,
    error: null,
    isRefetching: false,
  };

  const refetching = requestStateReducer(successState, {
    type: REQUEST_ACTIONS.START,
  });
  assert.equal(refetching.state, REQUEST_STATES.SUCCESS);
  assert.equal(refetching.data, existingData);
  assert.equal(refetching.isRefetching, true);
  assert.equal(refetching.error, null);

  // Even if background refetch fails, prior data remains preserved on state object
  const failedRefetch = requestStateReducer(refetching, {
    type: REQUEST_ACTIONS.ERROR,
    error: new ApiError({ kind: ERROR_KINDS.SERVER, status: 503, message: "Temp error" }),
  });
  assert.equal(failedRefetch.data, existingData);
  assert.equal(failedRefetch.isRefetching, false);
});

test("retry resets error or offline state to loading and clears error", () => {
  const erroredState = {
    state: REQUEST_STATES.ERROR,
    data: null,
    error: new ApiError({ kind: ERROR_KINDS.SERVER, status: 500, message: "Server error" }),
    isRefetching: false,
  };

  const retried = requestStateReducer(erroredState, {
    type: REQUEST_ACTIONS.RETRY,
  });
  assert.equal(retried.state, REQUEST_STATES.LOADING);
  assert.equal(retried.error, null);
  assert.equal(retried.isRefetching, false);

  const offlineState = {
    state: REQUEST_STATES.OFFLINE,
    data: null,
    error: new ApiError({ kind: ERROR_KINDS.OFFLINE, status: 0, message: "Offline" }),
    isRefetching: false,
  };
  const retriedFromOffline = requestStateReducer(offlineState, {
    type: REQUEST_ACTIONS.RETRY,
  });
  assert.equal(retriedFromOffline.state, REQUEST_STATES.LOADING);
  assert.equal(retriedFromOffline.error, null);
});

test("abort or unmount produces zero state change (strictly identical state reference)", () => {
  const activeLoading = createInitialRequestState({ immediate: true });
  const afterAbortAction = requestStateReducer(activeLoading, {
    type: REQUEST_ACTIONS.ABORT,
  });
  assert.equal(afterAbortAction, activeLoading);

  const abortedErr = new ApiError({
    kind: ERROR_KINDS.ABORTED,
    status: 0,
    message: "Request was cancelled.",
  });
  const afterAbortedError = requestStateReducer(activeLoading, {
    type: REQUEST_ACTIONS.ERROR,
    error: abortedErr,
  });
  assert.equal(afterAbortedError, activeLoading);
});
import { reconcileLandType, landTypeOptions } from "../localityLandTypes.js";

test("locality parcel shares control available types and automatic selection", () => {
  const only = { allowed_land_types: ["residential"], land_type_shares: { residential: 1 } };
  const mixed = { allowed_land_types: ["residential", "agricultural"], land_type_shares: { residential: .75, agricultural: .25 } };
  assert.equal(reconcileLandType("", only), "residential");
  assert.equal(reconcileLandType("commercial", mixed), "");
  assert.equal(reconcileLandType("agricultural", mixed), "agricultural");
  assert.deepEqual(landTypeOptions(mixed).map(row => row.label), ["residential (75% of parcels)", "agricultural (25% of parcels)"]);
});
