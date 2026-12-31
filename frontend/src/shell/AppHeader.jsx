import Language from "../language/Language";
import React from "react";
import { IconButton, Tabs } from "../ui";
import { resolveDataMode } from "./dataMode";
import { DATA_VIEW, BUY_VIEW, PRIMARY_VIEWS, formatViewHash } from "./hashNav";

function resolveApiStatus({ phase, isRefreshing, statusData, error }) {
  const isInitialLoading = phase === "loading" && !statusData;
  const dbConnected = Boolean(statusData?.dbConnected) && phase !== "offline";
  const dbBackend = statusData?.dbBackend || "sqlite";
  const modelLoaded = Boolean(statusData?.modelLoaded);
  const modelVariant = statusData?.modelVariant;

  if (isInitialLoading) {
    return {
      label: "Checking",
      tone: "neutral",
      tooltip: "Checking backend, database, and model status…",
    };
  }
  if (phase === "ok") {
    return {
      label: isRefreshing ? "Checking" : "Online",
      tone: "primary",
      tooltip: `API online · DB connected (${dbBackend}) · Model loaded${
        modelVariant ? ` (${modelVariant})` : ""
      }. Click to recheck.`,
    };
  }
  if (phase === "degraded") {
    return {
      label: "Degraded",
      tone: "amber",
      tooltip: `Service degraded · DB connected: ${dbConnected} · Model loaded: ${modelLoaded}. Click to recheck.`,
    };
  }
  return {
    label: "Offline",
    tone: "danger",
    tooltip:
      error?.userMessage ||
      "Backend unreachable. Automatic recheck is active. Click to retry now.",
  };
}

/**
 * Compact 56 px sticky global header for the Madurai Land Intelligence shell.
 */
export default function AppHeader({
  city = { city_id: "madurai", name: "Madurai" },
  cities = [],
  onCityChange,
  activeView = "home",
  onNavigate,
  connection,
  onOpenEvidenceKey,
  onStartTour,
  explainRef,
  onExplain,
}) {
  const dataMode = resolveDataMode({
    phase: connection?.phase,
    trainingDataOrigin: connection?.statusData?.trainingDataOrigin,
  });
  const apiStatus = resolveApiStatus({
    phase: connection?.phase,
    isRefreshing: connection?.isRefreshing,
    statusData: connection?.statusData,
    error: connection?.error,
  });

  const navItems = [...PRIMARY_VIEWS, BUY_VIEW].map((view) => ({
    id: view.id,
    label: view.label,
    panelId: `view-panel-${view.id}`,
  }));

  function handleLinkClick(e, viewId) {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) {
      return;
    }
    e.preventDefault();
    if (onNavigate) {
      onNavigate(viewId);
    }
  }

  return (
    <>
      <a href="#main-content" className="app-shell-skip-link no-print">
        Skip to content
      </a>
      <header role="banner" className="app-shell-header no-print" data-view={activeView}>
        <div className="app-shell-header-inner">
          <a
            href={formatViewHash("home")}
            className="app-shell-wordmark"
            onClick={(e) => handleLinkClick(e, "home")}
          >
            {city.name} Land
          </a>

          <Language />
          <button type="button" ref={explainRef} onClick={onExplain}
            className="app-shell-tour-button explain-trigger">Explain this page</button>
          <nav aria-label="Primary views" className="app-shell-nav">
            <Tabs
              label="Primary views"
              items={navItems}
              activeId={activeView}
              onChange={(viewId) => onNavigate && onNavigate(viewId)}
              idPrefix="shell-nav"
              className="app-shell-tabs"
              markCurrentPage
            />
          </nav>

          <div className="app-shell-utilities">
            {activeView !== "home" && <button type="button" className="app-shell-tour-button" onClick={onStartTour}>Take a tour</button>}
            {cities.length > 0 && (
              <label className="app-shell-city">
                <span>City</span>
                <select value={city.city_id} onChange={e => onCityChange?.(e.target.value)}>
                  {cities.map(item => <option key={item.city_id} value={item.city_id}>{item.name}</option>)}
                </select>
              </label>
            )}
            <button
              type="button"
              className={`app-shell-pill app-shell-pill-${dataMode.tone}`}
              title={`${dataMode.label} — open data mode explanation`}
              aria-label={`${dataMode.label}. Open evidence key on data mode explanation.`}
              onClick={() => onOpenEvidenceKey && onOpenEvidenceKey("data-mode")}
            >
              <span
                className={`app-shell-dot app-shell-dot-${dataMode.tone}`}
                aria-hidden="true"
              />
              <span className="app-shell-pill-label-full">{dataMode.label}</span>
              <span className="app-shell-pill-label-short">{dataMode.shortLabel}</span>
            </button>

            <button
              type="button"
              role="status"
              aria-live="polite"
              className={`app-shell-pill app-shell-pill-status app-shell-pill-${apiStatus.tone}`}
              title={apiStatus.tooltip}
              aria-label={`Backend status: ${apiStatus.label}. Click to recheck.`}
              disabled={Boolean(connection?.isRefreshing)}
              onClick={() => connection?.checkNow && connection.checkNow()}
            >
              <span
                className={`app-shell-dot app-shell-dot-${apiStatus.tone}`}
                aria-hidden="true"
              />
              <span className="app-shell-pill-label-full">{apiStatus.label}</span>
              <span className="app-shell-pill-label-short">{apiStatus.label}</span>
            </button>

            <IconButton
              icon="key"
              label="Open evidence key"
              variant="quiet"
              className="app-shell-key-btn"
              onClick={() => onOpenEvidenceKey && onOpenEvidenceKey("top")}
            />

            <a
              href={formatViewHash(DATA_VIEW.id)}
              className={`app-shell-data-link ${
                activeView === DATA_VIEW.id ? "app-shell-data-link-active" : ""
              }`}
              aria-current={activeView === DATA_VIEW.id ? "page" : undefined}
              onClick={(e) => handleLinkClick(e, DATA_VIEW.id)}
            >
              {DATA_VIEW.label}
            </a>
          </div>
        </div>
      </header>
    </>
  );
}
