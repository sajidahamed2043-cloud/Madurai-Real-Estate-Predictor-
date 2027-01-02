import { PlotPair } from "../ui/ResultGraphics";
import React, { useEffect, useMemo, useState } from "react";
import { postComparePlotsWithClient } from "../api/httpClient";
import EvidenceBadge from "../components/EvidenceBadge";
import { EmptyState, ErrorState, LoadingState, OfflineState } from "../components/RequestStates";
import ThreeWayComparison from "../components/ThreeWayComparison";
import { useApiRequest } from "../hooks/useApiRequest";
import { useLocalityLandTypes, landTypeOptions, reconcileLandType } from "../hooks/useLocalityLandTypes";
import { Badge, Button, Card, Divider, Field, NumberInput, SegmentedControl, Select } from "../ui";
import { resolveEvidenceKindFromProvenance } from "../utils/sourceProvenance";
import BudgetFinderPanel from "./BudgetFinderPanel";
import {
  COMPARE_LAND_TYPES,
  INITIAL_PLOT_FORM,
  SAMPLE_PLOT_A,
  SAMPLE_PLOT_B,
  adaptCompareResponse,
  buildComparePayload,
  validateCompareForm,
} from "./compareLogic";
import "./compare.css";

function PlotInputCard({ title, prefix, state, onChange, localities, errors }) {
  const { context, status } = useLocalityLandTypes(state.localityId);
  useEffect(() => {
    if (context) {
      const next = reconcileLandType(state.landType, context);
      if (next !== state.landType) onChange({ ...state, landType: next });
    }
  }, [context, state, onChange]);
  const localityOptions = [
    { value: "", label: "Select a locality" },
    ...localities.map((loc) => ({
      value: String(loc.locality_id),
      label: loc.locality_name,
    })),
  ];
  const typeOptions = [{ value: "", label: "Select a land type" }, ...landTypeOptions(context)];

  return (
    <Card title={title}>
      <div className="cmp-fields">
        <Field label="Locality" required error={errors[`${prefix}.localityId`]}>
          <Select
            value={state.localityId}
            options={localityOptions}
            onChange={(e) => onChange({ ...state, localityId: e.target.value, landType: "" })}
          />
        </Field>
        <Field label="Land type" required error={errors[`${prefix}.landType`]}>
          <Select
            value={state.landType}
            options={typeOptions}
            onChange={(e) => onChange({ ...state, landType: e.target.value })}
          />
        </Field>
        <small>Only types with data in this locality are listed.{status === "loading" ? " Loading types…" : status === "error" ? " Types unavailable; check your connection." : ""}</small>
        <div className="cmp-fields-row">
          <Field label="Plot area" required error={errors[`${prefix}.areaSqft`]}>
            <NumberInput
              unit="sq ft"
              min="1"
              step="any"
              value={state.areaSqft}
              onChange={(e) => onChange({ ...state, areaSqft: e.target.value })}
            />
          </Field>
          <Field label="Road width (optional)" error={errors[`${prefix}.roadWidthFt`]}>
            <NumberInput
              unit="ft"
              min="1"
              step="any"
              value={state.roadWidthFt}
              onChange={(e) => onChange({ ...state, roadWidthFt: e.target.value })}
            />
          </Field>
        </div>
        <Field label="Asking price (optional)" error={errors[`${prefix}.askingPrice`]}>
          <NumberInput
            unit="₹/sq ft"
            min="1"
            step="any"
            value={state.askingPrice}
            onChange={(e) => onChange({ ...state, askingPrice: e.target.value })}
          />
        </Field>
      </div>
    </Card>
  );
}

function PlotResultCard({ title, plot, origin, rawProvenance }) {
  return (
    <Card
      title={`${title}: ${plot.localityName}`}
      subtitle={`${plot.landType} · ${plot.areaSqft.toLocaleString("en-IN")} sq ft${
        plot.roadWidthFt != null ? ` · ${plot.roadWidthFt} ft road` : ""
      }`}
    >
      <div className="cmp-result-metrics">
        <div className="cmp-metric">
          <div className="cmp-metric-head">
            <span className="cmp-metric-label">Estimate / sq ft</span>
            <EvidenceBadge
              kind={
                origin === "synthetic"
                  ? "synthetic"
                  : resolveEvidenceKindFromProvenance(rawProvenance)
              }
            />
          </div>
          <div className="cmp-metric-val cmp-tabular">{plot.rateText}</div>
        </div>
        <div className="cmp-metric">
          <div className="cmp-metric-head">
            <span className="cmp-metric-label">Estimated total</span>
            <Badge tone="neutral">rounded × area</Badge>
          </div>
          <div className="cmp-metric-val cmp-tabular">{plot.totalText}</div>
        </div>
      </div>

      {plot.band80Text && (
        <p className="cmp-muted cmp-tabular">
          80% range: <strong>{plot.band80Text}</strong>
          {plot.band90Text ? ` · 90% range: ${plot.band90Text}` : ""}
        </p>
      )}

      <p className="cmp-muted cmp-tabular">
        Guideline value: <strong>{plot.guidelineText}</strong>
      </p>

      {plot.askingPrice != null && (
        <ThreeWayComparison
          guideline={plot.guideline}
          askingPrice={plot.askingPrice}
          predictedPrice={plot.rateRounded}
          interval80Low={plot.raw.interval_80_low}
          interval80High={plot.raw.interval_80_high}
        />
      )}
    </Card>
  );
}

