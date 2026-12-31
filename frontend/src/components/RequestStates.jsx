import React from "react";
import { Button } from "../ui/Button";
import Illustration from "../ui/Illustration";

/**
 * Neutral loading state naming what is being loaded (no spinner-with-filler copy).
 */
export function LoadingState({ label = "Loading data…", compact = false }) {
  return (
    <div
      className="ui-req-box ui-req-loading"
      style={compact ? { padding: "var(--space-2) var(--space-3)" } : undefined}
      role="status"
      aria-live="polite"
      aria-busy="true"
    >
      <div className="ui-req-main" style={{ alignItems: "center" }}>
        <div className="ui-req-bar" style={{ marginTop: 0 }} aria-hidden="true" />
        <p className="ui-req-title" style={{ fontWeight: 500 }}>
          {label}
        </p>
      </div>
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
    <div className="ui-req-box ui-req-empty" role="status" aria-live="polite">
      <div className="ui-req-row">
        <div className="ui-req-main">
          <Illustration kind="empty"/>
          <div>
            <p className="ui-req-title">{title}</p>
            {nextStep ? <p className="ui-req-sub">{nextStep}</p> : null}
          </div>
        </div>
        {actionLabel && typeof onAction === "function" ? (
          <Button variant="secondary" size="sm" leadingIcon="refresh" onClick={onAction}>
            {actionLabel}
          </Button>
        ) : null}
      </div>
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
    <div className="ui-req-box ui-req-error" role="alert" aria-live="assertive">
      <div className="ui-req-row">
        <div className="ui-req-main">
          <Illustration kind="error"/>
          <p className="ui-req-title">{message}</p>
        </div>
        {typeof onRetry === "function" ? (
          <Button variant="secondary" size="sm" leadingIcon="refresh" onClick={onRetry}>
            Retry
          </Button>
        ) : null}
      </div>
      {hasDetails ? (
        <details className="ui-req-details">
          <summary className="ui-req-summary">Technical details</summary>
          <div className="ui-req-meta">
            {kind ? <span>Kind: {kind}</span> : null}
            {status ? <span>Status: {status}</span> : null}
            {requestId ? <span>Request ID: {requestId}</span> : null}
          </div>
        </details>
      ) : null}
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
    <div className="ui-req-box ui-req-offline" role="alert" aria-live="polite">
      <div className="ui-req-row">
        <div className="ui-req-main">
          <Illustration kind="offline"/>
          <div>
            <p className="ui-req-title">{message}</p>
            {note ? <p className="ui-req-sub">{note}</p> : null}
          </div>
        </div>
        {typeof onRetry === "function" ? (
          <Button variant="secondary" size="sm" leadingIcon="refresh" onClick={onRetry}>
            Recheck now
          </Button>
        ) : null}
      </div>
    </div>
  );
}

/**
 * Thin global offline strip rendered below the header whenever the backend is unreachable.
 */
export function OfflineStrip({ visible, isRefreshing = false, onRecheck = null }) {
  if (!visible) {
    return null;
  }
  return (
    <div className="ui-offline-strip no-print" role="alert" aria-live="polite">
      <span className="ui-offline-strip-main">
        <Illustration kind="offline"/>
        <span>
          Backend server is unreachable. Live valuations and checks are paused; automatic recheck
          is running.
        </span>
      </span>
      {typeof onRecheck === "function" ? (
        <Button
          variant="secondary"
          size="sm"
          leadingIcon="refresh"
          loading={isRefreshing}
          loadingLabel="Checking…"
          onClick={onRecheck}
        >
          Recheck now
        </Button>
      ) : null}
    </div>
  );
}
