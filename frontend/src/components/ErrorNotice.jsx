import React from "react";

/**
 * Shared friendly error banner using existing theme tokens (.alert-error).
 */
export default function ErrorNotice({ message = "", title = "", onRetry = null }) {
  if (!message) {
    return null;
  }
  return (
    <div className="alert-error" role="alert">
      {title && <strong>{title}: </strong>}
      <span>{message}</span>
      {onRetry && (
        <button
          type="button"
          className="btn-secondary"
          style={{ marginLeft: "0.6rem" }}
          onClick={onRetry}
        >
          Retry
        </button>
      )}
    </div>
  );
}
