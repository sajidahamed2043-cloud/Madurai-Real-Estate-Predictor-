import planStyles from "./house.css?inline";
import React, { Suspense, useCallback, useMemo, useState } from "react";
import { postPlanEnvelopeWithClient } from "../api/httpClient";
import { ErrorState, LoadingState } from "../components/RequestStates";
import { Badge, Button, Card, Field, Select, TextInput } from "../ui";
import {
  EMPTY_PLAN_FORM,
  PLAN_AMENDMENT_NOTE,
  PLAN_DISCLAIMER,
  SAMPLE_PLOT_VALUES,
  buildPlanPayload,
  computeEnvelopeSvg,
  planFormSignature,
  validatePlanForm,
} from "./planLogic";
import RoomEditorSection from "./RoomEditorSection";
import TraceLand from "./TraceLand";

const HouseView = React.lazy(() => import("./HouseView"));

class HouseErrorBoundary extends React.Component {
  static getDerivedStateFromError() {
    return { failed: true };
  }

  state = { failed: false };

  componentDidCatch() {
    this.props.onFallback();
  }

  render() {
    return this.state.failed ? null : this.props.children;
  }
}

const AREA_TYPE_OPTIONS = [
  { value: "other", label: "Other areas" },
  { value: "cba", label: "Continuous Building Area (CBA)" },
  { value: "ews", label: "Economically Weaker Section (EWS)" },
];

const ROAD_SIDE_OPTIONS = [
  { value: "south", label: "South edge" },
  { value: "north", label: "North edge" },
  { value: "east", label: "East edge" },
  { value: "west", label: "West edge" },
];

function sourceBadge(source) {
  if (source === "entered_by_you") return <Badge tone="info">entered by you</Badge>;
  if (source === "official_rule") return <Badge tone="success">official rule</Badge>;
  if (source === "unverified_rule") return <Badge tone="warning">2019 rule (unverified)</Badge>;
  return <Badge tone="warning">rule not covered</Badge>;
}

function fmtSqft(raw) {
  if (raw == null) return "—";
  const n = Number(raw);
  if (!Number.isFinite(n)) return String(raw);
  return `${n.toLocaleString("en-IN", { maximumFractionDigits: 2 })} sq ft`;
}

