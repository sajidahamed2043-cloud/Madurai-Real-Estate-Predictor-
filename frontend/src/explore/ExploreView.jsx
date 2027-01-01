import { mapSpot } from "./mapSpot";
import "./mapSpot.css";
import { MADURAI_CENTER } from "../data/localities";
import React, { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Circle,
  CircleMarker,
  MapContainer,
  TileLayer,
  Tooltip,
  useMap,
  useMapEvents,
} from "react-leaflet";
import { fetchLocalityContextWithClient } from "../api/httpClient";
import EvidenceBadge from "../components/EvidenceBadge";
import { EmptyState, ErrorState, LoadingState, OfflineState } from "../components/RequestStates";
import { useApiRequest } from "../hooks/useApiRequest";
import { Badge, Button, Card, Divider, Field, IconButton, Select, Tabs, TextInput } from "../ui";
import { resolveEvidenceKindFromProvenance } from "../utils/sourceProvenance";
import { formatInr } from "../valuate/formatters";
import LocalityBriefTab from "./LocalityBriefTab";
import {
  computePriceBands,
  filterAndSortLocalities,
  formatProjectSourceLabel,
  formatProjectStatusText,
  getPriceBand,
  partitionLocalitiesByCoords,
  resolveSafeOrigin,
} from "./exploreLogic";
import {
  PRICE_3D_FALLBACK_MESSAGES,
  PRICE_3D_LEGEND_TEXT,
} from "./price3dLogic";
import "./explore.css";

const PriceColumns3D = React.lazy(() => import("./PriceColumns3D"));

class Price3DErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }
  static getDerivedStateFromError() {
    return { hasError: true };
  }
  componentDidCatch() {
    if (this.props.onError) {
      this.props.onError(PRICE_3D_FALLBACK_MESSAGES.chunk_failed);
    }
  }
  render() {
    if (this.state.hasError) return null;
    return this.props.children;
  }
}


const DEFAULT_ZOOM = 12;
const FOCUS_ZOOM = 14;

const LANDMARK_LABELS = [
  { key: "main_road", label: "Main road" },
  { key: "bus_stand", label: "Bus stand" },
  { key: "railway", label: "Railway station" },
  { key: "hospital", label: "Hospital" },
  { key: "school", label: "School" },
  { key: "commercial_hub", label: "Commercial hub" },
  { key: "city_centre", label: "City centre" },
];

function MapFocusController({ focusRequest, selectedLocality }) {
  const map = useMap();

  useEffect(() => {
    if (focusRequest && focusRequest.latitude != null && focusRequest.longitude != null) {
      map.flyTo([focusRequest.latitude, focusRequest.longitude], FOCUS_ZOOM, { duration: 0.5 });
    }
  }, [map, focusRequest]);

  useEffect(() => {
    if (
      selectedLocality &&
      Number.isFinite(Number(selectedLocality.latitude)) &&
      Number.isFinite(Number(selectedLocality.longitude))
    ) {
      map.panTo([Number(selectedLocality.latitude), Number(selectedLocality.longitude)], {
        animate: true,
        duration: 0.35,
      });
    }
  }, [map, selectedLocality]);

  return null;
}

function MapVisibilityResizer({ isVisible }) {
  const map = useMap();

  useEffect(() => {
    if (!isVisible) return undefined;
    const rafId = window.requestAnimationFrame(() => {
      map.invalidateSize({ animate: false });
    });
    return () => window.cancelAnimationFrame(rafId);
  }, [map, isVisible]);

  return null;
}

function TileErrorWatcher({ onTileError, onTileLoad }) {
  return (
    <TileLayer
      attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
      url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      eventHandlers={{
        tileerror: () => onTileError && onTileError(),
        tileload: () => onTileLoad && onTileLoad(),
      }}
    />
  );
}

function statusBadgeTone(status) {
  const s = String(status || "").toLowerCase();
  if (s === "completed") return "success";
  if (s === "on_hold" || s === "cancelled") return "danger";
  if (s === "proposed" || s === "announced") return "warning";
  return "info";
}

