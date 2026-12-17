import React, { useEffect, useMemo, useState } from "react";
import {
  Circle,
  MapContainer,
  Marker,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
  useMapEvents,
} from "react-leaflet";
import L from "leaflet";
import { MADURAI_LOCALITIES } from "../data/localities";
import PinValuationPanel from "./PinValuationPanel";
import { EmptyState, ErrorState, LoadingState, OfflineState } from "./RequestStates";
import SidePanelLocality from "./SidePanelLocality";

function createPinIcon(variantClass) {
  return L.divIcon({
    className: `map-pin-icon ${variantClass}`,
    html: `<svg class="map-pin-svg" width="25" height="41" viewBox="0 0 25 41" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <path class="map-pin-body" stroke-width="1.5" d="M12.5 1C6.15 1 1 6.15 1 12.5c0 8.55 11.5 26.5 11.5 26.5S24 21.05 24 12.5C24 6.15 18.85 1 12.5 1z"/>
      <circle class="map-pin-center" cx="12.5" cy="12.5" r="4.5"/>
    </svg>`,
    iconSize: [25, 41],
    iconAnchor: [12, 41],
    popupAnchor: [1, -34],
    tooltipAnchor: [16, -28],
  });
}

const DEFAULT_PIN_ICON = createPinIcon("map-pin-default");
const ACCENT_PIN_ICON = createPinIcon("map-pin-accent");
const TEMP_PIN_ICON = createPinIcon("map-pin-temp");

function PinClickHandler({ enabled, onDropPin }) {
  useMapEvents({
    click(e) {
      if (enabled && onDropPin) {
        onDropPin({ lat: e.latlng.lat, lng: e.latlng.lng });
      }
    },
  });
  return null;
}

// Madurai city center coordinates (Meenakshi Amman Temple / central reference)
const MADURAI_CENTER = [9.9252, 78.1198];
const DEFAULT_ZOOM = 12;
const MATCHED_FOCUS_ZOOM = 14;

function MapFocusController({ focusRequest }) {
  const map = useMap();

  useEffect(() => {
    if (!focusRequest || focusRequest.latitude == null || focusRequest.longitude == null) {
      return;
    }
    map.flyTo([focusRequest.latitude, focusRequest.longitude], MATCHED_FOCUS_ZOOM, {
      duration: 0.75,
    });
  }, [map, focusRequest]);

  return null;
}

function MapVisibilityResizer({ isVisible }) {
  const map = useMap();

  useEffect(() => {
    if (!isVisible) {
      return undefined;
    }
    const rafId = window.requestAnimationFrame(() => {
      map.invalidateSize({ animate: false });
    });
    return () => window.cancelAnimationFrame(rafId);
  }, [map, isVisible]);

  return null;
}

