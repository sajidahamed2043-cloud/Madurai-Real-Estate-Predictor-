import React, { useCallback, useEffect, useRef, useState } from "react";
import { fetchSeededProjects } from "./api/client";
import { fetchLocalitiesWithClient } from "./api/httpClient";
import ComparePlotsPanel from "./components/ComparePlotsPanel";
import DocumentsPanel from "./components/DocumentsPanel";
import ExplanationPanel from "./components/ExplanationPanel";
import MaduraiMap from "./components/MaduraiMap";
import NoticesPanel from "./components/NoticesPanel";
import { OfflineStrip } from "./components/RequestStates";
import SimulatorPanel from "./components/SimulatorPanel";
import ValuationPanel from "./components/ValuationPanel";
import ValuationReport from "./components/ValuationReport";
import { MADURAI_LOCALITIES } from "./data/localities";
import { useApiRequest } from "./hooks/useApiRequest";
import { useConnectionMonitor } from "./hooks/useConnectionMonitor";
import AppHeader from "./shell/AppHeader";
import EvidenceKeyDrawer from "./shell/EvidenceKeyDrawer";
import { formatViewHash, getViewMeta, parseViewHash } from "./shell/hashNav";
import { Tabs } from "./ui";
import "./styles.css";
import "./shell/shell.css";

const VALUATE_SUBTABS = [
  { id: "valuation", label: "Valuation & Fair Price", panelId: "valuate-subpanel-valuation" },
  { id: "shap", label: "SHAP Explanation", panelId: "valuate-subpanel-shap" },
];

function getInitialView() {
  if (typeof window === "undefined") {
    return "explore";
  }
  return parseViewHash(window.location.hash);
}

