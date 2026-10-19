import React from "react";
import HealthBadge from "./components/HealthBadge";
import MaduraiMap from "./components/MaduraiMap";

export default function App() {
  return (
    <div className="min-h-screen flex flex-col bg-slate-950 text-slate-100">
      {/* Top Navigation / Header */}
      <header className="border-b border-slate-800 bg-slate-900/70 backdrop-blur px-6 py-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-white">
            Madurai Land Price Intelligence
          </h1>
          <p className="text-xs text-slate-400">
            Explainable Parcel Valuation &amp; Infrastructure Impact System — Madurai, Tamil Nadu
          </p>
        </div>
        <HealthBadge />
      </header>

      {/* Main Content Workspace */}
      <main className="flex-1 p-4 sm:p-6 flex flex-col">
        <div className="flex-1 min-h-[540px] h-[calc(100vh-120px)]">
          <MaduraiMap />
        </div>
      </main>
    </div>
  );
}
