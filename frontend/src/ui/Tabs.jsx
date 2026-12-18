import React, { useRef } from "react";

/**
 * Keyboard-accessible tab bar (`role="tablist"`).
 * Never wraps onto multiple rows; overflows horizontally with scroll on narrow widths.
 */
export default function Tabs({
  label = "Sections",
  items = [],
  activeId,
  onChange,
  idPrefix = "ui-tab",
  className = "",
  markCurrentPage = false,
}) {
  const btnRefs = useRef([]);

  function handleKeyDown(e, index) {
    const enabledIndices = items
      .map((item, idx) => (item.disabled ? -1 : idx))
      .filter((idx) => idx >= 0);
    if (enabledIndices.length === 0) {
      return;
    }

    const pos = enabledIndices.indexOf(index);
    let nextIdx = null;
    if (e.key === "ArrowRight") {
      nextIdx = enabledIndices[(pos + 1) % enabledIndices.length];
    } else if (e.key === "ArrowLeft") {
      nextIdx = enabledIndices[(pos - 1 + enabledIndices.length) % enabledIndices.length];
    } else if (e.key === "Home") {
      nextIdx = enabledIndices[0];
    } else if (e.key === "End") {
      nextIdx = enabledIndices[enabledIndices.length - 1];
    }

    if (nextIdx !== null) {
      e.preventDefault();
      const target = items[nextIdx];
      btnRefs.current[nextIdx]?.focus();
      if (target && onChange) {
        onChange(target.id);
      }
    }
  }

  return (
    <div
      role="tablist"
      aria-label={label}
      className={`ui-tabs-bar ${className}`.trim()}
    >
      {items.map((item, idx) => {
        const hasActiveInList = items.some((candidate) => candidate.id === activeId);
        const isActive = item.id === activeId;
        const tabId = `${idPrefix}-${item.id}`;
        const panelId = item.panelId || `${idPrefix}-panel-${item.id}`;
        return (
          <button
            key={item.id}
            ref={(el) => {
              btnRefs.current[idx] = el;
            }}
            id={tabId}
            type="button"
            role="tab"
            aria-selected={isActive}
            aria-current={markCurrentPage && isActive ? "page" : undefined}
            aria-controls={panelId}
            tabIndex={isActive || (!hasActiveInList && idx === 0) ? 0 : -1}
            disabled={Boolean(item.disabled)}
            className={`ui-tab ${isActive ? "ui-tab-active" : ""}`}
            onClick={() => !item.disabled && onChange && onChange(item.id)}
            onKeyDown={(e) => handleKeyDown(e, idx)}
          >
            {item.label}
          </button>
        );
      })}
    </div>
  );
}
