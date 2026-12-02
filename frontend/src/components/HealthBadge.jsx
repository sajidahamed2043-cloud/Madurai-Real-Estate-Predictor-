import React, { useEffect, useState, useCallback } from "react";
import { fetchHealthStatus } from "../api/client";

export default function HealthBadge() {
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
      setHealth({
        loading: false,
        error: false,
        errorMessage: "",
        status: data.status || "unknown",
        dbConnected: Boolean(data.dbConnected),
        dbBackend: data.dbBackend || "unknown",
      });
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
  }, []);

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
      className="flex items-center gap-3 bg-slate-900/90 border border-slate-800 rounded-full px-4 py-1.5 text-xs font-medium shadow-sm"
    >
      <div className="flex items-center gap-2">
        <span
          className={`h-2.5 w-2.5 rounded-full ${
            health.loading
              ? "bg-amber-400 animate-pulse"
              : isHealthy
              ? "bg-emerald-400"
              : "bg-rose-500"
          }`}
        />
        <span className="text-slate-300">
          API:{" "}
          <strong className={isHealthy ? "text-emerald-400" : "text-rose-400"}>
            {health.loading ? "Checking..." : isHealthy ? "ONLINE" : "OFFLINE"}
          </strong>
        </span>
      </div>

      <span className="text-slate-700">|</span>

      <div className="flex items-center gap-1.5">
        <span className="text-slate-300">
          DB:{" "}
          <strong
            className={
              health.loading
                ? "text-amber-400"
                : health.dbConnected
                ? "text-emerald-400"
                : "text-rose-400"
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
        className="ml-1 text-slate-400 hover:text-slate-200 transition-colors"
      >
        ↻
      </button>
    </div>
  );
}
