/**
 * Pure request-state machine (no React import) backing `useApiRequest`.
 *
 * Normalized `state` values:
 *   `"idle" | "loading" | "success" | "empty" | "error" | "offline"`
 */

import { ERROR_KINDS } from "../api/httpClient.js";

export const REQUEST_STATES = Object.freeze({
  IDLE: "idle",
  LOADING: "loading",
  SUCCESS: "success",
  EMPTY: "empty",
  ERROR: "error",
  OFFLINE: "offline",
});

export const REQUEST_ACTIONS = Object.freeze({
  START: "START",
  RETRY: "RETRY",
  SUCCESS: "SUCCESS",
  ERROR: "ERROR",
  ABORT: "ABORT",
  RESET: "RESET",
});

export function createInitialRequestState({ immediate = true } = {}) {
  return {
    state: immediate ? REQUEST_STATES.LOADING : REQUEST_STATES.IDLE,
    data: null,
    error: null,
    isRefetching: false,
  };
}

export function requestStateReducer(currentState, action) {
  if (!action || typeof action !== "object") {
    return currentState;
  }

  switch (action.type) {
    case REQUEST_ACTIONS.RESET:
      return createInitialRequestState({ immediate: false });
    case REQUEST_ACTIONS.START: {
      const hasData = currentState.data !== null;
      if (hasData && currentState.state === REQUEST_STATES.SUCCESS) {
        return {
          state: REQUEST_STATES.SUCCESS,
          data: currentState.data,
          error: null,
          isRefetching: true,
        };
      }
      return {
        state: REQUEST_STATES.LOADING,
        data: currentState.data,
        error: null,
        isRefetching: hasData,
      };
    }

    case REQUEST_ACTIONS.RETRY: {
      const hasData = currentState.data !== null;
      return {
        state: REQUEST_STATES.LOADING,
        data: currentState.data,
        error: null,
        isRefetching: hasData,
      };
    }

    case REQUEST_ACTIONS.SUCCESS: {
      const isEmptyFn =
        typeof action.isEmpty === "function" ? action.isEmpty : () => false;
      const empty = Boolean(isEmptyFn(action.data));
      return {
        state: empty ? REQUEST_STATES.EMPTY : REQUEST_STATES.SUCCESS,
        data: action.data ?? null,
        error: null,
        isRefetching: false,
      };
    }

    case REQUEST_ACTIONS.ERROR: {
      const err = action.error;
      if (err?.kind === ERROR_KINDS.ABORTED) {
        return currentState;
      }
      const nextState =
        err?.kind === ERROR_KINDS.OFFLINE
          ? REQUEST_STATES.OFFLINE
          : REQUEST_STATES.ERROR;
      return {
        state: nextState,
        data: currentState.data,
        error: err || null,
        isRefetching: false,
      };
    }

    case REQUEST_ACTIONS.ABORT: {
      return currentState;
    }

    default:
      return currentState;
  }
}
