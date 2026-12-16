import React from "react";

/**
 * Neutral loading state naming what is being loaded (no spinner-with-filler copy).
 */
export function LoadingState({ label = "Loading data…", compact = false }) {
  return (
    <div
      className={`req-state req-state-loading ${compact ? "req-state-compact" : ""}`}
      role="status"
      aria-live="polite"
      aria-busy="true"
    >
      <div className="req-skeleton-bar" aria-hidden="true" />
      <p className="req-state-text">{label}</p>
    </div>
  );
}

/**
 * Empty state naming what is empty and what the user can do next.
 */
export function EmptyState({
  title = "No records available.",
  nextStep = "",
  actionLabel = "",
  onAction = null,
}) {
  return (
    <div className="req-state req-state-empty" role="status" aria-live="polite">
      <p className="req-state-title">{title}</p>
      {nextStep && <p className="req-state-sub">{nextStep}</p>}
      {actionLabel && typeof onAction === "function" && (
        <div className="req-state-actions">
          <button type="button" className="btn-secondary" onClick={onAction}>
            {actionLabel}
          </button>
        </div>
      )}
    </div>
  );
}

/**
 * Error state with plain user-safe message, working Retry button, and collapsible technical details.
 */
export function ErrorState({
  error = null,
  fallbackMessage = "Could not load this data right now.",
  onRetry = null,
}) {
  const message = error?.userMessage || error?.message || fallbackMessage;
  const status = error?.status ? `HTTP ${error.status}` : null;
  const kind = error?.kind || null;
  const requestId = error?.requestId || null;
  const hasDetails = Boolean(status || kind || requestId);

  return (
    <div className="req-state req-state-error" role="alert" aria-live="assertive">
      <div className="req-state-row">
        <p className="req-state-title">{message}</p>
        {typeof onRetry === "function" && (
          <button type="button" className="btn-secondary req-retry-btn" onClick={onRetry}>
            Retry
          </button>
        )}
      </div>
      {hasDetails && (
        <details className="req-error-details">
          <summary>Technical details</summary>
          <div className="req-error-meta">
            {kind && <span>Kind: {kind}</span>}
            {status && <span>Status: {status}</span>}
            {requestId && <span>Request ID: {requestId}</span>}
          </div>
        </details>
      )}
    </div>
  );
}

/**
 * Offline state with clear plain message, automatic recheck note, and manual recheck action.
 */
export function OfflineState({
  message = "Valuation server is offline. Automatic recheck is active.",
  note = "",
  onRetry = null,
}) {
  return (
    <div className="req-state req-state-offline" role="alert" aria-live="polite">
      <div className="req-state-row">
        <div>
          <p className="req-state-title">{message}</p>
          {note && <p className="req-state-sub">{note}</p>}
        </div>
        {typeof onRetry === "function" && (
          <button type="button" className="btn-secondary req-retry-btn" onClick={onRetry}>
            Recheck now
          </button>
        )}
      </div>
    </div>
  );
}

/**
 * Thin global offline strip rendered below the header whenever the backend is unreachable.
 * Clears automatically when `phase` returns to `"ok"` or `"degraded"`.
 */
export function OfflineStrip({ visible, isRefreshing = false, onRecheck = null }) {
  if (!visible) {
    return null;
  }
  return (
    <div className="offline-strip no-print" role="alert" aria-live="polite">
      <span>
        Backend server is unreachable. Live valuations and checks are paused; automatic recheck is
        running.
      </span>
      {typeof onRecheck === "function" && (
        <button
          type="button"
          className="offline-strip-btn"
          onClick={onRecheck}
          disabled={isRefreshing}
        >
          {isRefreshing ? "Checking…" : "Recheck now"}
        </button>
      )}
    </div>
  );
}