function LocalityDetailPanel({
  locality,
  projects = [],
  projectsRequest = null,
  isMatchedFromDocument = false,
  onSimulateProject = null,
  onClose,
}) {
  const [activeTab, setActiveTab] = useState("summary");
  const ctxReq = useApiRequest(
    ({ signal, args }) => fetchLocalityContextWithClient(args[0], { signal }),
    { immediate: false }
  );

  useEffect(() => {
    if (locality?.locality_id != null) {
      ctxReq.execute(locality.locality_id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [locality?.locality_id]);

  if (!locality) return null;

  const origin = resolveSafeOrigin(locality);
  const hasPrice =
    locality.avg_price_per_sqft != null && Number.isFinite(Number(locality.avg_price_per_sqft));
  const landmarks = ctxReq.data?.nearest_landmarks || null;

  return (
    <Card
      className="exp-detail-card"
      title={locality.locality_name}
      subtitle={`Zone: ${locality.zone_type}${
        locality.urban_rural ? ` (${locality.urban_rural})` : ""
      }`}
      actions={
        <IconButton icon="close" label="Close locality details" variant="quiet" onClick={onClose} />
      }
    >
      <div className="exp-detail-tabs">
        <Tabs
          label="Locality detail view"
          items={[
            { id: "summary", label: "Summary" },
            { id: "brief", label: "Brief" },
          ]}
          activeId={activeTab}
          onChange={setActiveTab}
        />
      </div>

      {activeTab === "brief" ? (
        <LocalityBriefTab localityId={locality.locality_id} />
      ) : (
      <div className="exp-detail-stack">
        {isMatchedFromDocument && (
          <Badge tone="info">Matched locality (approximate centre only)</Badge>
        )}

        <div className="exp-detail-price-block">
          <div className="exp-detail-price-head">
            <span className="exp-detail-label">Average of model training parcels</span>
            <EvidenceBadge
              kind={origin === "synthetic" ? "synthetic" : resolveEvidenceKindFromProvenance(locality.provenance)}
              sourceNote={locality.provenance?.source_name || "Locality average rate"}
            />
          </div>
          <div className="exp-detail-price exp-tabular">
            {hasPrice ? `${formatInr(locality.avg_price_per_sqft)} / sq ft` : "Unavailable"}
          </div>
          <div className="exp-detail-meta">
            {locality.parcel_count != null
              ? `${Number(locality.parcel_count).toLocaleString("en-IN")} training parcels`
              : "Parcel count unavailable"}
            {Number.isFinite(Number(locality.latitude)) &&
            Number.isFinite(Number(locality.longitude))
              ? ` · ${Number(locality.latitude).toFixed(4)}° N, ${Number(
                  locality.longitude
                ).toFixed(4)}° E (approximate centre)`
              : " · No map position"}
          </div>
        </div>

        <Divider label={`Linked infrastructure projects (${projects.length})`} />

        {projectsRequest?.state === "loading" && (
          <LoadingState label="Loading linked projects…" compact />
        )}
        {projectsRequest?.state === "error" && (
          <ErrorState
            error={projectsRequest.error}
            fallbackMessage="Could not load infrastructure projects."
            onRetry={projectsRequest.retry}
          />
        )}
        {projectsRequest?.state === "offline" && (
          <OfflineState
            message="Infrastructure projects unavailable while offline."
            onRetry={projectsRequest.retry}
          />
        )}

        {projectsRequest?.state !== "error" &&
          projectsRequest?.state !== "offline" &&
          (projects.length === 0 ? (
            <p className="exp-muted">No linked infrastructure projects for this locality.</p>
          ) : (
            <ul className="exp-project-list">
              {projects.map((proj) => {
                const url = proj.provenance?.source_url || proj.source_url || "";
                const sourceLabel = formatProjectSourceLabel(proj);
                const statusText = formatProjectStatusText(proj.status);
                const announcedDate = proj.provenance?.as_of || null;
                const canSimulate = Boolean(
                  onSimulateProject && proj.simulator_status && proj.simulator_project_type
                );
                return (
                  <li
                    key={`${proj.source_kind}-${proj.name}`}
                    className="exp-project-item"
                  >
                    <div className="exp-project-name">{proj.name}</div>
                    <div className="exp-project-meta">
                      <Badge tone={statusBadgeTone(proj.status)}>Status: {statusText}</Badge>
                      <EvidenceBadge
                        kind={resolveEvidenceKindFromProvenance(proj.provenance, {
                          context: "project",
                        })}
                        sourceNote={proj.note || proj.source_authority || ""}
                      />
                      {proj.provenance?.verified ? (
                        <Badge tone="success">Reviewer approved</Badge>
                      ) : (
                        <Badge tone="neutral">Not verified</Badge>
                      )}
                    </div>
                    <div className="exp-project-foot">
                      {announcedDate && (
                        <span className="exp-muted">Date: {announcedDate}</span>
                      )}
                      {url ? (
                        <a
                          href={url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="exp-source-link"
                        >
                          {sourceLabel}
                        </a>
                      ) : (
                        <span className="exp-muted">{sourceLabel}</span>
                      )}
                    </div>
                    {canSimulate && (
                      <div>
                        <Button
                          variant="quiet"
                          size="sm"
                          onClick={() => onSimulateProject(proj)}
                        >
                          Simulate in What-If
                        </Button>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          ))}

        <Divider label="Reference landmarks" />
        <p className="exp-muted exp-landmark-disclaimer">
          Reference landmark, not verified against a real place.
        </p>

        {ctxReq.state === "loading" && (
          <LoadingState label="Loading reference landmarks…" compact />
        )}
        {ctxReq.state === "error" && (
          <ErrorState
            error={ctxReq.error}
            fallbackMessage="Could not load reference landmarks."
            onRetry={() => ctxReq.execute(locality.locality_id)}
          />
        )}
        {landmarks && (
          <ul className="exp-landmark-list">
            {LANDMARK_LABELS.map(({ key, label }) => {
              const lm = landmarks[key];
              return (
                <li key={key} className="exp-landmark-row">
                  <span className="exp-landmark-label">{label}</span>
                  <span className="exp-landmark-val exp-tabular">
                    {lm ? `${lm.name} — ${Number(lm.distance_km).toFixed(2)} km` : "—"}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </div>
      )}
    </Card>
  );
}

/**
 * Phase 5 Explore screen:
 * - Left panel: search, sort, price-band filter, keyboard-navigable list, "No map position"
 * - Right panel: Leaflet CircleMarker map with 4-step forest-to-terracotta legend, offline tile note
 * - Detail panel: selected locality rate, parcel count, linked projects, reference landmarks
 */
function SpotMapClick({ onPoint }) {
  useMapEvents({ click: ({ latlng }) => onPoint([latlng.lat.toFixed(6), latlng.lng.toFixed(6)]) });
  return null;
}

export default function ExploreView({
  city = { name: "Madurai", map_center: MADURAI_CENTER },
  localities = [],
  localitiesRequest = null,
  projects = [],
  projectsRequest = null,
  selectedLocality = null,
  onSelectLocality = null,
  matchedLocalityId = null,
  focusRequest = null,
  onSimulateProject = null,
  isVisible = true,
  onValueSpot = null,
}) {
  const [[latitude, longitude], setCoordinates] = useState(["", ""]);
  const point = mapSpot(latitude, longitude);
  const [query, setQuery] = useState("");
  const [sortBy, setSortBy] = useState("price_desc");
  const [bandId, setBandId] = useState("all");
  const [viewMode, setViewMode] = useState("map"); // "map" | "3d"
  const [fallback3dMessage, setFallback3dMessage] = useState("");
  const [tilesUnavailable, setTilesUnavailable] = useState(false);

  const handle3DFallback = useCallback((message) => {
    setFallback3dMessage(message || PRICE_3D_FALLBACK_MESSAGES.no_webgl);
    setViewMode("map");
  }, []);

  const rowRefs = useRef({});
  const tileErrorCountRef = useRef(0);

  const bands = useMemo(() => computePriceBands(localities), [localities]);
  const { withCoords, withoutCoords } = useMemo(
    () => partitionLocalitiesByCoords(localities),
    [localities]
  );

  const filteredLocalities = useMemo(
    () => filterAndSortLocalities(withCoords, { query, bandId, sortBy, bands }),
    [withCoords, query, bandId, sortBy, bands]
  );

  const anyNonReal = useMemo(
    () => localities.some((loc) => resolveSafeOrigin(loc) !== "real"),
    [localities]
  );

  const linkedProjects = useMemo(() => {
    if (!selectedLocality) return [];
    return projects.filter((p) => p.locality_id === selectedLocality.locality_id);
  }, [projects, selectedLocality]);

  const matchedLocality = useMemo(() => {
    if (matchedLocalityId == null) return null;
    return withCoords.find((l) => l.locality_id === matchedLocalityId) || null;
  }, [withCoords, matchedLocalityId]);

  // Scroll selected locality row into view when selected from a map marker
  useEffect(() => {
    if (!selectedLocality?.locality_id) return;
    const el = rowRefs.current[selectedLocality.locality_id];
    if (el && typeof el.scrollIntoView === "function") {
      el.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  }, [selectedLocality?.locality_id]);

  function handleClearFilters() {
    setQuery("");
    setBandId("all");
    setSortBy("price_desc");
  }

  function handleTileError() {
    tileErrorCountRef.current += 1;
    if (tileErrorCountRef.current >= 2) {
      setTilesUnavailable(true);
    }
  }

  function handleTileLoad() {
    tileErrorCountRef.current = 0;
    setTilesUnavailable(false);
  }

  const bandOptions = [
    { value: "all", label: "All price bands" },
    ...bands.map((b) => ({
      value: String(b.id),
      label: `${formatInr(b.min)} – ${formatInr(b.max)}`,
    })),
  ];

  const sortOptions = [
    { value: "price_desc", label: "Price: high to low" },
    { value: "price_asc", label: "Price: low to high" },
    { value: "name_asc", label: "Name: A to Z" },
  ];

  return (
    <div className="exp-root">
      {localitiesRequest?.state === "loading" && (
        <LoadingState label={`Loading ${city.name} localities…`} compact />
      )}
      {localitiesRequest?.state === "empty" && (
        <EmptyState
          title={`No ${city.name} localities were returned.`}
          nextStep="Check that the parcel dataset is loaded on the backend, then retry."
          actionLabel="Retry"
          onAction={localitiesRequest.retry}
        />
      )}
      {localitiesRequest?.state === "offline" && (
        <OfflineState
          message="Cannot load live locality prices while the backend is offline."
          note="Live map data will recover automatically once reconnected."
          onRetry={localitiesRequest.retry}
        />
      )}
      {localitiesRequest?.state === "error" && (
        <ErrorState
          error={localitiesRequest.error}
          fallbackMessage={`Could not load ${city.name} localities.`}
          onRetry={localitiesRequest.retry}
        />
      )}

      <div className="exp-layout">
        <aside className="exp-sidebar" aria-label="Locality filter and list">
          <Card title={`Localities (${filteredLocalities.length})`}>
            <div className="exp-filters">
              <Field label="Search locality">
                <TextInput
                  placeholder="Type a locality name…"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </Field>

              <div className="exp-filter-grid">
                <Field label="Price band">
                  <Select
                    value={bandId}
                    options={bandOptions}
                    onChange={(e) => setBandId(e.target.value)}
                  />
                </Field>
                <Field label="Sort by">
                  <Select
                    value={sortBy}
                    options={sortOptions}
                    onChange={(e) => setSortBy(e.target.value)}
                  />
                </Field>
              </div>
            </div>

            <div className="exp-list-wrap">
              {filteredLocalities.length === 0 ? (
                <EmptyState
                  title="No localities match your filters."
                  nextStep="Try a different name or clear the active price-band filter."
                  actionLabel="Clear filters"
                  onAction={handleClearFilters}
                />
              ) : (
                <ul className="exp-list" role="listbox" aria-label={`${city.name} localities`}>
                  {filteredLocalities.map((loc) => {
                    const isSelected = selectedLocality?.locality_id === loc.locality_id;
                    const band = getPriceBand(loc.avg_price_per_sqft, bands);
                    const origin = resolveSafeOrigin(loc);
                    return (
                      <li key={loc.locality_id ?? loc.locality_name}>
                        <button
                          type="button"
                          ref={(el) => {
                            rowRefs.current[loc.locality_id] = el;
                          }}
                          className={`exp-list-row ${isSelected ? "exp-list-row-active" : ""}`}
                          aria-pressed={isSelected}
                          onClick={() => onSelectLocality && onSelectLocality(loc)}
                        >
                          <div className="exp-row-top">
                            <span className="exp-row-name-group">
                              <span
                                className="exp-band-swatch"
                                style={{ backgroundColor: band ? band.color : "#6B6358" }}
                                aria-hidden="true"
                              />
                              <span className="exp-row-name">{loc.locality_name}</span>
                            </span>
                            <span className="exp-row-price exp-tabular">
                              {loc.avg_price_per_sqft != null
                                ? `${formatInr(loc.avg_price_per_sqft)}/sq ft`
                                : "—"}
                            </span>
                          </div>
                          <div className="exp-row-sub">
                            <span className="exp-muted">{loc.zone_type}</span>
                            <EvidenceBadge
                              kind={
                                origin === "synthetic"
                                  ? "synthetic"
                                  : resolveEvidenceKindFromProvenance(loc.provenance)
                              }
                            />
                          </div>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>

            {withoutCoords.length > 0 && (
              <div className="exp-no-coords">
                <Divider label={`No map position (${withoutCoords.length})`} />
                <ul className="exp-no-coords-list">
                  {withoutCoords.map((loc) => (
                    <li key={loc.locality_id ?? loc.locality_name}>
                      <button
                        type="button"
                        className="exp-list-row"
                        onClick={() => onSelectLocality && onSelectLocality(loc)}
                      >
                        <span>{loc.locality_name}</span>
                        <span className="exp-tabular">
                          {loc.avg_price_per_sqft != null
                            ? formatInr(loc.avg_price_per_sqft)
                            : "—"}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </Card>
        </aside>

        <div className="exp-map-col">
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "0.5rem", marginBottom: "0.5rem" }}>
            <div role="tablist" aria-label="Explore display mode" style={{ display: "inline-flex", border: "1px solid var(--color-border, #E2D9C8)", borderRadius: "4px", overflow: "hidden", background: "var(--color-surface, #FFFFFF)" }}>
              <button
                type="button"
                role="tab"
                aria-selected={viewMode === "map"}
                onClick={() => setViewMode("map")}
                style={{
                  padding: "4px 12px",
                  fontSize: "0.82rem",
                  border: "none",
                  cursor: "pointer",
                  background: viewMode === "map" ? "var(--color-primary, #1F6F54)" : "transparent",
                  color: viewMode === "map" ? "#FFFFFF" : "var(--color-text, #26221C)",
                }}
              >
                Map
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={viewMode === "3d"}
                onClick={() => {
                  setFallback3dMessage("");
                  setViewMode("3d");
                }}
                style={{
                  padding: "4px 12px",
                  fontSize: "0.82rem",
                  border: "none",
                  cursor: "pointer",
                  background: viewMode === "3d" ? "var(--color-primary, #1F6F54)" : "transparent",
                  color: viewMode === "3d" ? "#FFFFFF" : "var(--color-text, #26221C)",
                }}
              >
                3D columns
              </button>
            </div>
          </div>

          {fallback3dMessage && (
            <div className="exp-tile-note" role="alert" style={{ marginBottom: "0.5rem" }}>
              {fallback3dMessage}
            </div>
          )}

          {onValueSpot && <form className="next-fields" onSubmit={event => {
            event.preventDefault();
            if (point) onValueSpot(point);
          }}>
            <p>Click the map or enter coordinates.</p>
            <label>Latitude<input type="number" step="any" min="-90" max="90" required
              value={latitude} onChange={event => setCoordinates([event.target.value, longitude])} /></label>
            <label>Longitude<input type="number" step="any" min="-180" max="180" required
              value={longitude} onChange={event => setCoordinates([latitude, event.target.value])} /></label>
            <Button type="submit" disabled={!point}>Open map spot in Valuate</Button>
          </form>}
          <div className="exp-map-frame">
            {viewMode === "3d" ? (
              <Price3DErrorBoundary onError={handle3DFallback}>
                <Suspense fallback={<LoadingState label="Loading 3D price columns…" compact />}>
                  <PriceColumns3D
                    localities={filteredLocalities}
                    bands={bands}
                    selectedLocality={selectedLocality}
                    onSelectLocality={onSelectLocality}
                    onFallback={handle3DFallback}
                  />
                </Suspense>
              </Price3DErrorBoundary>
            ) : (
            <MapContainer
              center={city.map_center}
              zoom={DEFAULT_ZOOM}
              scrollWheelZoom={true}
              className="exp-leaflet"
            >
              <MapFocusController
                focusRequest={focusRequest}
                selectedLocality={selectedLocality}
              />
              <MapVisibilityResizer isVisible={isVisible} />
              {onValueSpot && <SpotMapClick onPoint={setCoordinates} />}
              {onValueSpot && point && <CircleMarker center={[point.lat, point.lng]} interactive={false}
                radius={8} pathOptions={{ color: "#1F6F54", fillOpacity: 0.8 }} />}
              <TileErrorWatcher onTileError={handleTileError} onTileLoad={handleTileLoad} />

              {matchedLocality && (
                <Circle
                  center={[matchedLocality.latitude, matchedLocality.longitude]}
                  radius={650}
                  pathOptions={{
                    color: "#1F6F54",
                    fillColor: "#1F6F54",
                    fillOpacity: 0.14,
                    weight: 2,
                    dashArray: "6 4",
                  }}
                />
              )}

              {withCoords.map((loc) => {
                const band = getPriceBand(loc.avg_price_per_sqft, bands);
                const isSelected = selectedLocality?.locality_id === loc.locality_id;
                const fillColor = band ? band.color : "#6B6358";
                return (
                  <CircleMarker
                    key={loc.locality_id ?? loc.locality_name}
                    center={[Number(loc.latitude), Number(loc.longitude)]}
                    radius={isSelected ? 11 : 8}
                    pathOptions={{
                      color: isSelected ? "#26221C" : "#FFFFFF",
                      weight: isSelected ? 2.5 : 1.5,
                      fillColor,
                      fillOpacity: 0.92,
                    }}
                    eventHandlers={{
                      click: () => onSelectLocality && onSelectLocality(loc),
                    }}
                  >
                    <Tooltip direction="top" offset={[0, -8]}>
                      {loc.locality_name}
                      {loc.avg_price_per_sqft != null
                        ? ` · ${formatInr(loc.avg_price_per_sqft)}/sq ft`
                        : ""}
                    </Tooltip>
                  </CircleMarker>
                );
              })}
            </MapContainer>
            )}

            {viewMode === "map" && tilesUnavailable && (
              <div className="exp-tile-note" role="status">
                Map tiles unavailable offline; markers still shown.
              </div>
            )}

            <div className="exp-legend" role="region" aria-label="Map price legend">
              <div className="exp-legend-head">
                <span className="exp-legend-title">
                  {viewMode === "3d"
                    ? PRICE_3D_LEGEND_TEXT
                    : "Average rate / sq ft (approximate centre)"}
                </span>
                {anyNonReal && <EvidenceBadge kind="synthetic" />}
              </div>
              {bands.length > 0 && (
                <div className="exp-legend-bands">
                  {bands.map((b) => (
                    <span key={b.id} className="exp-legend-item exp-tabular">
                      <span
                        className="exp-band-swatch"
                        style={{ backgroundColor: b.color }}
                        aria-hidden="true"
                      />
                      <span>
                        {formatInr(b.min)}–{formatInr(b.max)}
                      </span>
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>

          {projectsRequest?.state === "error" && !selectedLocality && (
            <ErrorState
              error={projectsRequest.error}
              fallbackMessage="Could not load infrastructure projects. Map markers are still shown."
              onRetry={projectsRequest.retry}
            />
          )}

          {selectedLocality && (
            <LocalityDetailPanel
              locality={selectedLocality}
              projects={linkedProjects}
              projectsRequest={projectsRequest}
              isMatchedFromDocument={
                matchedLocalityId != null &&
                selectedLocality.locality_id === matchedLocalityId
              }
              onSimulateProject={onSimulateProject}
              onClose={() => onSelectLocality && onSelectLocality(null)}
            />
          )}
        </div>
      </div>
    </div>
  );
}
