import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  fetchLocalityContextWithClient,
  postFairPriceWithClient,
} from "../api/httpClient";
import EvidenceBadge from "../components/EvidenceBadge";
import { ErrorState, LoadingState, OfflineState } from "../components/RequestStates";
import { useApiRequest } from "../hooks/useApiRequest";
import { reconcileLandType, landTypeOptions as availableTypeOptions } from "../hooks/useLocalityLandTypes";
import { Badge, Button, Card, Divider, Field, NumberInput, Select } from "../ui";
import { resolveEvidenceKindFromProvenance } from "../utils/sourceProvenance";
import { AdvancedOverridesDrawer, DerivedContextDrawer } from "./ValuateDrawers";
import ValuateResults from "./ValuateResults";
import {
  ALL_LAND_TYPES,
  DERIVED_24_FIELDS,
  INITIAL_VALUATE_FORM,
  SAMPLE_PLOT,
  adaptFairPriceResponse,
  buildFairPricePayload,
  buildReportAdapter,
  convertAreaToSqft,
  mapBackendFieldErrors,
  validateValuateForm,
} from "./valuateLogic";
import "./valuate.css";

function formatSharesSummary(shares) {
  if (!shares) return "";
  const parts = ALL_LAND_TYPES.filter((lt) => Number(shares[lt] || 0) > 0).map(
    (lt) => `${Math.round(Number(shares[lt]) * 100)}% ${lt}`
  );
  return parts.length > 0 ? `In this area: ${parts.join(", ")}` : "";
}

/**
 * Unified Valuate screen (Phase 4):
 * - Left rail (360px): honest empty-by-default form, sample plot button, drawers, Patta autofill
 * - Right workspace: headline estimate, total, conformal ranges, conditional verdict, Summary / Why / Comparables tabs
 */
