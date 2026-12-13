import React, { useEffect, useState, useCallback } from "react";
import { fetchHealthStatus } from "../api/client";

export default function HealthBadge({ onHealthy = null }) {
  const [health, setHealth] = useState({
    loading: true,
    error: false,
    errorMessage: "",
    status: "checking",
    dbConnected: false,
    dbBackend: null,
  });

  const checkHealth = useCallback(async () => {
    setHealth((prev) => ({ ...prev, loading: true }));
    try {
      const data = await fetchHealthStatus();
      const nextOk = data.status === "ok" && Boolean(data.dbConnected);
      setHealth({
        loading: false,
        error: false,
        errorMessage: "",
        status: data.status || "unknown",
        dbConnected: Boolean(data.dbConnected),
        dbBackend: data.dbBackend || "unknown",
      });
      if (nextOk && typeof onHealthy === "function") {
        onHealthy();
      }
    } catch (err) {
      setHealth({
        loading: false,
        error: true,
        errorMessage: err instanceof Error ? err.message : String(err),
        status: "offline",
        dbConnected: false,
        dbBackend: null,
      });
    }
  }, [onHealthy]);

  useEffect(() => {
    checkHealth();
    const timer = setInterval(checkHealth, 30000);
    return () => clearInterval(timer);
  }, [checkHealth]);

  const isHealthy =
    !health.loading && !health.error && health.status === "ok" && health.dbConnected;

  const tooltip = health.loading
    ? "Checking API and database health..."
    : health.error
    ? `Health check failed: ${health.errorMessage}`
    : isHealthy
    ? `API online; DB connected (${health.dbBackend})`
    : `API status: ${health.status}; DB connected: ${health.dbConnected}`;

  return (
    <div
      title={tooltip}
      className="health-badge flex items-center gap-3 rounded-full px-4 py-1.5 text-xs font-medium"
    >
      <div className="flex items-center gap-2">
        <span
          className={`h-2.5 w-2.5 rounded-full ${
            health.loading
              ? "health-dot-loading animate-pulse"
              : isHealthy
              ? "health-dot-ok"
              : "health-dot-error"
          }`}
        />
        <span className="health-label">
          API:{" "}
          <strong className={isHealthy ? "health-ok" : "health-error"}>
            {health.loading ? "Checking..." : isHealthy ? "ONLINE" : "OFFLINE"}
          </strong>
        </span>
      </div>

      <span className="health-sep">|</span>

      <div className="flex items-center gap-1.5">
        <span className="health-label">
          DB:{" "}
          <strong
            className={
              health.loading
                ? "health-loading"
                : health.dbConnected
                ? "health-ok"
                : "health-error"
            }
          >
            {health.loading
              ? "..."
              : health.dbConnected
              ? `Connected (${health.dbBackend})`
              : "Disconnected"}
          </strong>
        </span>
      </div>

      <button
        type="button"
        onClick={checkHealth}
        title="Refresh health status"
        className="health-refresh ml-1 transition-colors"
      >
        ↻
      </button>
    </div>
  );
}
