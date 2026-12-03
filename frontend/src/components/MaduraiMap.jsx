import React, { useMemo, useState } from "react";
import { MapContainer, TileLayer, Marker, Popup } from "react-leaflet";
import L from "leaflet";
import markerIcon2x from "leaflet/dist/images/marker-icon-2x.png";
import markerIcon from "leaflet/dist/images/marker-icon.png";
import markerShadow from "leaflet/dist/images/marker-shadow.png";
import { MADURAI_LOCALITIES } from "../data/localities";
import SidePanelLocality from "./SidePanelLocality";

// Fix default Leaflet marker icon paths when bundled by Vite
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: markerIcon2x,
  iconUrl: markerIcon,
  shadowUrl: markerShadow,
});

// Madurai city center coordinates (Meenakshi Amman Temple / central reference)
const MADURAI_CENTER = [9.9252, 78.1198];
const DEFAULT_ZOOM = 12;

export default function MaduraiMap({
  localities = [],
  localitiesError = "",
  projects = [],
  onSimulateProject = null,
}) {
  const [selectedLocality, setSelectedLocality] = useState(null);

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
          center={MADURAI_CENTER}
          zoom={DEFAULT_ZOOM}
          scrollWheelZoom={true}
          style={{ height: "100%", minHeight: "560px", width: "100%" }}
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          {mapLocalities.map((loc) => (
            <Marker
              key={loc.locality_id ?? loc.locality_name}
              position={[loc.latitude, loc.longitude]}
              eventHandlers={{
                click: () => setSelectedLocality(loc),
              }}
            >
              <Popup>
                <div className="text-slate-900 text-xs">
                  <p className="font-bold text-sm">{loc.locality_name}</p>
                  <p className="mt-0.5">
                    Zone: {loc.zone_type}
                    {loc.urban_rural ? ` (${loc.urban_rural})` : ""}
                  </p>
                  <p className="mt-0.5">
                    Coords: {Number(loc.latitude).toFixed(4)}° N,{" "}
                    {Number(loc.longitude).toFixed(4)}° E
                  </p>
                  <p className="mt-1 text-slate-600">
                    Click pin to view full locality summary in side panel.
                  </p>
                </div>
              </Popup>
            </Marker>
          ))}
        </MapContainer>

        <SidePanelLocality
          locality={selectedLocality}
          projects={linkedProjects}
          onSimulateProject={onSimulateProject}
          onClose={() => setSelectedLocality(null)}
        />
      </div>
    </div>
  );
}
