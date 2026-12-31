import { RateRange } from "../ui/ResultGraphics";
import React, { useState } from "react";
import EvidenceBadge from "../components/EvidenceBadge";
import { EmptyState, ErrorState, LoadingState, OfflineState } from "../components/RequestStates";
import { Badge, Button, Card, DataTable, Divider, KeyValueList, Stat, Tabs } from "../ui";
import {
  resolveEvidenceKindFromProvenance,
  resolveGuidelineEvidenceKind,
} from "../utils/sourceProvenance";
import AcquisitionCostTab from "./AcquisitionCostTab";
import SensitivityTab from "./SensitivityTab";
import {
  formatAreaSqft,
  formatInr,
  formatPerSqft,
  formatPercent,
  formatSignedPerSqft,
} from "./formatters";

const RESULT_TABS = [
  { id: "summary", label: "Summary", panelId: "val-tab-panel-summary" },
  { id: "why", label: "Why", panelId: "val-tab-panel-why" },
  { id: "comparables", label: "Comparables", panelId: "val-tab-panel-comparables" },
  { id: "total-cost", label: "Total cost", panelId: "val-tab-panel-total-cost" },
  { id: "sensitivity", label: "Sensitivity", panelId: "val-tab-panel-sensitivity" },
];

function reliabilityBadgeTone(level) {
  const norm = String(level || "").toLowerCase();
  if (norm === "high") return "success";
  if (norm === "low") return "danger";
  return "warning";
}

function originSummaryLabel(origin) {
  const norm = String(origin || "").toLowerCase();
  if (norm === "synthetic") return "Synthetic training data";
  if (norm === "real") return "Real training data";
  if (norm === "mixed") return "Mixed training data";
  return "Unverified data origin";
}

