import { CostStack } from "../ui/ResultGraphics";
import React, { useEffect, useMemo, useRef, useState } from "react";
import { postAcquisitionCostWithClient } from "../api/httpClient";
import EvidenceBadge from "../components/EvidenceBadge";
import { EmptyState, ErrorState, LoadingState, OfflineState } from "../components/RequestStates";
import { useApiRequest } from "../hooks/useApiRequest";
import {
  Card,
  DataTable,
  Field,
  Icon,
  NumberInput,
  SegmentedControl,
} from "../ui";
import { resolveGuidelineEvidenceKind } from "../utils/sourceProvenance";
import {
  adaptAcquisitionCostResponse,
  buildAcquisitionCostPayload,
  defaultPriceBasis,
  resolvePriceBasis,
} from "./acquisitionCostLogic";
import { formatAreaSqft, formatInr, formatPerSqft } from "./formatters";

/**
 * "Total cost" tab on the Valuate results workspace.
 * Calls POST /api/v1/valuation/acquisition-cost via httpClient + useApiRequest.
 * Never hardcodes duty or registration rates; displays unverified notice whenever
 * `rates_verified` is false.
 */
export default function AcquisitionCostTab({ adapted, connection = null }) {
  const [basis, setBasis] = useState(() => defaultPriceBasis(adapted));
  const [customPrice, setCustomPrice] = useState("");
  const lastValuationKeyRef = useRef("");

  const hasAsking = Boolean(
    adapted?.hasAsking &&
      adapted?.askingPricePerSqft != null &&
      Number(adapted.askingPricePerSqft) > 0
  );
  const reconnectCount = connection?.reconnectCount || 0;

  // Reset default basis whenever a new valuation arrives
  const valuationKey = `${adapted?.estimatePerSqft ?? ""}|${adapted?.areaSqft ?? ""}|${
    hasAsking ? adapted.askingPricePerSqft : ""
  }|${adapted?.guideline?.available ? adapted.guideline.median : ""}`;

  useEffect(() => {
    if (valuationKey !== lastValuationKeyRef.current) {
      lastValuationKeyRef.current = valuationKey;
      setBasis(defaultPriceBasis(adapted));
    }
  }, [valuationKey, adapted]);

  const resolved = useMemo(
    () => resolvePriceBasis({ basis, customPricePerSqft: customPrice, adapted }),
    [basis, customPrice, adapted]
  );

  const costReq = useApiRequest(
    ({ signal, args }) => postAcquisitionCostWithClient(args[0], { signal }),
    { immediate: false }
  );

  const activePayload = useMemo(() => {
    if (!resolved.valid || !adapted?.areaSqft) {
      return null;
    }
    return buildAcquisitionCostPayload({
      pricePerSqft: resolved.pricePerSqft,
      areaSqft: adapted.areaSqft,
      guideline: adapted.guideline,
    });
  }, [resolved.valid, resolved.pricePerSqft, adapted]);

  useEffect(() => {
    if (!activePayload) {
      return;
    }
    costReq.execute(activePayload);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    activePayload?.price_per_sqft,
    activePayload?.area_sqft,
    activePayload?.guideline_value_per_sqft,
  ]);

  // Auto-refetch on offline -> online recovery
  const prevReconnectRef = useRef(reconnectCount);
  useEffect(() => {
    if (reconnectCount <= prevReconnectRef.current) {
      return;
    }
    prevReconnectRef.current = reconnectCount;
    if (activePayload && costReq.state === "offline") {
      costReq.execute(activePayload);
    }
  }, [reconnectCount, activePayload, costReq]);

  const viewModel = useMemo(
    () => adaptAcquisitionCostResponse(costReq.data),
    [costReq.data]
  );
  const isLoading = costReq.state === "loading" || costReq.isRefetching;
  const guidelineAvailable = Boolean(adapted?.guideline?.available);
  const guidelineBadgeKind = guidelineAvailable
    ? resolveGuidelineEvidenceKind(adapted.guideline)
    : "unverified";

  const segmentOptions = [
    {
      value: "asking",
      label: "Asking price",
      disabled: !hasAsking,
    },
    {
      value: "estimate",
      label: "Model estimate",
    },
    {
      value: "custom",
      label: "Custom amount",
    },
  ];

  const rows = useMemo(() => {
    if (!viewModel || !viewModel.configured) {
      return [];
    }
    return [
      {
        id: "price",
        item: `Land price (${resolved.label}: ${formatPerSqft(resolved.pricePerSqft)} × ${formatAreaSqft(
          adapted.areaSqft
        )})`,
        amount: formatInr(viewModel.priceValue),
      },
      {
        id: "guideline",
        item: "Guideline value",
        isGuideline: true,
        amount:
          viewModel.guidelineValue != null
            ? formatInr(viewModel.guidelineValue)
            : "Not available",
      },
      {
        id: "duty-base",
        item: `Duty base (${viewModel.dutyBaseSource === "guideline" ? "guideline applied" : "price applied"})`,
        amount: formatInr(viewModel.dutyBase),
      },
      {
        id: "stamp-duty",
        item: `Stamp duty (${viewModel.stampDutyPct}%)`,
        amount: formatInr(viewModel.stampDutyAmount),
      },
      {
        id: "reg-fee",
        item: `Registration fee (${viewModel.registrationFeePct}%)`,
        amount: formatInr(viewModel.registrationFeeAmount),
      },
      {
        id: "govt-charges",
        item: "Total government charges",
        amount: formatInr(viewModel.totalGovtCharges),
        strong: true,
      },
      {
        id: "total-cost",
        item: "Total acquisition cost",
        amount: formatInr(viewModel.totalAcquisitionCost),
        total: true,
      },
    ];
  }, [viewModel, resolved, adapted]);

  const columns = [
    {
      key: "item",
      header: "Component",
      render: (row) => (
        <span
          className={
            row.total
              ? "val-acq-row-total"
              : row.strong
              ? "val-acq-row-strong"
              : "val-acq-row-label"
          }
        >
          <span>{row.item}</span>
          {row.isGuideline && guidelineAvailable && (
            <EvidenceBadge
              kind={guidelineBadgeKind}
              date={adapted.guideline.as_of_date || ""}
              sourceNote={`Median of ${adapted.guideline.count} record(s)`}
            />
          )}
        </span>
      ),
    },
    {
      key: "amount",
      header: "Amount (₹)",
      numeric: true,
      render: (row) => (
        <span
          className={
            row.total
              ? "val-acq-amt-total"
              : row.strong
              ? "val-acq-amt-strong"
              : undefined
          }
        >
          {row.amount}
        </span>
      ),
    },
  ];

  return (
    <Card
      title="Total acquisition cost (plain land sale deed)"
      subtitle="Estimated purchase price plus Tamil Nadu stamp duty and registration fee."
    >
      <div className="val-acq-stack">
        <div className="val-acq-controls">
          <div className="val-acq-seg-wrap">
            <span className="ui-field-label">Price to use</span>
            <SegmentedControl
              label="Price to use"
              options={segmentOptions}
              value={basis}
              onChange={(val) => setBasis(val)}
            />
            {!hasAsking && (
              <p className="val-muted val-acq-hint">
                Asking price is disabled because no asking price was entered for this valuation.
              </p>
            )}
            {basis === "estimate" && resolved.valid && (
              <p className="val-muted val-acq-hint">
                Model estimate, rounded to the nearest ₹1 / sq ft.
              </p>
            )}
          </div>

          {basis === "custom" && (
            <Field
              label="Custom price per sq ft"
              error={resolved.error}
              hint="Enter a positive rate per sq ft to compute stamp duty and registration fee."
              className="val-acq-custom-field"
            >
              <NumberInput
                unit="₹/sq ft"
                step="any"
                min="1"
                placeholder="e.g. 5000"
                value={customPrice}
                onChange={(e) => setCustomPrice(e.target.value)}
              />
            </Field>
          )}
        </div>

        {isLoading && (
          <LoadingState label="Calculating stamp duty and registration fee…" compact />
        )}

        {!isLoading && costReq.state === "offline" && (
          <OfflineState
            message="Cannot calculate acquisition cost while the backend is offline."
            note="Your selection is preserved and will recalculate automatically when reconnected."
            onRetry={() => activePayload && costReq.execute(activePayload)}
          />
        )}

        {!isLoading && costReq.state === "error" && (
          <ErrorState
            error={costReq.error}
            fallbackMessage="Could not calculate acquisition cost right now."
            onRetry={() => activePayload && costReq.execute(activePayload)}
          />
        )}

        {viewModel && !viewModel.configured && (
          <EmptyState
            title="Rates not configured."
            nextStep="Add an acquisition_costs section to config.yaml with Tamil Nadu stamp duty and registration fee rates to enable this calculation."
          />
        )}

        {viewModel && viewModel.configured && (
          <>
            {!viewModel.ratesVerified && (
              <div className="val-acq-notice" role="status">
                <Icon name="warning" size={16} />
                <div>
                  <p className="val-acq-notice-title">
                    Rates are from a configuration file and have not been confirmed against the
                    TNREGINET fee table.
                  </p>
                  <p className="val-acq-notice-meta">
                    {viewModel.ratesSourceUrl && (
                      <>
                        Source:{" "}
                        <a
                          href={viewModel.ratesSourceUrl}
                          target="_blank"
                          rel="noreferrer"
                          className="val-acq-link"
                        >
                          {viewModel.ratesSourceUrl}
                        </a>
                      </>
                    )}
                    {viewModel.ratesAsOf ? ` · As of ${viewModel.ratesAsOf}` : ""}
                  </p>
                </div>
              </div>
            )}

            {viewModel.guidelineMissing && (
              <div className="val-acq-guideline-note" role="status">
                <Icon name="info" size={16} />
                <span>{viewModel.guidelineMissingNote}</span>
              </div>
            )}

            <CostStack model={viewModel}/>
            <DataTable
              caption="Acquisition cost breakdown"
              columns={columns}
              rows={rows}
              rowKey={(row) => row.id}
            />

            <p className="val-muted val-acq-reason">{viewModel.dutyBaseReason}</p>

            {viewModel.scopeNotes.length > 0 && (
              <details className="val-acq-scope">
                <summary className="val-acq-scope-summary">
                  What is not covered ({viewModel.scopeNotes.length} notes)
                </summary>
                <ul className="val-reason-list val-acq-scope-list">
                  {viewModel.scopeNotes.map((note, idx) => (
                    <li key={`${idx}-${note}`}>{note}</li>
                  ))}
                </ul>
              </details>
            )}
          </>
        )}
      </div>
    </Card>
  );
}