export default function PlanView({ latitude, isVisible, cityId = "madurai" }) {
  const [form, setForm] = useState({ ...EMPTY_PLAN_FORM });
  const [fieldErrors, setFieldErrors] = useState({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const [envelopeFormSnapshot, setEnvelopeFormSnapshot] = useState(null);
  const [envelopeStale, setEnvelopeStale] = useState(false);
  const [rooms, setRooms] = useState([]);
  const [costRate, setCostRate] = useState("");
  const [showHouse, setShowHouse] = useState(false);
  const [houseFailed, setHouseFailed] = useState(false);

  const fallBackToPlan = useCallback(() => {
    setHouseFailed(true);
    setShowHouse(false);
  }, []);

  const svgSpec = useMemo(() => computeEnvelopeSvg(result), [result]);
  const envelopeIsCurrent = Boolean(
    result && !envelopeStale && envelopeFormSnapshot === planFormSignature(form)
  );

  function updateField(key, value) {
    setForm((prev) => ({ ...prev, [key]: value }));
    if (result) setEnvelopeStale(true);
    setFieldErrors((prev) => {
      if (!prev[key]) return prev;
      const next = { ...prev };
      delete next[key];
      return next;
    });
  }

  async function runCompute(e) {
    if (e) e.preventDefault();
    if (result) setEnvelopeStale(true);
    const errs = validatePlanForm(form);
    if (Object.keys(errs).length > 0) {
      setFieldErrors(errs);
      return;
    }
    setFieldErrors({});
    setError(null);
    setLoading(true);
    try {
      const data = await postPlanEnvelopeWithClient(buildPlanPayload(form));
      setResult(data);
      setEnvelopeFormSnapshot(planFormSignature(form));
      setEnvelopeStale(false);
    } catch (err) {
      setError(err);
      if (result) setEnvelopeStale(true);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      <style>{planStyles}</style>
      <TraceLand latitude={latitude} cityId={cityId} />
      <div className="privacy-banner" role="note">
        <strong>{PLAN_DISCLAIMER}</strong> {PLAN_AMENDMENT_NOTE}
      </div>

      <Card
        title="Preliminary Buildable Envelope (Rule 35)"
        subtitle="Rectangular plots only. Conditional lookup from TNCDBR 2019 PDF (pp. 32–34); values convert exact ft ↔ m with Decimal."
        actions={
          <Button
            variant="secondary"
            size="sm"
            onClick={() => {
              setForm({ ...SAMPLE_PLOT_VALUES });
              if (result) setEnvelopeStale(true);
              setFieldErrors({});
              setError(null);
            }}
          >
            Fill with a sample plot
          </Button>
        }
      >
        <form onSubmit={runCompute} style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          <div className="form-grid">
            <Field label="Plot width (ft)" error={fieldErrors.plotWidthFt}>
              <TextInput
                type="number"
                step="any"
                min="0"
                placeholder="e.g. 40"
                value={form.plotWidthFt}
                onChange={(e) => updateField("plotWidthFt", e.target.value)}
              />
            </Field>

            <Field label="Plot depth (ft)" error={fieldErrors.plotDepthFt}>
              <TextInput
                type="number"
                step="any"
                min="0"
                placeholder="e.g. 60"
                value={form.plotDepthFt}
                onChange={(e) => updateField("plotDepthFt", e.target.value)}
              />
            </Field>

            <Field label="Road-side edge">
              <Select
                value={form.roadSide}
                options={ROAD_SIDE_OPTIONS}
                onChange={(e) => updateField("roadSide", e.target.value)}
              />
            </Field>

            <Field label="Road width (ft)" error={fieldErrors.roadWidthFt}>
              <TextInput
                type="number"
                step="any"
                min="0"
                placeholder="e.g. 30"
                value={form.roadWidthFt}
                onChange={(e) => updateField("roadWidthFt", e.target.value)}
              />
            </Field>

            <Field label="Floors" error={fieldErrors.floors}>
              <TextInput
                type="number"
                step="1"
                min="1"
                placeholder="e.g. 2"
                value={form.floors}
                onChange={(e) => updateField("floors", e.target.value)}
              />
            </Field>

            <Field label="Area type">
              <Select
                value={form.areaType}
                options={AREA_TYPE_OPTIONS}
                onChange={(e) => updateField("areaType", e.target.value)}
              />
            </Field>

            <Field label="Building height (m, optional)">
              <TextInput
                type="number"
                step="any"
                min="0"
                placeholder="e.g. 6.5"
                value={form.buildingHeightM}
                onChange={(e) => updateField("buildingHeightM", e.target.value)}
              />
            </Field>

            <Field label="Dwellings (optional)">
              <TextInput
                type="number"
                step="1"
                min="1"
                placeholder="e.g. 1"
                value={form.dwellings}
                onChange={(e) => updateField("dwellings", e.target.value)}
              />
            </Field>
          </div>

          <fieldset className="doc-compare-fieldset">
            <legend className="doc-compare-legend">
              Optional setback override (ft) — leave blank to use Rule 35 table
            </legend>
            <div className="form-grid">
              <Field label="Front setback (ft)" error={fieldErrors.userFrontSetbackFt}>
                <TextInput
                  type="number"
                  step="any"
                  min="0"
                  placeholder="Rule not configured"
                  value={form.userFrontSetbackFt}
                  onChange={(e) => updateField("userFrontSetbackFt", e.target.value)}
                />
              </Field>
              <Field label="Rear setback (ft)" error={fieldErrors.userRearSetbackFt}>
                <TextInput
                  type="number"
                  step="any"
                  min="0"
                  placeholder="Rule not configured"
                  value={form.userRearSetbackFt}
                  onChange={(e) => updateField("userRearSetbackFt", e.target.value)}
                />
              </Field>
              <Field label="Left side setback (ft)" error={fieldErrors.userLeftSetbackFt}>
                <TextInput
                  type="number"
                  step="any"
                  min="0"
                  placeholder="Rule not configured"
                  value={form.userLeftSetbackFt}
                  onChange={(e) => updateField("userLeftSetbackFt", e.target.value)}
                />
              </Field>
              <Field label="Right side setback (ft)" error={fieldErrors.userRightSetbackFt}>
                <TextInput
                  type="number"
                  step="any"
                  min="0"
                  placeholder="Rule not configured"
                  value={form.userRightSetbackFt}
                  onChange={(e) => updateField("userRightSetbackFt", e.target.value)}
                />
              </Field>
            </div>
          </fieldset>

          <div>
            <Button type="submit" variant="primary" disabled={loading}>
              {loading ? "Computing…" : "Compute buildable envelope"}
            </Button>
          </div>
        </form>
      </Card>

      {loading && <LoadingState label="Computing buildable envelope…" compact />}
      {error && (
        <ErrorState
          error={error}
          fallbackMessage="Could not compute the buildable envelope."
          onRetry={runCompute}
        />
      )}

      {result?.feasible && (
        <div role="group" aria-label="Plan view" style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
          <Button variant={showHouse ? "secondary" : "primary"} aria-pressed={!showHouse}
            onClick={() => setShowHouse(false)}>2D plan</Button>
          <Button variant={showHouse ? "primary" : "secondary"} aria-pressed={showHouse}
            onClick={() => { setHouseFailed(false); setShowHouse(true); }}>3D house</Button>
        </div>
      )}
      {houseFailed && <p role="status">3D house is unavailable. You can continue in the 2D plan.</p>}
      {showHouse && result?.feasible && !envelopeIsCurrent && (
        <p role="status">The envelope is out of date. Recompute it to see the 3D house. Rooms are kept.</p>
      )}
      {showHouse && isVisible && envelopeIsCurrent && result.feasible && (
        <HouseErrorBoundary onFallback={fallBackToPlan}>
          <Suspense fallback={<LoadingState label="Loading 3D house…" compact />}>
            <HouseView latitude={latitude} result={result} rooms={rooms} enteredHeight={form.buildingHeightM} onFallback={fallBackToPlan} />
          </Suspense>
        </HouseErrorBoundary>
      )}
      {result && (!showHouse || !result.feasible) && (
        <Card title="Envelope Result" subtitle="Rectangular plots only · North is not assumed">
          {result.message && (
            <div className="warning-callout" role="alert" style={{ marginBottom: "0.9rem" }}>
              {result.message}
            </div>
          )}

          <div className="metric-grid" style={{ marginBottom: "1rem" }}>
            <div className="metric-card">
              <div className="metric-label">Plot Area</div>
              <div className="metric-value side-panel-value-sm">{fmtSqft(result.plot_area_sqft)}</div>
              <div style={{ marginTop: "0.25rem" }}>
                <Badge tone="neutral">entered by you</Badge>
              </div>
            </div>

            <div className="metric-card">
              <div className="metric-label">Buildable Footprint</div>
              <div className="metric-value side-panel-value-sm">
                {result.buildable_footprint_sqft != null
                  ? fmtSqft(result.buildable_footprint_sqft)
                  : "rule not configured"}
              </div>
              <div style={{ marginTop: "0.25rem" }}>{sourceBadge(result.footprint_source)}</div>
            </div>

            <div className="metric-card">
              <div className="metric-label">Floor Area Limit (FSI)</div>
              <div className="metric-value side-panel-value-sm">
                {result.floor_area_limit_sqft != null
                  ? fmtSqft(result.floor_area_limit_sqft)
                  : "rule not configured"}
              </div>
              <div style={{ marginTop: "0.25rem" }}>{sourceBadge(result.floor_area_source)}</div>
            </div>

            <div className="metric-card">
              <div className="metric-label">Projected Floor Area ({result.floors} floors)</div>
              <div className="metric-value side-panel-value-sm">
                {result.projected_floor_area_sqft != null
                  ? fmtSqft(result.projected_floor_area_sqft)
                  : "—"}
              </div>
              <div style={{ marginTop: "0.25rem" }}>{sourceBadge(result.footprint_source)}</div>
            </div>
          </div>

          {svgSpec && (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.35rem" }}>
              <svg
                viewBox={`0 0 ${svgSpec.viewWidth} ${svgSpec.viewHeight}`}
                style={{
                  width: "100%",
                  maxWidth: "560px",
                  height: "auto",
                  background: "var(--color-bg, #F6F1E7)",
                  border: "1px solid var(--color-border, #E2D9C8)",
                  borderRadius: "4px",
                }}
                role="img"
                aria-label="Scaled 2D plot envelope showing road edge, setbacks, and buildable rectangle"
              >
                {/* Road strip */}
                <rect
                  x={svgSpec.roadRect.x}
                  y={svgSpec.roadRect.y}
                  width={svgSpec.roadRect.w}
                  height={svgSpec.roadRect.h}
                  fill="#6B6358"
                  opacity="0.25"
                  stroke="#6B6358"
                  strokeWidth="1"
                />
                <text
                  x={svgSpec.roadRect.x + svgSpec.roadRect.w / 2}
                  y={svgSpec.roadRect.y + svgSpec.roadRect.h / 2 + 4}
                  textAnchor="middle"
                  fontSize="11"
                  fill="#26221C"
                  fontWeight="600"
                >
                  ROAD ({result.road_width_ft} ft · {svgSpec.roadSide})
                </text>

                {/* Plot boundary (setback zone) */}
                <rect
                  x={svgSpec.plotRect.x}
                  y={svgSpec.plotRect.y}
                  width={svgSpec.plotRect.w}
                  height={svgSpec.plotRect.h}
                  fill="#FFFFFF"
                  stroke="#26221C"
                  strokeWidth="1.5"
                />

                {/* Buildable footprint */}
                {svgSpec.buildableRect && (
                  <rect
                    x={svgSpec.buildableRect.x}
                    y={svgSpec.buildableRect.y}
                    width={svgSpec.buildableRect.w}
                    height={svgSpec.buildableRect.h}
                    fill="#1F6F54"
                    fillOpacity="0.22"
                    stroke="#1F6F54"
                    strokeWidth="2"
                  />
                )}

                {svgSpec.buildableRect && (
                  <text
                    x={svgSpec.buildableRect.x + svgSpec.buildableRect.w / 2}
                    y={svgSpec.buildableRect.y + svgSpec.buildableRect.h / 2 + 4}
                    textAnchor="middle"
                    fontSize="11"
                    fill="#1F6F54"
                    fontWeight="700"
                  >
                    {result.buildable_width_ft} × {result.buildable_depth_ft} ft
                  </text>
                )}

                {/* Plot dimension labels */}
                <text
                  x={svgSpec.plotRect.x + svgSpec.plotRect.w / 2}
                  y={svgSpec.plotRect.y - 8}
                  textAnchor="middle"
                  fontSize="10"
                  fill="#26221C"
                >
                  Width: {result.plot_width_ft} ft
                </text>
                <text
                  x={12}
                  y={svgSpec.plotRect.y + svgSpec.plotRect.h / 2}
                  fontSize="10"
                  fill="#26221C"
                  transform={`rotate(-90 12 ${svgSpec.plotRect.y + svgSpec.plotRect.h / 2})`}
                  textAnchor="middle"
                >
                  Depth: {result.plot_depth_ft} ft
                </text>

                <text
                  x={svgSpec.viewWidth - 10}
                  y={16}
                  textAnchor="end"
                  fontSize="10"
                  fill="#6B6358"
                >
                  North not assumed
                </text>
              </svg>
              <p className="muted-note" style={{ margin: 0 }}>
                {result.table_id ? `Rule ${result.table_id} (${result.document_date}) · ` : ""}
                Height: {result.building_height_m} m ({result.building_height_ft} ft) · Road:{" "}
                {result.road_width_m} m ({result.road_width_ft} ft) · Setbacks — Front:{" "}
                {result.setbacks.front.value_m ?? "—"} m ({result.setbacks.front.value_ft ?? "rule not covered"} ft) ·
                Rear: {result.setbacks.rear.value_m ?? "—"} m ({result.setbacks.rear.value_ft ?? "rule not covered"} ft) ·
                Left: {result.setbacks.left.value_m ?? "—"} m ({result.setbacks.left.value_ft ?? "rule not covered"} ft) ·
                Right: {result.setbacks.right.value_m ?? "—"} m ({result.setbacks.right.value_ft ?? "rule not covered"} ft).
              </p>
            </div>
          )}
        </Card>
      )}

      {result && result.feasible && (
        <div hidden={showHouse}>
          <RoomEditorSection
              cityId={cityId}
            form={form}
            result={result}
            svgSpec={svgSpec}
            rooms={rooms}
            setRooms={setRooms}
            costRate={costRate}
            setCostRate={setCostRate}
            envelopeIsCurrent={envelopeIsCurrent}
            onLoadPlanForm={(loadedForm) => {
              setForm((prev) => ({ ...prev, ...loadedForm }));
              setEnvelopeStale(true);
            }}
          />
        </div>
      )}
    </div>
  );
}
