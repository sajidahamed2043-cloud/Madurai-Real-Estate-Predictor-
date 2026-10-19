import React from "react";
import { MapContainer, TileLayer, Marker, Popup } from "react-leaflet";
import L from "leaflet";
import markerIcon2x from "leaflet/dist/images/marker-icon-2x.png";
import markerIcon from "leaflet/dist/images/marker-icon.png";
import markerShadow from "leaflet/dist/images/marker-shadow.png";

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

export default function MaduraiMap() {
  return (
    <div className="w-full h-full rounded-xl overflow-hidden border border-slate-800 shadow-lg">
      <MapContainer
        center={MADURAI_CENTER}
        zoom={DEFAULT_ZOOM}
        scrollWheelZoom={true}
        className="w-full h-full"
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <Marker position={MADURAI_CENTER}>
          <Popup>
            <div className="text-slate-900 text-xs">
              <p className="font-bold text-sm">Madurai, Tamil Nadu</p>
              <p className="mt-0.5">Coordinates: 9.9252° N, 78.1198° E</p>
              <p className="mt-1 text-slate-600">
                Base map ready for parcel valuation &amp; locality layers.
              </p>
            </div>
          </Popup>
        </Marker>
      </MapContainer>
    </div>
  );
}
