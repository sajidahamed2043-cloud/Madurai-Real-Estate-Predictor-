import Illustration from "./ui/Illustration";
import "./ui/visuals.css";
import React, { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { apiClient, setApiCity } from "./api/httpClient";
import {
  fetchLocalitiesWithClient,
  fetchProjectsWithClient,
} from "./api/httpClient";
import DocumentsPanel from "./components/DocumentsPanel";
import { OfflineStrip } from "./components/RequestStates";
import { MADURAI_LOCALITIES } from "./data/localities";
import ExploreView from "./explore/ExploreView";
import { useApiRequest } from "./hooks/useApiRequest";
import { useConnectionMonitor } from "./hooks/useConnectionMonitor";
import AppHeader from "./shell/AppHeader";
import Tour from "./shell/GuidedTour";
import { TOUR_STEPS } from "./shell/tourSteps";
import { createCityScope } from "./shell/cityScope";
import EvidenceKeyDrawer from "./shell/EvidenceKeyDrawer";
import { formatViewHash, getViewMeta, parseViewHash, VIEW_PURPOSES } from "./shell/hashNav";
import ValuateView from "./valuate/ValuateView";
import WhatIfView from "./whatif/WhatIfView";
import "./styles.css";
import "./shell/shell.css";

const PinValuation = React.lazy(() => import("./valuate/PinValuation"));
const BuyCheck = React.lazy(() => import("./buy/BuyCheck"));
const CompareView = React.lazy(() => import("./compare/CompareView"));
const PageGuide = React.lazy(() => import("./shell/PageGuide"));
const Welcome = React.lazy(() => import("./shell/Welcome"));
const PlanView = React.lazy(() => import("./plan/PlanView"));
const NoticesPanel = React.lazy(() => import("./components/NoticesPanel"));
const ValuationReport = React.lazy(() => import("./components/ValuationReport"));
const CityModelPanel = React.lazy(() => import("./valuate/CityModelPanel"));

function getInitialView() {
  if (typeof window === "undefined") {
    return "home";
  }
  return parseViewHash(window.location.hash);
}

const DEFAULT_CITY = { city_id: "madurai", name: "Madurai", map_center: [9.9252, 78.1198] };

export default function App() {
  const [cities, setCities] = useState([DEFAULT_CITY]);
  const [cityId, setCityId] = useState("madurai");
  useEffect(() => {
    const controller = new AbortController();
    apiClient.get("/api/v1/cities", { signal: controller.signal })
      .then(data => { if (Array.isArray(data.cities)) setCities(data.cities); })
      .catch(() => {});
    return () => controller.abort();
  }, []);
  function switchCity(id) {
    if (!cities.some(city => city.city_id === id)) return;
    setApiCity(id);
    setCityId(id);
  }
  const city = cities.find(item => item.city_id === cityId) || DEFAULT_CITY;
  useEffect(() => {
    document.title = `${city.name} Land Intelligence`;
  }, [city.name]);
  return createCityScope(AppContent, cityId, { city, cities, onCityChange: switchCity });
}

function AppContent({ city, cities, onCityChange }) {
  const [explaining, setExplaining] = useState(false);
  const explainRef = useRef(null);
  const [tourStep, setTourStep] = useState(null);
  const skipTour = useCallback(() => setTourStep(null), []);
  useEffect(() => {
    if (!window.location.hash) window.history.replaceState(window.history.state, "", "#home");
  }, []);
  const [activeView, setActiveView] = useState(getInitialView);
  const [visitedViews, setVisitedViews] = useState(() => new Set([getInitialView()]));

  const [evidenceDrawerOpen, setEvidenceDrawerOpen] = useState(false);
  const [evidenceFocusSection, setEvidenceFocusSection] = useState("top");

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

  // Phase 5: Infrastructure projects load via shared client + request hook
  const projectsReq = useApiRequest(
    ({ signal }) => fetchProjectsWithClient({ signal }),
    {
      immediate: city.city_id === "madurai",
      isEmpty: (res) => !Array.isArray(res?.projects) || res.projects.length === 0,
      reconnectCount: connection.reconnectCount,
    }
  );
  const projects = Array.isArray(projectsReq.data?.projects)
    ? projectsReq.data.projects
    : [];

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
  const [spot, setSpot] = useState(null);
  const [latestScreening, setLatestScreening] = useState(null);
  const [reportOpen, setReportOpen] = useState(false);

  const navigateToView = useCallback((rawViewId, { syncHash = true } = {}) => {
    const nextView = parseViewHash(rawViewId);
    hasNavigatedRef.current = true;
    setExplaining(false);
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
  useEffect(() => {
    if (tourStep !== null) navigateToView(TOUR_STEPS[tourStep].view);
  }, [tourStep, navigateToView]);

  // Listen for browser back/forward or manual hash edits
  useEffect(() => {
    function handleHashChange() {
      if (import.meta.env.DEV && window.location.hash === "#styleguide") {
        return;
      }
      const nextView = parseViewHash(window.location.hash);
      setTourStep(step => TOUR_STEPS[step]?.view === nextView ? step : null);
      navigateToView(nextView, { syncHash: false });
    }
    window.addEventListener("hashchange", handleHashChange);
    return () => window.removeEventListener("hashchange", handleHashChange);
  }, [navigateToView]);

  // Move focus to the active view title after navigation (accessibility)
  useEffect(() => {
    if (!hasNavigatedRef.current || reportOpen || tourStep !== null) {
      return;
    }
    window.scrollTo(0, 0);
    const heading = viewTitleRefs.current[activeView];
    if (heading && typeof heading.focus === "function") {
      heading.focus({ preventScroll: true });
    }
  }, [activeView, reportOpen, tourStep]);

  const handleOpenEvidenceKey = useCallback((section = "top") => {
    setEvidenceFocusSection(section);
    setEvidenceDrawerOpen(true);
  }, []);

  const refreshProjects = useCallback(async ({ throwOnError = false } = {}) => {
    const data = await projectsReq.execute();
    if (data && Array.isArray(data.projects)) {
      return data.projects;
    }
    if (throwOnError && projectsReq.error) {
      throw projectsReq.error;
    }
    return [];
  }, [projectsReq]);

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
        <div className="illustrated-heading">
          <Illustration kind={viewId}/>
          <div>
            <h1
              id={`view-title-${viewId}`}
              ref={(el) => {
                viewTitleRefs.current[viewId] = el;
              }}
              tabIndex={-1}
              className="app-shell-view-title"
            >
              {viewId === "explore" ? `Explore ${city.name}` : meta.title}
            </h1>
            <p className="app-shell-view-purpose">{VIEW_PURPOSES[viewId]}</p>
          </div>
        </div>
        {city.city_id !== "madurai" && !["explore", "plan", "valuate"].includes(viewId)
          ? <p role="status">{["valuate", "compare", "what-if"].includes(viewId)
              ? "Model unavailable for this city."
              : "This service is unavailable for this city."}</p>
          : content}
      </section>
    );
  }

  return (
    <div className="min-h-screen flex flex-col app-shell">
      <AppHeader
        city={city}
        cities={cities}
        onCityChange={onCityChange}
        activeView={reportOpen ? "" : activeView}
        onNavigate={(viewId) => navigateToView(viewId)}
        connection={connection}
        onOpenEvidenceKey={handleOpenEvidenceKey}
        explainRef={explainRef}
        onExplain={() => { skipTour(); setExplaining(true); }}
        onStartTour={() => { setExplaining(false); setTourStep(0); }}
      />
      {explaining && <Suspense fallback={<span role="status">Loading guide...</span>}>
        <PageGuide page={activeView} close={() => {
          setExplaining(false);
          explainRef.current?.focus({ preventScroll: true });
        }} />
      </Suspense>}
      {tourStep !== null && <Tour step={tourStep}
        onBack={() => setTourStep(value => Math.max(0, value - 1))}
        onNext={() => setTourStep(value => value === TOUR_STEPS.length - 1 ? null : value + 1)}
        onSkip={skipTour} />}

      <OfflineStrip
        visible={connection.phase === "offline"}
        isRefreshing={connection.isRefreshing}
        onRecheck={connection.checkNow}
      />

      <main id="main-content" className="app-shell-main">
        {reportOpen && (
          <div className="app-shell-view">
            <Suspense fallback={<div role="status">Loading valuation report…</div>}>
              <ValuationReport
                valuation={latestValuation}
                scenario={latestScenario}
                screening={latestScreening}
                onBack={() => setReportOpen(false)}
              />
            </Suspense>
          </div>
        )}

        {activeView === "home" && !reportOpen && (
          <Suspense fallback={<div role="status">Loading welcome page...</div>}>
            <Welcome city={city.name} onStart={() => { setExplaining(false); setTourStep(0); }}
              titleRef={node => { viewTitleRefs.current.home = node; }} />
          </Suspense>
        )}

        {visitedViews.has("explore") &&
          renderViewSection(
            "explore",
            <ExploreView
              city={city}
              localities={localities}
              localitiesRequest={localitiesReq}
              projects={projects}
              projectsRequest={projectsReq}
              selectedLocality={selectedLocality}
              onSelectLocality={handleSelectLocalityFromMap}
              matchedLocalityId={matchedLocalityId}
              focusRequest={mapFocusRequest}
              onValueSpot={city.city_id === "madurai" ? point => {
                setSpot(point);
                navigateToView("valuate");
              } : null}
              onSimulateProject={handleSimulateProject}
              isVisible={!reportOpen && activeView === "explore"}
            />
          )}

        {visitedViews.has("valuate") &&
          renderViewSection(
            "valuate",
            <>
            <Suspense fallback={<p role="status">Loading model information…</p>}>
              <CityModelPanel cityId={city.city_id} localities={localities} />
            </Suspense>
            {spot && <Suspense fallback={<p role="status">Loading map spot valuation…</p>}>
              <PinValuation key={spot.lat + "," + spot.lng} spot={spot} onClose={() => setSpot(null)} />
            </Suspense>}
            <div hidden={Boolean(spot)}>
            {city.city_id === "madurai" && <ValuateView
              localities={localities}
              connection={connection}
              confirmedDocument={confirmedDocument}
              onInputsChange={setValuationInputs}
              onValuationResult={setLatestValuation}
              onOpenReport={() => setReportOpen(true)}
              onNavigateToExplore={() => navigateToView("explore")}
            />}
            </div>
            </>
          )}

        {visitedViews.has("compare") &&
          renderViewSection(
            "compare",
            <Suspense fallback={<p role="status">Loading comparison tools...</p>}>
              <CompareView localities={localities} connection={connection} />
            </Suspense>
          )}

        {visitedViews.has("what-if") &&
          renderViewSection(
            "what-if",
            <WhatIfView
              localities={localities}
              connection={connection}
              prefill={simPrefill}
              onScenarioResult={setLatestScenario}
            />
          )}

        {visitedViews.has("plan") &&
          renderViewSection(
            "plan",
            <Suspense fallback={<div style={{ padding: "1rem" }}>Loading Plan editor…</div>}>
              {city.city_id === "madurai"
                ? <PlanView latitude={city.map_center?.[0]} cityId={city.city_id} isVisible={!reportOpen && activeView === "plan"} />
                : <p role="status">Building rules unavailable for this city.</p>}
            </Suspense>
          )}

        {visitedViews.has("verify") &&
          renderViewSection(
            "verify",
            <DocumentsPanel
              localities={localities}
              onShowLocalityOnMap={handleShowLocalityOnMap}
              valuationInputs={valuationInputs}
              onScreeningResult={result => setLatestScreening(result && { ...result, cityId: city.city_id })}
              onDocumentConfirmed={(doc) => {
                setLatestScreening(null);
                setConfirmedDocument(doc?.review_status === "confirmed" ? doc : null);
              }}
            />
          )}

        {visitedViews.has("buy") && renderViewSection("buy",
          <Suspense fallback={<p role="status">Loading Buy Check…</p>}>
            <BuyCheck cityId={city.city_id} localities={localities} loading={localitiesReq.loading} screening={latestScreening} documentId={confirmedDocument?.id} />
          </Suspense>
        )}

        {visitedViews.has("data") &&
          renderViewSection(
            "data",
            <Suspense fallback={<p role="status">Loading Data and Notices…</p>}>
              <NoticesPanel
              offline={connection.phase === "offline"}
              localities={localities}
              projects={projects}
              onRefreshProjects={refreshProjects}
              onSimulateProject={handleSimulateProject}
              />
            </Suspense>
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
