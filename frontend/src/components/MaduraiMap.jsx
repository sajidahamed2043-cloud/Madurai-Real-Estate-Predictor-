import React, { useEffect, useMemo } from "react";
import {
  Circle,
  MapContainer,
  Marker,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
} from "react-leaflet";
import L from "leaflet";
import { MADURAI_LOCALITIES } from "../data/localities";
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

export default function MaduraiMap({
  localities = [],
  localitiesError = "",
  projects = [],
  selectedLocality = null,
  onSelectLocality = null,
  matchedLocalityId = null,
  focusRequest = null,
  onSimulateProject = null,
}) {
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
      {localitiesError && (
        <div className="alert-error" style={{ marginTop: 0, marginBottom: "0.75rem" }}>
          Could not reach /api/v1/localities ({localitiesError}). Showing static reference
          locality pins.
        </div>
      )}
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
        </MapContainer>

        <SidePanelLocality
          locality={selectedLocality}
          projects={linkedProjects}
          isMatchedFromDocument={isSelectedFromDocument}
          onSimulateProject={onSimulateProject}
          onClose={() => onSelectLocality && onSelectLocality(null)}
        />
      </div>
    </div>
  );
}
