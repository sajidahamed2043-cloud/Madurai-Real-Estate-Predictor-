import { useCallback, useEffect, useReducer, useRef } from "react";
import { ERROR_KINDS } from "../api/httpClient";
import {
  REQUEST_ACTIONS,
  createInitialRequestState,
  requestStateReducer,
} from "./requestStateMachine";

/**
 * Shared React hook wrapping `httpClient` requests with a single normalized state:
 *   `"idle" | "loading" | "success" | "empty" | "error" | "offline"`
 *
 * State transitions live in pure `requestStateMachine.js` (unit-tested with `node --test`).
 */
export function useApiRequest(
  fetcher,
  {
    immediate = true,
    isEmpty = () => false,
    reconnectCount = 0,
    deps = [],
  } = {}
) {
  const [snapshot, dispatch] = useReducer(
    requestStateReducer,
    { immediate },
    createInitialRequestState
  );

  const fetcherRef = useRef(fetcher);
  const isEmptyRef = useRef(isEmpty);
  const snapshotRef = useRef(snapshot);
  const abortRef = useRef(null);
  const mountedRef = useRef(true);

  fetcherRef.current = fetcher;
  isEmptyRef.current = isEmpty;
  snapshotRef.current = snapshot;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (abortRef.current) {
        abortRef.current.abort();
      }
      dispatch({ type: REQUEST_ACTIONS.ABORT });
    };
  }, []);

  const runRequest = useCallback(async (actionType, args) => {
    if (abortRef.current) {
      abortRef.current.abort();
    }
    const controller = new AbortController();
    abortRef.current = controller;

    dispatch({ type: actionType });

    try {
      const result = await fetcherRef.current({
        signal: controller.signal,
        args,
      });
      if (!mountedRef.current || controller.signal.aborted) {
        dispatch({ type: REQUEST_ACTIONS.ABORT });
        return null;
      }
      dispatch({
        type: REQUEST_ACTIONS.SUCCESS,
        data: result,
        isEmpty: isEmptyRef.current,
      });
      return result;
    } catch (err) {
      if (
        !mountedRef.current ||
        controller.signal.aborted ||
        err?.kind === ERROR_KINDS.ABORTED
      ) {
        dispatch({ type: REQUEST_ACTIONS.ABORT });
        return null;
      }
      dispatch({ type: REQUEST_ACTIONS.ERROR, error: err });
      return null;
    }
  }, []);

  const execute = useCallback(
    (...args) => runRequest(REQUEST_ACTIONS.START, args),
    [runRequest]
  );

  const retry = useCallback(
    (...args) => runRequest(REQUEST_ACTIONS.RETRY, args),
    [runRequest]
  );
  const reset = useCallback(() => {
    abortRef.current?.abort();
    dispatch({ type: REQUEST_ACTIONS.RESET });
  }, []);

  // Initial / dependency-driven execution
  useEffect(() => {
    if (!immediate) {
      return;
    }
    execute();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [immediate, execute, ...deps]);

  // Automatic recovery refetch when backend transitions from offline -> online
  const lastReconnectRef = useRef(reconnectCount);
  useEffect(() => {
    if (reconnectCount > lastReconnectRef.current) {
      lastReconnectRef.current = reconnectCount;
      const cur = snapshotRef.current;
      if (cur.state === "offline" || cur.state === "error" || cur.data === null) {
        retry();
      }
    }
  }, [reconnectCount, retry]);

  return {
    state: snapshot.state,
    data: snapshot.data,
    error: snapshot.error,
    isRefetching: snapshot.isRefetching,
    retry,
    execute,
    reset,
  };
}
