import { useCallback, useEffect, useRef, useState } from "react";
import { ERROR_KINDS } from "../api/httpClient";

/**
 * Shared React hook wrapping `httpClient` requests with a single normalized state:
 *   `"idle" | "loading" | "success" | "empty" | "error" | "offline"`
 *
 * Behaviour:
 * - Keeps previous `data` visible during background refetches (`isRefetching = true`)
 * - Aborts in-flight request on unmount or when superseded by a newer call
 * - Evaluates `isEmpty(data)` to distinguish `"empty"` from `"success"`
 * - Refetches automatically when `reconnectCount` increments after an offline state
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
  const [status, setStatus] = useState(immediate ? "loading" : "idle");
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [isRefetching, setIsRefetching] = useState(false);

  const fetcherRef = useRef(fetcher);
  const isEmptyRef = useRef(isEmpty);
  const dataRef = useRef(data);
  const abortRef = useRef(null);
  const mountedRef = useRef(true);

  fetcherRef.current = fetcher;
  isEmptyRef.current = isEmpty;
  dataRef.current = data;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (abortRef.current) {
        abortRef.current.abort();
      }
    };
  }, []);

  const execute = useCallback(async (...args) => {
    if (abortRef.current) {
      abortRef.current.abort();
    }
    const controller = new AbortController();
    abortRef.current = controller;

    const hasExistingData = dataRef.current !== null;
    if (hasExistingData) {
      setIsRefetching(true);
    } else {
      setStatus("loading");
    }
    setError(null);

    try {
      const result = await fetcherRef.current({
        signal: controller.signal,
        args,
      });
      if (!mountedRef.current || controller.signal.aborted) {
        return null;
      }
      setData(result);
      dataRef.current = result;
      setError(null);
      setIsRefetching(false);
      const empty = Boolean(isEmptyRef.current(result));
      setStatus(empty ? "empty" : "success");
      return result;
    } catch (err) {
      if (
        !mountedRef.current ||
        controller.signal.aborted ||
        err?.kind === ERROR_KINDS.ABORTED
      ) {
        return null;
      }
      setError(err);
      setIsRefetching(false);
      setStatus(err?.kind === ERROR_KINDS.OFFLINE ? "offline" : "error");
      return null;
    }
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
      if (status === "offline" || status === "error" || dataRef.current === null) {
        execute();
      }
    }
  }, [reconnectCount, status, execute]);

  const retry = useCallback(() => execute(), [execute]);

  return {
    state: status,
    data,
    error,
    isRefetching,
    retry,
    execute,
  };
}
