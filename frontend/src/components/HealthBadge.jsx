import React, { useEffect, useState, useCallback } from "react";
import { fetchHealthStatus } from "../services/api";

export default function HealthBadge() {
  const [health, setHealth] = useState({
    loading: true,
    error: false,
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
        status: data.status || "unknown",
        dbConnected: Boolean(data.db_connected),
        dbBackend: data.db_backend || "unknown",
      });
    } catch (err) {
      setHealth({
        loading: false,
        error: true,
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

  const isHealthy = !health.loading && !health.error && health.status === "ok" && health.dbConnected;

  return (
    <div className="flex items-center gap-3 bg-slate-900/90 border border-slate-800 rounded-full px-4 py-1.5 text-xs font-medium shadow-sm">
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
            {health.loading ? "Checking..." : health.status.toUpperCase()}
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
