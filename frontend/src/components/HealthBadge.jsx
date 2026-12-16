import React from "react";

/**
 * Global connection status pill (replaces old self-polling HealthBadge in place).
 * Driven by `useConnectionMonitor` (`GET /api/health` via `httpClient`), eliminating
 * duplicate initial mount fetches.
 */
export default function HealthBadge({
  phase = "loading",
  isRefreshing = false,
  statusData = null,
  error = null,
  onRefresh = null,
}) {
  const isInitialLoading = phase === "loading" && !statusData;
  const isHealthy = phase === "ok";
  const isDegraded = phase === "degraded";
  const dbConnected = Boolean(statusData?.dbConnected) && phase !== "offline";
  const dbBackend = statusData?.dbBackend || "sqlite";
  const modelLoaded = Boolean(statusData?.modelLoaded);
  const modelVariant = statusData?.modelVariant;

  let tooltip = "Checking backend, database, and model status…";
  if (!isInitialLoading) {
    if (phase === "offline") {
      tooltip = error?.userMessage || "Backend unreachable. Automatic recheck is active.";
    } else if (isHealthy) {
      tooltip = `API online · DB connected (${dbBackend}) · Model loaded${
        modelVariant ? ` (${modelVariant})` : ""
      }`;
    } else {
      tooltip = `Service degraded · DB connected: ${dbConnected} · Model loaded: ${modelLoaded}`;
    }
  }

  const dotClass = isInitialLoading
    ? "health-dot-loading animate-pulse"
    : isHealthy
    ? "health-dot-ok"
    : isDegraded
    ? "health-dot-loading"
    : "health-dot-error";

  const apiLabel = isInitialLoading
    ? "Checking…"
    : isHealthy
    ? "ONLINE"
    : isDegraded
    ? "DEGRADED"
    : "OFFLINE";

  return (
    <div
      title={tooltip}
      role="status"
      aria-live="polite"
      className="health-badge flex items-center gap-3 rounded-full px-4 py-1.5 text-xs font-medium"
    >
      <div className="flex items-center gap-2">
        <span className={`h-2.5 w-2.5 rounded-full ${dotClass}`} aria-hidden="true" />
        <span className="health-label">
          API:{" "}
          <strong className={isHealthy ? "health-ok" : isInitialLoading ? "health-loading" : "health-error"}>
            {apiLabel}
          </strong>
        </span>
      </div>

      <span className="health-sep" aria-hidden="true">|</span>

      <div className="flex items-center gap-1.5">
        <span className="health-label">
          DB:{" "}
          <strong
            className={
              isInitialLoading
                ? "health-loading"
                : dbConnected
                ? "health-ok"
                : "health-error"
            }
          >
            {isInitialLoading
              ? "…"
              : dbConnected
              ? `Connected (${dbBackend})`
              : "Disconnected"}
          </strong>
        </span>
      </div>

      {typeof onRefresh === "function" && (
        <button
          type="button"
          onClick={onRefresh}
          disabled={isRefreshing}
          title="Refresh connection status"
          aria-label="Refresh connection status"
          className="health-refresh ml-1 transition-colors"
        >
          ↻
        </button>
      )}
    </div>
  );
}