export default function App() {
  const [activeView, setActiveView] = useState(getInitialView);
  const [visitedViews, setVisitedViews] = useState(() => new Set([getInitialView()]));
  const [valuateSubTab, setValuateSubTab] = useState("valuation");
  const [visitedValuateSubTabs, setVisitedValuateSubTabs] = useState(
    () => new Set(["valuation"])
  );

  const [evidenceDrawerOpen, setEvidenceDrawerOpen] = useState(false);
  const [evidenceFocusSection, setEvidenceFocusSection] = useState("top");

  const [projects, setProjects] = useState([]);
  const [simPrefill, setSimPrefill] = useState(null);

  const viewTitleRefs = useRef({});
  const hasNavigatedRef = useRef(false);

  // Pilot 1: Single global connection monitor (eliminates duplicate mount fetches)
  const connection = useConnectionMonitor();

  // Pilot 2: Initial localities load via shared client + request hook
  const localitiesReq = useApiRequest(
    ({ signal }) => fetchLocalitiesWithClient({ signal }),
    {
      immediate: true,
      isEmpty: (res) => !Array.isArray(res?.localities) || res.localities.length === 0,
      reconnectCount: connection.reconnectCount,
    }
  );
  const localities = Array.isArray(localitiesReq.data?.localities)
    ? localitiesReq.data.localities
    : [];
  const localitiesError =
    localitiesReq.error?.userMessage || localitiesReq.error?.message || "";

  // Lifted map selection state so both map clicks and DocumentsPanel "Show on map" can set it
  const [selectedLocality, setSelectedLocality] = useState(null);
  const [matchedLocalityId, setMatchedLocalityId] = useState(null);
  const [mapFocusRequest, setMapFocusRequest] = useState(null);

  // Most recent confirmed Patta/Chitta document (only review_status === "confirmed")
  const [confirmedDocument, setConfirmedDocument] = useState(null);
  // Latest valuation form inputs shared with DocumentsPanel for consistency screening
  const [valuationInputs, setValuationInputs] = useState(null);
  // In-memory snapshots for the printable Valuation Report (never persisted)
  const [latestValuation, setLatestValuation] = useState(null);
  const [latestScenario, setLatestScenario] = useState(null);
  const [latestScreening, setLatestScreening] = useState(null);
  const [reportOpen, setReportOpen] = useState(false);

  const navigateToView = useCallback((rawViewId, { syncHash = true } = {}) => {
    const nextView = parseViewHash(rawViewId);
    hasNavigatedRef.current = true;
    setReportOpen(false);
    setActiveView(nextView);
    setVisitedViews((prev) => {
      if (prev.has(nextView)) {
        return prev;
      }
      const next = new Set(prev);
      next.add(nextView);
      return next;
    });

    if (syncHash && typeof window !== "undefined") {
      const targetHash = formatViewHash(nextView);
      if (window.location.hash !== targetHash) {
        window.location.hash = targetHash;
      }
    }
  }, []);

  // Listen for browser back/forward or manual hash edits
  useEffect(() => {
    function handleHashChange() {
      if (import.meta.env.DEV && window.location.hash === "#styleguide") {
        return;
      }
      const nextView = parseViewHash(window.location.hash);
      navigateToView(nextView, { syncHash: false });
    }
    window.addEventListener("hashchange", handleHashChange);
    return () => window.removeEventListener("hashchange", handleHashChange);
  }, [navigateToView]);

  // Move focus to the active view title after navigation (accessibility)
  useEffect(() => {
    if (!hasNavigatedRef.current || reportOpen) {
      return;
    }
    const heading = viewTitleRefs.current[activeView];
    if (heading && typeof heading.focus === "function") {
      heading.focus({ preventScroll: true });
    }
  }, [activeView, reportOpen]);

  const handleOpenEvidenceKey = useCallback((section = "top") => {
    setEvidenceFocusSection(section);
    setEvidenceDrawerOpen(true);
  }, []);

  const handleSelectValuateSubTab = useCallback((subTabId) => {
    setValuateSubTab(subTabId);
    setVisitedValuateSubTabs((prev) => {
      if (prev.has(subTabId)) {
        return prev;
      }
      const next = new Set(prev);
      next.add(subTabId);
      return next;
    });
  }, []);

  const refreshProjects = useCallback(async ({ throwOnError = false } = {}) => {
    try {
      const data = await fetchSeededProjects();
      if (data && Array.isArray(data.projects)) {
        setProjects(data.projects);
        return data.projects;
      }
      return [];
    } catch (err) {
      if (throwOnError) {
        throw err;
      }
      return null;
    }
  }, []);

  useEffect(() => {
    refreshProjects();
  }, [refreshProjects]);

  const lastProjectsReconnectRef = useRef(0);
  useEffect(() => {
    if (connection.reconnectCount > lastProjectsReconnectRef.current) {
      lastProjectsReconnectRef.current = connection.reconnectCount;
      if (projects.length === 0) {
        refreshProjects();
      }
    }
  }, [connection.reconnectCount, projects.length, refreshProjects]);

  function handleSelectLocalityFromMap(loc) {
    setSelectedLocality(loc);
    // Manual pin selection clears document-matched highlight unless clicking the same matched pin
    if (!loc || loc.locality_id !== matchedLocalityId) {
      setMatchedLocalityId(null);
    }
  }

  function handleShowLocalityOnMap(localityId, localityName) {
    let target =
      localities.find((loc) => loc.locality_id === localityId) ||
      localities.find(
        (loc) =>
          localityName &&
          loc.locality_name.toLowerCase() === String(localityName).toLowerCase()
      ) ||
      null;

    if (!target && localityName) {
      const staticIdx = MADURAI_LOCALITIES.findIndex(
        (loc) => loc.name.toLowerCase() === String(localityName).toLowerCase()
      );
      if (staticIdx >= 0) {
        const ref = MADURAI_LOCALITIES[staticIdx];
        target = {
          locality_id: localityId ?? staticIdx + 1,
          locality_name: ref.name,
          latitude: ref.latitude,
          longitude: ref.longitude,
          zone_type: ref.zone_type,
          urban_rural: null,
          avg_price_per_sqft: null,
        };
      }
    }

    if (!target) {
      return;
    }

    setSelectedLocality(target);
    setMatchedLocalityId(target.locality_id);
    setMapFocusRequest({
      latitude: target.latitude,
      longitude: target.longitude,
      localityId: target.locality_id,
      timestamp: Date.now(),
    });
    navigateToView("explore");
  }

  function handleSimulateProject(project) {
    if (!project?.simulator_status || !project?.simulator_project_type) {
      return;
    }
    setSimPrefill({
      projectName: project.name,
      localityId: project.locality_id != null ? String(project.locality_id) : "1",
      projectType: project.simulator_project_type,
      status: project.simulator_status,
      distanceKm:
        project.distance_km_to_locality != null
          ? String(project.distance_km_to_locality)
          : "0",
      sourceKind: project.source_kind,
      provenanceStatus: project.provenance_status,
      timestamp: Date.now(),
    });
    navigateToView("what-if");
  }

  function renderViewSection(viewId, content) {
    const meta = getViewMeta(viewId);
    const isActive = !reportOpen && activeView === viewId;
    return (
      <section
        key={viewId}
        id={`view-panel-${viewId}`}
        role="region"
        aria-labelledby={`view-title-${viewId}`}
        hidden={!isActive}
        className="app-shell-view"
      >
        <h1
          id={`view-title-${viewId}`}
          ref={(el) => {
            viewTitleRefs.current[viewId] = el;
          }}
          tabIndex={-1}
          className="app-shell-view-title"
        >
          {meta.title}
        </h1>
        {content}
      </section>
    );
  }

  return (
    <div className="min-h-screen flex flex-col app-shell">
      <AppHeader
        activeView={reportOpen ? "" : activeView}
        onNavigate={(viewId) => navigateToView(viewId)}
        connection={connection}
        onOpenEvidenceKey={handleOpenEvidenceKey}
      />

      <OfflineStrip
        visible={connection.phase === "offline"}
        isRefreshing={connection.isRefreshing}
        onRecheck={connection.checkNow}
      />

      <main id="main-content" className="app-shell-main">
        {reportOpen && (
          <div className="app-shell-view">
            <ValuationReport
              valuation={latestValuation}
              scenario={latestScenario}
              screening={latestScreening}
              onBack={() => setReportOpen(false)}
            />
          </div>
        )}

        {visitedViews.has("explore") &&
          renderViewSection(
            "explore",
            <div className="map-tab-container">
              <MaduraiMap
                localities={localities}
                localitiesError={localitiesError}
                localitiesRequest={localitiesReq}
                projects={projects}
                selectedLocality={selectedLocality}
                onSelectLocality={handleSelectLocalityFromMap}
                matchedLocalityId={matchedLocalityId}
                focusRequest={mapFocusRequest}
                onSimulateProject={handleSimulateProject}
                isVisible={!reportOpen && activeView === "explore"}
              />
            </div>
          )}

        {visitedViews.has("valuate") &&
          renderViewSection(
            "valuate",
            <>
              <div className="app-shell-subtabs-wrap no-print">
                <Tabs
                  label="Valuate views"
                  items={VALUATE_SUBTABS}
                  activeId={valuateSubTab}
                  onChange={handleSelectValuateSubTab}
                  idPrefix="valuate-subtab"
                />
              </div>
              {visitedValuateSubTabs.has("valuation") && (
                <div
                  id="valuate-subpanel-valuation"
                  role="tabpanel"
                  hidden={valuateSubTab !== "valuation"}
                >
                  <ValuationPanel
                    localities={localities}
                    localitiesError={localitiesError}
                    confirmedDocument={confirmedDocument}
                    onInputsChange={setValuationInputs}
                    onValuationResult={setLatestValuation}
                    onOpenReport={() => setReportOpen(true)}
                  />
                </div>
              )}
              {visitedValuateSubTabs.has("shap") && (
                <div
                  id="valuate-subpanel-shap"
                  role="tabpanel"
                  hidden={valuateSubTab !== "shap"}
                >
                  <ExplanationPanel localities={localities} />
                </div>
              )}
            </>
          )}

        {visitedViews.has("compare") &&
          renderViewSection(
            "compare",
            <ComparePlotsPanel localities={localities} localitiesError={localitiesError} />
          )}

        {visitedViews.has("what-if") &&
          renderViewSection(
            "what-if",
            <SimulatorPanel
              localities={localities}
              prefill={simPrefill}
              onScenarioResult={setLatestScenario}
            />
          )}

        {visitedViews.has("verify") &&
          renderViewSection(
            "verify",
            <DocumentsPanel
              localities={localities}
              onShowLocalityOnMap={handleShowLocalityOnMap}
              valuationInputs={valuationInputs}
              onScreeningResult={setLatestScreening}
              onDocumentConfirmed={(doc) => {
                if (doc && doc.review_status === "confirmed") {
                  setConfirmedDocument(doc);
                }
              }}
            />
          )}

        {visitedViews.has("data") &&
          renderViewSection(
            "data",
            <NoticesPanel
              localities={localities}
              projects={projects}
              onRefreshProjects={refreshProjects}
              onSimulateProject={handleSimulateProject}
            />
          )}
      </main>

      <EvidenceKeyDrawer
        open={evidenceDrawerOpen}
        onClose={() => setEvidenceDrawerOpen(false)}
        focusSection={evidenceFocusSection}
        phase={connection.phase}
        trainingDataOrigin={connection.statusData?.trainingDataOrigin}
      />
    </div>
  );
}