/**
 * Phase 6 migrated Compare screen (#compare).
 * Empty by default with explicit "Fill with a sample plot" button.
 */
export default function CompareView({ localities = [], connection = null }) {
  const [mode, setMode] = useState("two_plots");
  const [plotA, setPlotA] = useState(INITIAL_PLOT_FORM);
  const [plotB, setPlotB] = useState(INITIAL_PLOT_FORM);
  const [fieldErrors, setFieldErrors] = useState({});
  const [lastPayload, setLastPayload] = useState(null);

  const req = useApiRequest(
    ({ signal, args }) => postComparePlotsWithClient(args[0], { signal }),
    { immediate: false }
  );

  const adapted = useMemo(() => adaptCompareResponse(req.data), [req.data]);
  const isOffline = connection?.phase === "offline";

  function handleFillSample() {
    setPlotA(SAMPLE_PLOT_A);
    setPlotB(SAMPLE_PLOT_B);
    setFieldErrors({});
    req.reset();
  }

  function handleClear() {
    setPlotA(INITIAL_PLOT_FORM);
    setPlotB(INITIAL_PLOT_FORM);
    setFieldErrors({});
    setLastPayload(null);
    req.reset();
  }

  function changePlot(setter, next) {
    setter(next);
    req.reset();
    setLastPayload(null);
  }

  function handleSubmit(e) {
    e.preventDefault();
    const errs = validateCompareForm(plotA, plotB);
    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) return;
    const payload = buildComparePayload(plotA, plotB);
    setLastPayload(payload);
    req.execute(payload);
  }

  return (
    <div className="cmp-root">
      <div className="cmp-mode-bar">
        <SegmentedControl
          label="Compare mode"
          options={[
            { value: "two_plots", label: "Two plots" },
            { value: "budget_finder", label: "Budget finder" },
          ]}
          value={mode}
          onChange={setMode}
        />
      </div>

      <div hidden={mode !== "budget_finder"}>
        <BudgetFinderPanel connection={connection} />
      </div>

      <div hidden={mode !== "two_plots"} className="cmp-two-plots-pane">
      <form className="cmp-form" onSubmit={handleSubmit} noValidate>
        <div className="cmp-grid">
          <PlotInputCard
            title="Plot A"
            prefix="a"
            state={plotA}
            onChange={next => changePlot(setPlotA, next)}
            localities={localities}
            errors={fieldErrors}
          />
          <PlotInputCard
            title="Plot B"
            prefix="b"
            state={plotB}
            onChange={next => changePlot(setPlotB, next)}
            localities={localities}
            errors={fieldErrors}
          />
        </div>

        <div className="cmp-actions">
          <Button type="submit" variant="primary" disabled={req.state === "loading" || isOffline}>
            Compare plots
          </Button>
          <Button type="button" variant="quiet" onClick={handleFillSample}>
            Fill with a sample plot
          </Button>
          <Button type="button" variant="quiet" onClick={handleClear}>
            Clear
          </Button>
        </div>
      </form>

      {req.state === "loading" && <LoadingState label="Comparing two plots…" />}
      {req.state === "offline" && (
        <OfflineState
          message="Plot comparison is unavailable while the backend is offline."
          onRetry={() => lastPayload && req.execute(lastPayload)}
        />
      )}
      {req.state === "error" && (
        <ErrorState
          error={req.error}
          fallbackMessage="Could not compare the two plots."
          onRetry={() => lastPayload && req.execute(lastPayload)}
        />
      )}

      {req.state === "idle" && !adapted && (
        <EmptyState
          title="Enter two plots to compare."
          nextStep="Fill Plot A and Plot B above, or choose Fill with a sample plot, then select Compare plots."
        />
      )}

      {adapted && (
        <div className="cmp-results">
          <PlotPair plots={[adapted.plotA, adapted.plotB]}/>
          <div className="cmp-grid">
            <PlotResultCard
              title="Plot A"
              plot={adapted.plotA}
              origin={adapted.origin}
              rawProvenance={req.data?.provenance}
            />
            <PlotResultCard
              title="Plot B"
              plot={adapted.plotB}
              origin={adapted.origin}
              rawProvenance={req.data?.provenance}
            />
          </div>

          <Card title="What differs">
            <div className="cmp-diff-stack">
              <div className="cmp-metric-head">
                <span className="cmp-muted">{adapted.summaryNote}</span>
                <EvidenceBadge
                  kind={
                    adapted.origin === "synthetic"
                      ? "synthetic"
                      : resolveEvidenceKindFromProvenance(req.data?.provenance)
                  }
                />
              </div>
              <ul className="cmp-diff-list">
                {adapted.whatDiffers.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
              {adapted.drivers.length > 0 && (
                <>
                  <Divider label="Model input-group differences" />
                  <ul className="cmp-diff-list">
                    {adapted.drivers.map((d) => (
                      <li key={d.group} className="cmp-tabular">
                        <strong>{d.label}:</strong> {d.sentence}
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          </Card>
        </div>
      )}
      </div>
    </div>
  );
}