export default function ValuateView({
  localities = [],
  connection = null,
  confirmedDocument = null,
  onInputsChange = null,
  onValuationResult = null,
  onOpenReport = null,
  onNavigateToExplore = null,
}) {
  const [form, setForm] = useState(INITIAL_VALUATE_FORM);
  const [isSamplePlot, setIsSamplePlot] = useState(false);
  const [overrides, setOverrides] = useState({});
  const [fieldErrors, setFieldErrors] = useState({});
  const [autofillMessage, setAutofillMessage] = useState("");
  const [contextDrawerOpen, setContextDrawerOpen] = useState(false);
  const [overridesDrawerOpen, setOverridesDrawerOpen] = useState(false);

  const [lastSubmittedPayload, setLastSubmittedPayload] = useState(null);
  const [lastSubmittedArea, setLastSubmittedArea] = useState(null);
  const [lastSubmittedLocalityName, setLastSubmittedLocalityName] = useState("");

  const pendingPattaRef = useRef(null);
  const resultsHeadingRef = useRef(null);

  const isOffline = connection?.phase === "offline";
  const reconnectCount = connection?.reconnectCount || 0;

  // Fetch locality context via httpClient + useApiRequest whenever localityId is selected
  const contextReq = useApiRequest(
    ({ signal, args }) => fetchLocalityContextWithClient(args[0], { signal }),
    { immediate: false }
  );

  // Submit POST /api/v1/valuation/fair-price via httpClient + useApiRequest
  const valuationReq = useApiRequest(
    ({ signal, args }) => postFairPriceWithClient(args[0], { signal }),
    { immediate: false }
  );

  const context = form.localityId && contextReq.data && String(contextReq.data.locality_id) === String(form.localityId)
    ? contextReq.data
    : null;
  const contextLoading = Boolean(form.localityId) && (contextReq.state === "loading" || contextReq.isRefetching);
  const valuationLoading = valuationReq.state === "loading" || valuationReq.isRefetching;

  // Trigger context load whenever localityId changes
  useEffect(() => {
    if (!form.localityId) {
      return;
    }
    setOverrides({});
    contextReq.execute(form.localityId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [form.localityId]);

  // Auto-refetch context or failed offline valuation when connection recovers
  const prevReconnectRef = useRef(reconnectCount);
  useEffect(() => {
    if (reconnectCount <= prevReconnectRef.current) {
      return;
    }
    prevReconnectRef.current = reconnectCount;
    if (form.localityId && (contextReq.state === "offline" || contextReq.state === "error")) {
      contextReq.execute(form.localityId);
    }
    if (lastSubmittedPayload && valuationReq.state === "offline") {
      valuationReq.execute(lastSubmittedPayload);
    }
  }, [
    reconnectCount,
    form.localityId,
    contextReq,
    lastSubmittedPayload,
    valuationReq,
  ]);

  // Map backend 422 field errors onto visible form fields
  useEffect(() => {
    if (valuationReq.error?.fieldErrors) {
      setFieldErrors((prev) => ({
        ...prev,
        ...mapBackendFieldErrors(valuationReq.error.fieldErrors),
      }));
    }
  }, [valuationReq.error]);

  // Apply pending Patta autofill once matching locality context arrives
  useEffect(() => {
    const pending = pendingPattaRef.current;
    if (!pending || !context) {
      return;
    }
    if (pending.targetLocId && String(context.locality_id) !== String(pending.targetLocId)) {
      return;
    }
    pendingPattaRef.current = null;

    const allowed = context.allowed_land_types || [];
    const notes = [];
    let nextLandType = reconcileLandType(form.landType, context);

    if (pending.convertedArea != null) {
      notes.push(`area ${pending.rawArea} ${pending.rawUnit} → ${pending.convertedArea} sq ft`);
    }
    if (pending.landClassification) {
      const lc = String(pending.landClassification).toLowerCase();
      if (allowed.includes(lc)) {
        nextLandType = lc;
        notes.push(`land type "${lc}"`);
      } else {
        nextLandType = "";
        notes.push(
          `land type "${lc}" has no training data in ${context.locality_name}; choose an available type`
        );
      }
    }

    setForm((prev) => ({
      ...prev,
      areaSqft: pending.convertedArea != null ? String(pending.convertedArea) : prev.areaSqft,
      landType: nextLandType,
    }));
    setIsSamplePlot(false);
    setAutofillMessage(
      `Autofilled from confirmed Patta/Chitta #${pending.docId}` +
        (pending.localityName ? ` (${pending.localityName})` : "") +
        (notes.length > 0 ? `: ${notes.join("; ")}.` : ".")
    );
  }, [context, form.landType]);

  // Share current inputs with DocumentsPanel consistency screening
  useEffect(() => {
    if (!onInputsChange) return;
    onInputsChange({
      localityId: form.localityId,
      landType: form.landType,
      areaSqft: form.areaSqft,
    });
  }, [onInputsChange, form.localityId, form.landType, form.areaSqft]);

  const baseDerived = useMemo(() => {
    if (!context?.model_features) return {};
    const out = {};
    for (const field of DERIVED_24_FIELDS) {
      out[field] = context.model_features[field];
    }
    return out;
  }, [context]);

  const effectiveDerived = useMemo(
    () => ({ ...baseDerived, ...overrides }),
    [baseDerived, overrides]
  );

  const overriddenKeys = useMemo(() => new Set(Object.keys(overrides)), [overrides]);
  const allowedLandTypes = context?.allowed_land_types || [];

  useEffect(() => {
    if (!context || pendingPattaRef.current) return;
    const next = reconcileLandType(form.landType, context);
    if (next !== form.landType) setForm(prev => ({ ...prev, landType: next }));
  }, [context, form.landType]);

  function updateField(field, value) {
    setIsSamplePlot(false);
    setAutofillMessage("");
    setForm((prev) => ({ ...prev, [field]: value, ...(field === "localityId" ? { landType: "" } : {}) }));
    if (field === "localityId" || field === "landType") {
      valuationReq.reset();
      setLastSubmittedPayload(null);
      onValuationResult?.(null);
    }
    setFieldErrors((prev) => {
      if (!prev[field]) return prev;
      const next = { ...prev };
      delete next[field];
      return next;
    });
  }

  function handleFillSamplePlot() {
    setForm({
      ...INITIAL_VALUATE_FORM,
      ...SAMPLE_PLOT,
    });
    setOverrides({});
    setFieldErrors({});
    setAutofillMessage("");
    setIsSamplePlot(true);
  }

  function handleAutofillFromPatta() {
    if (!confirmedDocument || confirmedDocument.review_status !== "confirmed") {
      return;
    }
    const convertedArea =
      confirmedDocument.extracted_area_value != null
        ? convertAreaToSqft(
            confirmedDocument.extracted_area_value,
            confirmedDocument.extracted_area_unit
          )
        : null;

    const targetLocId =
      confirmedDocument.locality_id != null ? String(confirmedDocument.locality_id) : null;

    pendingPattaRef.current = {
      docId: confirmedDocument.id,
      targetLocId,
      localityName: confirmedDocument.locality_name,
      rawArea: confirmedDocument.extracted_area_value,
      rawUnit: confirmedDocument.extracted_area_unit || "sqft",
      convertedArea,
      landClassification: confirmedDocument.land_classification,
    };

    if (targetLocId && targetLocId !== form.localityId) {
      setForm((prev) => ({ ...prev, localityId: targetLocId }));
    } else if (context) {
      // Trigger effect on already-loaded context by applying directly
      const pending = pendingPattaRef.current;
      pendingPattaRef.current = null;
      const allowed = context.allowed_land_types || [];
      const lc = pending.landClassification
        ? String(pending.landClassification).toLowerCase()
        : null;
      const nextLandType = lc ? (allowed.includes(lc) ? lc : "") : reconcileLandType(form.landType, context);
      setForm((prev) => ({
        ...prev,
        areaSqft: pending.convertedArea != null ? String(pending.convertedArea) : prev.areaSqft,
        landType: nextLandType,
      }));
      setIsSamplePlot(false);
      setAutofillMessage(
        `Autofilled from confirmed Patta/Chitta #${pending.docId}${
          pending.localityName ? ` (${pending.localityName})` : ""
        }${lc && !allowed.includes(lc) ? `: land type "${lc}" has no training data here; choose an available type.` : "."}`
      );
    }
  }

  function handleSetOverride(field, value) {
    setOverrides((prev) => {
      const baseVal = baseDerived[field];
      if (String(value) === String(baseVal)) {
        const next = { ...prev };
        delete next[field];
        return next;
      }
      return { ...prev, [field]: value };
    });
  }

  function handleResetOverride(field) {
    setOverrides((prev) => {
      if (!(field in prev)) return prev;
      const next = { ...prev };
      delete next[field];
      return next;
    });
  }

  const executeValuation = useCallback(
    async (payload, areaForTotal, locName) => {
      setLastSubmittedPayload(payload);
      setLastSubmittedArea(areaForTotal);
      setLastSubmittedLocalityName(locName);
      const res = await valuationReq.execute(payload);
      if (res) {
        if (onValuationResult) {
          onValuationResult(buildReportAdapter(res, form, context));
        }
        window.requestAnimationFrame(() => {
          resultsHeadingRef.current?.focus({ preventScroll: true });
        });
      }
    },
    [valuationReq, onValuationResult, form, context]
  );

  function handleSubmit(e) {
    e.preventDefault();
    const validation = validateValuateForm(form, { allowedLandTypes });
    if (!validation.valid) {
      setFieldErrors(validation.errors);
      return;
    }
    if (!context) {
      setFieldErrors({
        localityId: "Wait for locality context to finish loading before submitting.",
      });
      return;
    }
    setFieldErrors({});
    const payload = buildFairPricePayload(form, context, overrides);
    executeValuation(payload, parseFloat(form.areaSqft), context.locality_name || "");
  }

  const adapted = useMemo(() => {
    if (!valuationReq.data) return null;
    return adaptFairPriceResponse(valuationReq.data, { areaSqft: lastSubmittedArea });
  }, [valuationReq.data, lastSubmittedArea]);

  const hasConfirmedPatta = Boolean(
    confirmedDocument && confirmedDocument.review_status === "confirmed"
  );
  const sharesText = formatSharesSummary(context?.land_type_shares);

  const localityOptions = [
    { value: "", label: "Select a locality" },
    ...localities.map((loc) => ({
      value: String(loc.locality_id),
      label: loc.locality_name,
    })),
  ];

  const landTypeOptions = [{ value: "", label: "Select a land type" }, ...availableTypeOptions(context)];

  return (
    <div className="val-layout">
      <aside className="val-rail" aria-label="Plot valuation inputs">
        <Card
          title="Plot details"
          actions={isSamplePlot ? <Badge tone="warning">Sample inputs</Badge> : null}
        >
          <form onSubmit={handleSubmit} noValidate className="val-form">
            <Field
              label="Locality"
              required
              error={fieldErrors.localityId}
              hint={
                context
                  ? `Zone: ${context.zone_type} (${context.urban_rural})`
                  : "Choose one of the 18 covered Madurai localities."
              }
            >
              <Select
                value={form.localityId}
                options={localityOptions}
                onChange={(e) => updateField("localityId", e.target.value)}
              />
            </Field>

            {contextLoading && (
              <LoadingState label="Loading locality context…" compact />
            )}
            {form.localityId && contextReq.state === "offline" && (
              <OfflineState
                message="Cannot load locality context while offline."
                onRetry={() => form.localityId && contextReq.execute(form.localityId)}
              />
            )}
            {form.localityId && contextReq.state === "error" && (
              <ErrorState
                error={contextReq.error}
                fallbackMessage="Could not load derived context for this locality."
                onRetry={() => form.localityId && contextReq.execute(form.localityId)}
              />
            )}

            <Field
              label="Land type"
              required
              error={fieldErrors.landType}
              hint={`Only types with data in this locality are listed.${sharesText ? ` ${sharesText}` : ""}`}
            >
              <Select
                value={form.landType}
                options={landTypeOptions}
                onChange={(e) => updateField("landType", e.target.value)}
              />
            </Field>

            {sharesText && context?.provenance && (
              <div className="val-inline-prov">
                <EvidenceBadge
                  kind={resolveEvidenceKindFromProvenance(context.provenance)}
                  sourceNote="Land-type share computed from training parcels"
                />
              </div>
            )}

            <div className="val-two-col">
              <Field label="Plot area" required error={fieldErrors.areaSqft}>
                <NumberInput
                  unit="sq ft"
                  step="any"
                  min="1"
                  placeholder="e.g. 1500"
                  value={form.areaSqft}
                  onChange={(e) => updateField("areaSqft", e.target.value)}
                />
              </Field>

              <Field label="Road width" required error={fieldErrors.roadWidthFt}>
                <NumberInput
                  unit="ft"
                  step="any"
                  min="1"
                  placeholder="e.g. 30"
                  value={form.roadWidthFt}
                  onChange={(e) => updateField("roadWidthFt", e.target.value)}
                />
              </Field>
            </div>

            <Field
              label="Asking price (optional)"
              error={fieldErrors.askingPrice}
              hint="Leave blank to get an estimate and drivers without a fair-price verdict."
            >
              <NumberInput
                unit="₹/sq ft"
                step="any"
                min="1"
                placeholder="Optional"
                value={form.askingPrice}
                onChange={(e) => updateField("askingPrice", e.target.value)}
              />
            </Field>

            <div className="val-primary-actions">
              <Button
                type="submit"
                variant="primary"
                loading={valuationLoading}
                loadingLabel="Estimating…"
                disabled={isOffline || contextLoading}
                className="val-submit-btn"
              >
                Estimate and check price
              </Button>

              <Button
                type="button"
                variant="quiet"
                size="sm"
                onClick={handleFillSamplePlot}
              >
                Fill with a sample plot
              </Button>
            </div>

            {hasConfirmedPatta && (
              <div className="val-patta-row">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  leadingIcon="file-text"
                  onClick={handleAutofillFromPatta}
                >
                  Autofill from confirmed Patta #{confirmedDocument.id}
                </Button>
                {autofillMessage && <p className="val-muted val-patta-msg">{autofillMessage}</p>}
              </div>
            )}

            <Divider />

            <div className="val-secondary-rows">
              <button
                type="button"
                className="val-drawer-trigger"
                disabled={!context}
                onClick={() => setContextDrawerOpen(true)}
              >
                <span>Derived context</span>
                <span className="val-trigger-meta">
                  {context ? "7 landmarks" : "Select locality"}
                </span>
              </button>

              <div className="val-override-trigger-row">
                <button
                  type="button"
                  className="val-drawer-trigger"
                  disabled={!context}
                  onClick={() => setOverridesDrawerOpen(true)}
                >
                  <span>Advanced overrides</span>
                  <span className="val-trigger-meta">
                    {overriddenKeys.size > 0
                      ? `${overriddenKeys.size} active`
                      : "24 fields"}
                  </span>
                </button>
                {overriddenKeys.size > 0 && (
                  <Button
                    type="button"
                    variant="quiet"
                    size="sm"
                    onClick={() => setOverrides({})}
                  >
                    Reset
                  </Button>
                )}
              </div>

              <a
                href="#explore"
                className="val-pin-link"
                onClick={(e) => {
                  if (onNavigateToExplore) {
                    e.preventDefault();
                    onNavigateToExplore();
                  }
                }}
              >
                Value a map pin
              </a>
            </div>
          </form>
        </Card>
      </aside>

      <div className="val-workspace">
        <ValuateResults
          requestState={valuationReq.state}
          isLoading={valuationLoading}
          error={valuationReq.error}
          adapted={adapted}
          baseParcelPayload={lastSubmittedPayload}
          connection={connection}
          localityName={lastSubmittedLocalityName}
          onRetry={() =>
            lastSubmittedPayload &&
            executeValuation(lastSubmittedPayload, lastSubmittedArea, lastSubmittedLocalityName)
          }
          onOpenReport={adapted ? onOpenReport : null}
          resultsHeadingRef={resultsHeadingRef}
        />
      </div>

      <DerivedContextDrawer
        open={contextDrawerOpen}
        onClose={() => setContextDrawerOpen(false)}
        context={context}
        effectiveDerived={effectiveDerived}
        overriddenKeys={overriddenKeys}
      />

      <AdvancedOverridesDrawer
        open={overridesDrawerOpen}
        onClose={() => setOverridesDrawerOpen(false)}
        context={context}
        baseDerived={baseDerived}
        effectiveDerived={effectiveDerived}
        overriddenKeys={overriddenKeys}
        onOverride={handleSetOverride}
        onResetField={handleResetOverride}
        onResetAll={() => setOverrides({})}
      />
    </div>
  );
}