function SummaryTabContent({ adapted }) {
  const { guideline, reliability, estimatePerSqft, askingPricePerSqft, hasAsking, range80 } =
    adapted;
  const relLevel = reliability?.level || "Medium";
  const relReasons = Array.isArray(reliability?.reasons) ? reliability.reasons.slice(0, 4) : [];

  const guidelineAvailable = Boolean(guideline && guideline.available);
  const gMedian = guidelineAvailable ? Number(guideline.median) : null;
  const maxBar = Math.max(
    gMedian || 0,
    hasAsking ? askingPricePerSqft || 0 : 0,
    estimatePerSqft || 0,
    1
  );

  const barWidth = (val) => Math.max(3, Math.round((Number(val) / maxBar) * 100));
  const ratios = guideline?.ratios || {};

  return (
    <div className="val-tab-stack">
      <Card
        title="Three-way price comparison"
        subtitle={
          hasAsking
            ? "Government guideline vs asking price vs model estimate (₹ / sq ft)"
            : "Government guideline vs model estimate (₹ / sq ft)"
        }
        actions={
          guidelineAvailable ? (
            <div className="val-badge-row">
              {guideline.fallback_land_type_used && (
                <Badge tone="neutral">All land types</Badge>
              )}
              {guideline.low_support && (
                <Badge tone="warning">Low support ({guideline.count})</Badge>
              )}
            </div>
          ) : null
        }
      >
        <RateRange range={range80} estimate={estimatePerSqft}
          asking={hasAsking ? askingPricePerSqft : null}/>
        {!guidelineAvailable ? (
          <p className="val-muted">
            {guideline?.note || "Guideline value is not loaded for this locality."}
          </p>
        ) : (
          <div className="val-compare-bars">
            <div className="val-bar-row">
              <div className="val-bar-head">
                <span className="val-bar-label-group">
                  <span className="val-bar-name">Guideline (median)</span>
                  <EvidenceBadge
                    kind={resolveGuidelineEvidenceKind(guideline)}
                    date={guideline.as_of_date || ""}
                    sourceNote={`Median of ${guideline.count} record(s)`}
                  />
                </span>
                <span className="val-tabular val-bar-value">
                  {formatPerSqft(gMedian)}
                  {guideline.min != null && guideline.max != null && guideline.count > 1 && (
                    <span className="val-muted">
                      {" "}
                      ({formatInr(guideline.min)}–{formatInr(guideline.max)})
                    </span>
                  )}
                </span>
              </div>
              <div className="val-bar-track">
                <div
                  className="val-bar-fill val-bar-fill-guideline"
                  style={{ width: `${barWidth(gMedian)}%` }}
                />
              </div>
            </div>

            {hasAsking && (
              <div className="val-bar-row">
                <div className="val-bar-head">
                  <span className="val-bar-label-group">
                    <span className="val-bar-name">Asking price</span>
                    <EvidenceBadge kind="user_entered" />
                  </span>
                  <span className="val-tabular val-bar-value">
                    {formatPerSqft(askingPricePerSqft)}
                  </span>
                </div>
                <div className="val-bar-track">
                  <div
                    className="val-bar-fill val-bar-fill-asking"
                    style={{ width: `${barWidth(askingPricePerSqft)}%` }}
                  />
                </div>
              </div>
            )}

            <div className="val-bar-row">
              <div className="val-bar-head">
                <span className="val-bar-label-group">
                  <span className="val-bar-name">Model estimate</span>
                  <EvidenceBadge
                    kind={resolveEvidenceKindFromProvenance(adapted.provenance)}
                    sourceNote={`Model trained on ${originSummaryLabel(adapted.trainingDataOrigin)}`}
                  />
                </span>
                <span className="val-tabular val-bar-value">
                  {formatPerSqft(estimatePerSqft)}
                  {range80.low != null && range80.high != null && (
                    <span className="val-muted">
                      {" "}
                      (80%: {formatInr(range80.low)}–{formatInr(range80.high)})
                    </span>
                  )}
                </span>
              </div>
              <div className="val-bar-track">
                <div
                  className="val-bar-fill val-bar-fill-estimate"
                  style={{ width: `${barWidth(estimatePerSqft)}%` }}
                />
              </div>
            </div>

            {(ratios.asking_vs_guideline != null ||
              ratios.estimate_vs_guideline != null ||
              ratios.asking_vs_estimate != null) && (
              <KeyValueList
                className="val-ratios-kv"
                items={[
                  ...(ratios.estimate_vs_guideline != null
                    ? [
                        {
                          id: "est-guide",
                          label: "Estimate vs guideline",
                          value: `${Number(ratios.estimate_vs_guideline).toFixed(2)}×`,
                        },
                      ]
                    : []),
                  ...(hasAsking && ratios.asking_vs_guideline != null
                    ? [
                        {
                          id: "ask-guide",
                          label: "Asking vs guideline",
                          value: `${Number(ratios.asking_vs_guideline).toFixed(2)}×`,
                        },
                      ]
                    : []),
                  ...(hasAsking && ratios.asking_vs_estimate != null
                    ? [
                        {
                          id: "ask-est",
                          label: "Asking vs estimate",
                          value: `${Number(ratios.asking_vs_estimate).toFixed(2)}×`,
                        },
                      ]
                    : []),
                ]}
              />
            )}

            {guideline.note && <p className="val-muted val-card-foot">{guideline.note}</p>}
          </div>
        )}
      </Card>

      {reliability && (
        <Card
          title="Estimate reliability"
          actions={
            <div className="val-badge-row">
              <Badge tone={reliabilityBadgeTone(relLevel)}>Reliability: {relLevel}</Badge>
              {reliability.outside_training_range && (
                <Badge tone="danger">Outside training range</Badge>
              )}
              <EvidenceBadge
                kind={resolveEvidenceKindFromProvenance(reliability.provenance)}
                sourceNote="Rule-based reliability score from comparable support, agreement, and range width"
              />
            </div>
          }
        >
          {relReasons.length > 0 && (
            <ul className="val-reason-list">
              {relReasons.map((reason, idx) => (
                <li key={`${idx}-${reason}`}>{reason}</li>
              ))}
            </ul>
          )}
          <p className="val-muted val-card-foot">
            Reflects how strongly similar parcels in the dataset support this estimate, not a
            guarantee of market sale price.
          </p>
        </Card>
      )}
    </div>
  );
}

