import { useCallback, useEffect, useRef, useState } from "react";
import { ERROR_KINDS, fetchSystemStatus } from "../api/httpClient";

const ONLINE_POLL_INTERVAL_MS = 30_000;
const OFFLINE_RECHECK_INTERVAL_MS = 8_000;

/**
 * Single global backend connection monitor driven by `GET /api/health`.
 *
 * - Pauses background polling while `document.visibilityState === "hidden"`
 * - Immediately rechecks when the tab becomes visible or browser fires `online`
 * - Uses faster recheck interval while offline so recovery clears the offline strip promptly
 * - Increments `reconnectCount` whenever connection recovers from `offline` -> `ok`/`degraded`
 */
export function useConnectionMonitor() {
  const [monitor, setMonitor] = useState({
    phase: "loading", // "loading" | "ok" | "degraded" | "offline"
    isRefreshing: false,
    statusData: null,
    error: null,
    reconnectCount: 0,
  });

  const phaseRef = useRef("loading");
  const abortRef = useRef(null);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (abortRef.current) {
        abortRef.current.abort();
      }
    };
  }, []);

  const checkNow = useCallback(async () => {
    if (abortRef.current) {
      abortRef.current.abort();
    }
    const controller = new AbortController();
    abortRef.current = controller;

    setMonitor((prev) => ({
      ...prev,
      phase: prev.statusData === null && prev.phase === "loading" ? "loading" : prev.phase,
      isRefreshing: true,
    }));

    try {
      // Single rapid probe when already offline (skip multi-retry delay during status polling)
      const data = await fetchSystemStatus({
        signal: controller.signal,
        dedupe: true,
      });
      if (!mountedRef.current || controller.signal.aborted) {
        return;
      }
      const nextPhase =
        data.status === "ok" && data.dbConnected ? "ok" : "degraded";
      const wasOffline = phaseRef.current === "offline";
      phaseRef.current = nextPhase;

      setMonitor((prev) => ({
        phase: nextPhase,
        isRefreshing: false,
        statusData: data,
        error: null,
        reconnectCount: wasOffline ? prev.reconnectCount + 1 : prev.reconnectCount,
      }));
    } catch (err) {
      if (
        !mountedRef.current ||
        controller.signal.aborted ||
        err?.kind === ERROR_KINDS.ABORTED
      ) {
        return;
      }
      const nextPhase =
        err?.kind === ERROR_KINDS.OFFLINE || err?.kind === ERROR_KINDS.TIMEOUT
          ? "offline"
          : "degraded";
      phaseRef.current = nextPhase;

      setMonitor((prev) => ({
        ...prev,
        phase: nextPhase,
        isRefreshing: false,
        error: err,
      }));
    }
  }, []);

  // Initial check on mount
  useEffect(() => {
    checkNow();
  }, [checkNow]);

  // Adaptive interval polling that pauses when the document tab is hidden
  useEffect(() => {
    const intervalMs =
      monitor.phase === "offline"
        ? OFFLINE_RECHECK_INTERVAL_MS
        : ONLINE_POLL_INTERVAL_MS;

    const timer = setInterval(() => {
      if (typeof document !== "undefined" && document.visibilityState === "hidden") {
        return;
      }
      checkNow();
    }, intervalMs);

    return () => clearInterval(timer);
  }, [monitor.phase, checkNow]);

  // Recheck immediately on tab visibility restore or browser online/offline events
  useEffect(() => {
    function handleVisibilityChange() {
      if (document.visibilityState === "visible") {
        checkNow();
      }
    }
    function handleOnline() {
      checkNow();
    }
    function handleOffline() {
      phaseRef.current = "offline";
      setMonitor((prev) => ({
        ...prev,
        phase: "offline",
        isRefreshing: false,
      }));
    }

    document.addEventListener("visibilitychange", handleVisibilityChange);
    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, [checkNow]);

  return {
    ...monitor,
    checkNow,
  };
}
