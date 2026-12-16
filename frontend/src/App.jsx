import React, { useCallback, useEffect, useRef, useState } from "react";
import { fetchSeededProjects } from "./api/client";
import { fetchLocalitiesWithClient } from "./api/httpClient";
import ComparePlotsPanel from "./components/ComparePlotsPanel";
import DocumentsPanel from "./components/DocumentsPanel";
import EvidenceKey from "./components/EvidenceKey";
import ExplanationPanel from "./components/ExplanationPanel";
import HealthBadge from "./components/HealthBadge";
import MaduraiMap from "./components/MaduraiMap";
import NoticesPanel from "./components/NoticesPanel";
import { OfflineStrip } from "./components/RequestStates";
import SimulatorPanel from "./components/SimulatorPanel";
import ValuationPanel from "./components/ValuationPanel";
import ValuationReport from "./components/ValuationReport";
import { MADURAI_LOCALITIES } from "./data/localities";
import { useApiRequest } from "./hooks/useApiRequest";
import { useConnectionMonitor } from "./hooks/useConnectionMonitor";
import "./styles.css";

const TABS = [
  { id: "map", label: "Madurai Map" },
  { id: "valuation", label: "Valuation & Fair Price" },
  { id: "compare", label: "Compare Plots" },
  { id: "explanation", label: "SHAP Explanation" },
  { id: "simulator", label: "What-If Simulator" },
  { id: "documents", label: "Patta / Chitta" },
  { id: "notices", label: "Projects & Notices" },
];

export default function App() {
  const [activeTab, setActiveTab] = useState("map");
  const [projects, setProjects] = useState([]);
  const [simPrefill, setSimPrefill] = useState(null);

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
    setActiveTab("map");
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
    setActiveTab("simulator");
  }

  return (
    <div className="min-h-screen flex flex-col app-shell">
      {/* Persistent Demo-Data Disclaimer Banner */}
      <div className="demo-banner no-print" role="status">
        Demo data: synthetic parcels and projects. Not for real valuation decisions.
      </div>
      <div className="no-print">
        <EvidenceKey />
      </div>

      {/* Top Navigation / Header */}
      <header className="app-header no-print px-6 py-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight app-title">
            Madurai Land Price Intelligence
          </h1>
          <p className="text-xs app-subtitle">
            Explainable Parcel Valuation &amp; Infrastructure Impact System — Madurai, Tamil Nadu
          </p>
        </div>
        <HealthBadge
          phase={connection.phase}
          isRefreshing={connection.isRefreshing}
          statusData={connection.statusData}
          error={connection.error}
          onRefresh={connection.checkNow}
        />
      </header>
      <OfflineStrip
        visible={connection.phase === "offline"}
        isRefreshing={connection.isRefreshing}
        onRecheck={connection.checkNow}
      />

      {/* Panel Switcher */}
      <nav className="tab-bar no-print" aria-label="Workspace panels">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            className={`tab-button ${!reportOpen && activeTab === tab.id ? "active" : ""}`}
            onClick={() => {
              setReportOpen(false);
              setActiveTab(tab.id);
            }}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      {/* Main Content Workspace */}
      <main className="flex-1 p-4 sm:p-6 flex flex-col">
        {reportOpen ? (
          <ValuationReport
            valuation={latestValuation}
            scenario={latestScenario}
            screening={latestScreening}
            onBack={() => setReportOpen(false)}
          />
        ) : (
          <>
        {activeTab === "map" && (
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
            />
          </div>
        )}
        {activeTab === "valuation" && (
          <ValuationPanel
            localities={localities}
            localitiesError={localitiesError}
            confirmedDocument={confirmedDocument}
            onInputsChange={setValuationInputs}
            onValuationResult={setLatestValuation}
            onOpenReport={() => setReportOpen(true)}
          />
        )}
        {activeTab === "compare" && (
          <ComparePlotsPanel localities={localities} localitiesError={localitiesError} />
        )}
        {activeTab === "explanation" && <ExplanationPanel localities={localities} />}
        {activeTab === "simulator" && (
          <SimulatorPanel
            localities={localities}
            prefill={simPrefill}
            onScenarioResult={setLatestScenario}
          />
        )}
        {activeTab === "documents" && (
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
        {activeTab === "notices" && (
          <NoticesPanel
            localities={localities}
            projects={projects}
            onRefreshProjects={refreshProjects}
            onSimulateProject={handleSimulateProject}
          />
        )}
          </>
        )}
      </main>
    </div>
  );
}