function WhyTabContent({ adapted }) {
  const { baseValuePerSqft, estimatePerSqft, drivers } = adapted;

  return (
    <Card
      title="How the model arrived at this estimate"
      subtitle="Starting from the model baseline, each top driver pushes the rate up or down (₹ / sq ft)."
      actions={
        <EvidenceBadge
          kind={resolveEvidenceKindFromProvenance(adapted.provenance)}
          sourceNote="TreeSHAP feature contributions for this parcel"
        />
      }
    >
      <div className="val-shap-anchor-row">
        <span className="val-shap-anchor-label">Model baseline (SHAP base value)</span>
        <span className="val-tabular val-shap-anchor-val">
          {baseValuePerSqft != null ? formatPerSqft(baseValuePerSqft) : "—"}
        </span>
      </div>

      <Divider label="Top price drivers" />

      {drivers.length === 0 ? (
        <p className="val-muted">No feature contributions were returned for this plot.</p>
      ) : (
        <ul className="val-driver-list">
          {drivers.map((item) => (
            <li key={item.feature} className="val-driver-item">
              <div className="val-driver-top">
                <div className="val-driver-meta">
                  <span className="val-driver-sentence">{item.sentence}</span>
                  <span className="val-driver-raw">
                    {item.feature.replace(/_/g, " ")}: {String(item.value)}
                  </span>
                </div>
                <span
                  className={`val-tabular val-driver-effect val-driver-effect-${item.side}`}
                >
                  {formatSignedPerSqft(item.effect)}
                </span>
              </div>

              <div className="val-diverge-track" aria-hidden="true">
                <div className="val-diverge-half val-diverge-left">
                  {item.side === "negative" && (
                    <div
                      className="val-diverge-bar val-diverge-bar-neg"
                      style={{ width: `${item.widthPct}%` }}
                    />
                  )}
                </div>
                <div className="val-diverge-axis" />
                <div className="val-diverge-half val-diverge-right">
                  {item.side === "positive" && (
                    <div
                      className="val-diverge-bar val-diverge-bar-pos"
                      style={{ width: `${item.widthPct}%` }}
                    />
                  )}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}

      <Divider />

      <div className="val-shap-anchor-row val-shap-anchor-final">
        <span className="val-shap-anchor-label">Final model estimate</span>
        <span className="val-tabular val-shap-anchor-val">
          {formatPerSqft(estimatePerSqft)}
        </span>
      </div>
      <p className="val-muted val-card-foot">
        Showing the top {drivers.length} contributors. Remaining smaller features account for the
        residual difference between the baseline and final estimate.
      </p>
    </Card>
  );
}

function ComparablesTabContent({ adapted }) {
  const { comparables, estimatePerSqft } = adapted;
  const items = Array.isArray(comparables?.items) ? comparables.items : [];
  const hasItems = items.length > 0 && comparables?.median != null;
  const ratio =
    hasItems && Number(comparables.median) > 0
      ? estimatePerSqft / Number(comparables.median)
      : null;

  const columns = [
    {
      key: "locality_name",
      header: "Locality",
      render: (row) => (
        <span className="val-comp-loc">
          <span>{row.locality_name}</span>
          {!row.same_locality && <Badge tone="neutral">Nearby</Badge>}
        </span>
      ),
    },
    { key: "land_type", header: "Land type" },
    {
      key: "area_sqft",
      header: "Area (sq ft)",
      numeric: true,
      render: (row) =>
        Number(row.area_sqft).toLocaleString("en-IN", { maximumFractionDigits: 0 }),
    },
    {
      key: "road_width_ft",
      header: "Road (ft)",
      numeric: true,
      render: (row) =>
        Number(row.road_width_ft).toLocaleString("en-IN", { maximumFractionDigits: 0 }),
    },
    {
      key: "price_per_sqft",
      header: "Price / sq ft",
      numeric: true,
      render: (row) => formatInr(row.price_per_sqft),
    },
    {
      key: "provenance",
      header: "Source",
      render: (row) => (
        <EvidenceBadge kind={resolveEvidenceKindFromProvenance(row.provenance)} />
      ),
    },
  ];

  return (
    <Card
      title={`Comparable parcels (${items.length})`}
      subtitle={
        hasItems
          ? `Median ${formatPerSqft(comparables.median)} (range ${formatInr(
              comparables.min
            )}–${formatInr(comparables.max)})${
              ratio != null ? ` · Estimate is ${ratio.toFixed(2)}× median` : ""
            }`
          : "Similar parcels from the training dataset"
      }
      actions={
        comparables?.relaxed_land_type ? (
          <Badge tone="warning">Land type relaxed</Badge>
        ) : null
      }
    >
      <DataTable
        caption="Comparable parcels"
        columns={columns}
        rows={items}
        rowKey={(row, idx) => row.parcel_id ?? idx}
        empty="Not enough comparable parcels were found for this combination."
      />
    </Card>
  );
}

/**
 * Right-hand workspace for the Valuate screen.
 */
export default function ValuateResults({
  requestState = "idle",
  isLoading = false,
  error = null,
  adapted = null,
  baseParcelPayload = null,
  connection = null,
  localityName = "",
  onRetry = null,
  onOpenReport = null,
  resultsHeadingRef = null,
}) {
  const [activeTab, setActiveTab] = useState("summary");

  if (!adapted && requestState === "idle") {
    return (
      <div className="val-results-empty">
        <EmptyState
          title="Enter plot details to value a parcel."
          nextStep="Select a Madurai locality, land type, plot area, and road width on the left, then choose Estimate and check price. Leave asking price blank if you only need an estimate and price drivers."
        />
      </div>
    );
  }

  return (
    <div className="val-results-workspace" aria-live="polite">
      {isLoading && (
        <LoadingState label="Computing land estimate, ranges, and price drivers…" />
      )}

      {!isLoading && requestState === "offline" && (
        <OfflineState
          message="Cannot run valuation while the backend is offline."
          note="Your inputs are preserved. Reconnection is checked automatically."
          onRetry={onRetry}
        />
      )}

      {!isLoading && requestState === "error" && (
        <ErrorState
          error={error}
          fallbackMessage="Could not compute the parcel valuation right now."
          onRetry={onRetry}
        />
      )}

      {adapted && (
        <>
          <Card className="val-headline-card">
            <div className="val-headline-top">
              <div>
                <h2
                  ref={resultsHeadingRef}
                  tabIndex={-1}
                  className="val-results-heading"
                >
                  {localityName ? `${localityName} valuation` : "Parcel valuation"}
                </h2>
                <div className="val-badge-row val-headline-badges">
                  <EvidenceBadge
                    kind={resolveEvidenceKindFromProvenance(adapted.provenance)}
                    sourceNote={`LightGBM (${adapted.provenance?.model_variant || "model"}) · ${originSummaryLabel(
                      adapted.trainingDataOrigin
                    )}`}
                  />
                  {adapted.trainingDataOrigin === "synthetic" && (
                    <EvidenceBadge
                      kind="synthetic"
                      sourceNote="Model trained on synthetic benchmark parcels"
                    />
                  )}
                  {adapted.hasAsking && adapted.verdictLabel && (
                    <Badge tone={adapted.verdictTone}>
                      {adapted.verdictLabel}
                      {adapted.priceGapPct != null
                        ? ` (${formatPercent(adapted.priceGapPct, { decimals: 1 })})`
                        : ""}
                    </Badge>
                  )}
                </div>
              </div>

              {typeof onOpenReport === "function" && (
                <Button
                  variant="secondary"
                  size="sm"
                  leadingIcon="file-text"
                  onClick={onOpenReport}
                >
                  Create report
                </Button>
              )}
            </div>

            <div className="val-stats-grid">
              <Stat
                headline
                label="Estimated rate"
                value={formatInr(adapted.estimatePerSqft)}
                unit="/ sq ft"
                subtext={
                  adapted.range80.low != null && adapted.range80.high != null
                    ? `80% range: ${formatInr(adapted.range80.low)} – ${formatInr(
                        adapted.range80.high
                      )}`
                    : ""
                }
              />

              <Stat
                label={
                  adapted.areaSqft != null
                    ? `Estimated total (estimate × ${formatAreaSqft(adapted.areaSqft)})`
                    : "Estimated total"
                }
                value={adapted.totalValue != null ? formatInr(adapted.totalValue) : "—"}
                subtext={
                  adapted.range90.low != null && adapted.range90.high != null
                    ? `90% range: ${formatInr(adapted.range90.low)} – ${formatInr(
                        adapted.range90.high
                      )} / sq ft`
                    : ""
                }
              />
            </div>

            {adapted.reliability && (
              <div className="val-reliability-strip">
                <Badge tone={reliabilityBadgeTone(adapted.reliability.level)}>
                  Reliability: {adapted.reliability.level}
                </Badge>
                <span className="val-muted">
                  {Array.isArray(adapted.comparables?.items)
                    ? `${adapted.comparables.items.length} comparable parcels`
                    : "Comparable support checked"}
                  {adapted.hasAsking && adapted.askingPricePerSqft != null
                    ? ` · Asking ${formatPerSqft(adapted.askingPricePerSqft)}`
                    : " · No asking price entered"}
                </span>
              </div>
            )}
          </Card>

          <div className="val-tabs-block">
            <Tabs
              label="Valuation details"
              items={RESULT_TABS}
              activeId={activeTab}
              onChange={setActiveTab}
              idPrefix="val-result-tab"
            />
            <div className="val-tab-panel" role="tabpanel" id={`val-tab-panel-${activeTab}`}>
              {activeTab === "summary" && <SummaryTabContent adapted={adapted} />}
              {activeTab === "why" && <WhyTabContent adapted={adapted} />}
              {activeTab === "comparables" && <ComparablesTabContent adapted={adapted} />}
              {activeTab === "total-cost" && (
                <AcquisitionCostTab adapted={adapted} connection={connection} />
              )}
              {activeTab === "sensitivity" && (
                <SensitivityTab baseParcelPayload={baseParcelPayload} connection={connection} />
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