export default function MaduraiMap({
  localities = [],
  localitiesError = "",
  localitiesRequest = null,
  projects = [],
  selectedLocality = null,
  onSelectLocality = null,
  matchedLocalityId = null,
  focusRequest = null,
  onSimulateProject = null,
  isVisible = true,
}) {
  const [valuateMode, setValuateMode] = useState(false);
  const [tempPin, setTempPin] = useState(null);

  function handleToggleValuateMode() {
    setValuateMode((prev) => {
      const next = !prev;
      if (!next) {
        setTempPin(null);
      }
      return next;
    });
  }

  const mapLocalities = useMemo(() => {
    if (localities.length > 0) {
      return localities;
    }
    return MADURAI_LOCALITIES.map((loc, idx) => ({
      locality_id: idx + 1,
      locality_name: loc.name,
      latitude: loc.latitude,
      longitude: loc.longitude,
      zone_type: loc.zone_type,
      urban_rural: null,
      avg_price_per_sqft: null,
    }));
  }, [localities]);

  const linkedProjects = useMemo(() => {
    if (!selectedLocality) {
      return [];
    }
    return projects.filter((p) => p.locality_id === selectedLocality.locality_id);
  }, [projects, selectedLocality]);

  const matchedLocality = useMemo(() => {
    if (matchedLocalityId == null) {
      return null;
    }
    return mapLocalities.find((loc) => loc.locality_id === matchedLocalityId) || null;
  }, [mapLocalities, matchedLocalityId]);

  const isSelectedFromDocument = Boolean(
    selectedLocality &&
      matchedLocalityId != null &&
      selectedLocality.locality_id === matchedLocalityId
  );

  return (
    <div className="map-wrapper">
      {localitiesRequest ? (
        <>
          {localitiesRequest.state === "loading" && (
            <LoadingState label="Loading Madurai localities…" compact />
          )}
          {localitiesRequest.state === "empty" && (
            <EmptyState
              title="No Madurai localities were returned by the server."
              nextStep="Confirm the parcel dataset is loaded on the backend, then retry."
              actionLabel="Retry"
              onAction={localitiesRequest.retry}
            />
          )}
          {localitiesRequest.state === "offline" && (
            <OfflineState
              message="Cannot load live locality prices while the backend is offline."
              note="Showing approximate reference locality pins until the connection recovers automatically."
              onRetry={localitiesRequest.retry}
            />
          )}
          {localitiesRequest.state === "error" && (
            <ErrorState
              error={localitiesRequest.error}
              fallbackMessage="Could not load Madurai localities."
              onRetry={localitiesRequest.retry}
            />
          )}
        </>
      ) : (
        localitiesError && (
          <ErrorState
            error={{ userMessage: localitiesError }}
            fallbackMessage="Could not load Madurai localities."
          />
        )
      )}
      <div className="map-toolbar">
        <button
          type="button"
          className={`btn-map-toggle ${valuateMode ? "btn-map-toggle-active" : ""}`}
          onClick={handleToggleValuateMode}
          aria-pressed={valuateMode}
        >
          {valuateMode ? "Valuate a point: ON" : "Valuate a point"}
        </button>
        {valuateMode && (
          <span className="muted-note" style={{ margin: 0 }}>
            Click anywhere on the map inside Madurai to drop a temporary valuation pin.
          </span>
        )}
      </div>
      <div className="map-canvas">
        <MapContainer
          center={
            focusRequest
              ? [focusRequest.latitude, focusRequest.longitude]
              : MADURAI_CENTER
          }
          zoom={focusRequest ? MATCHED_FOCUS_ZOOM : DEFAULT_ZOOM}
          scrollWheelZoom={true}
          style={{ height: "100%", minHeight: "560px", width: "100%" }}
        >
          <MapFocusController focusRequest={focusRequest} />
          <MapVisibilityResizer isVisible={isVisible} />
          <PinClickHandler enabled={valuateMode} onDropPin={setTempPin} />
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          {matchedLocality && (
            <Circle
              center={[matchedLocality.latitude, matchedLocality.longitude]}
              radius={650}
              pathOptions={{
                className: "matched-locality-circle",
                fillOpacity: 0.18,
                weight: 2.5,
                dashArray: "6 4",
              }}
            >
              <Tooltip
                direction="top"
                offset={[0, -10]}
                permanent
                className="matched-locality-tooltip"
              >
                Matched locality: {matchedLocality.locality_name} (reference centroid — no parcel
                boundaries)
              </Tooltip>
            </Circle>
          )}

          {mapLocalities.map((loc) => {
            const isHighlighted =
              (selectedLocality && selectedLocality.locality_id === loc.locality_id) ||
              (matchedLocalityId != null && matchedLocalityId === loc.locality_id);
            return (
              <Marker
                key={loc.locality_id ?? loc.locality_name}
                position={[loc.latitude, loc.longitude]}
                icon={isHighlighted ? ACCENT_PIN_ICON : DEFAULT_PIN_ICON}
                eventHandlers={{
                  click: () => onSelectLocality && onSelectLocality(loc),
                }}
              >
                <Popup>
                  <div className="map-popup-body">
                    <p className="font-bold text-sm">{loc.locality_name}</p>
                    <p className="mt-0.5">
                      Zone: {loc.zone_type}
                      {loc.urban_rural ? ` (${loc.urban_rural})` : ""}
                    </p>
                    <p className="mt-0.5">
                      Coords: {Number(loc.latitude).toFixed(4)}° N,{" "}
                      {Number(loc.longitude).toFixed(4)}° E
                    </p>
                    <p className="mt-1 map-popup-hint">
                      Click pin to view full locality summary in side panel.
                    </p>
                  </div>
                </Popup>
              </Marker>
            );
          })}
          {valuateMode && tempPin && (
            <Marker position={[tempPin.lat, tempPin.lng]} icon={TEMP_PIN_ICON}>
              <Tooltip direction="top" offset={[0, -28]} permanent>
                Selected valuation point ({tempPin.lat.toFixed(3)}° N, {tempPin.lng.toFixed(3)}° E)
              </Tooltip>
            </Marker>
          )}
        </MapContainer>

        <SidePanelLocality
          locality={selectedLocality}
          projects={linkedProjects}
          isMatchedFromDocument={isSelectedFromDocument}
          onSimulateProject={onSimulateProject}
          onClose={() => onSelectLocality && onSelectLocality(null)}
        />
      </div>

      {valuateMode && tempPin && (
        <PinValuationPanel
          pinCoords={tempPin}
          localities={mapLocalities}
          onClearPin={() => setTempPin(null)}
        />
      )}
    </div>
  );
}
