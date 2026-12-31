import { formatInr } from "../valuate/formatters";
import { PriceBar } from "../ui/ResultGraphics";
import React, { useMemo, useState } from "react";
import { postBudgetFinderWithClient } from "../api/httpClient";
import EvidenceBadge from "../components/EvidenceBadge";
import { EmptyState, ErrorState, LoadingState, OfflineState } from "../components/RequestStates";
import { useApiRequest } from "../hooks/useApiRequest";
import { Badge, Button, Card, Field, NumberInput, Select } from "../ui";
import { resolveEvidenceKindFromProvenance } from "../utils/sourceProvenance";
import {
  BUDGET_LAND_TYPES,
  INITIAL_BUDGET_FORM,
  SAMPLE_BUDGET_FORM,
  adaptBudgetFinderResponse,
  buildBudgetPayload,
  formatLakhCroreReading,
  validateBudgetForm,
} from "./budgetFinderLogic";

function statusTone(status) {
  if (status === "within") return "success";
  if (status === "stretch") return "warning";
  if (status === "over") return "danger";
  return "neutral";
}

/**
 * Phase 6b Budget-to-locality finder panel (second mode in Compare).
 */
export default function BudgetFinderPanel({ connection = null }) {
  const [form, setForm] = useState(INITIAL_BUDGET_FORM);
  const [fieldErrors, setFieldErrors] = useState({});
  const [lastPayload, setLastPayload] = useState(null);

  const req = useApiRequest(
    async ({ signal, args }) => {
      const result = await postBudgetFinderWithClient(args[0], { signal });
      return { ...result, submittedBudget: args[0].budget_inr };
    },
    { immediate: false }
  );

  const adapted = useMemo(() => adaptBudgetFinderResponse(req.data), [req.data]);
  const budget = req.data?.submittedBudget;
  const maxCost = adapted && Math.max(budget, ...adapted.groups
    .filter(group => group.status !== "insufficient_data")
    .flatMap(group => group.items.map(row => row.medianTotalRaw).filter(Number.isFinite)));
  const budgetReading = useMemo(() => formatLakhCroreReading(form.budgetInr), [form.budgetInr]);
  const isOffline = connection?.phase === "offline";

  const landTypeOptions = [
    { value: "", label: "Select a land type" },
    ...BUDGET_LAND_TYPES.map((lt) => ({ value: lt, label: lt })),
  ];

  function handleFillSample() {
    setForm(SAMPLE_BUDGET_FORM);
    setFieldErrors({});
  }

  function handleClear() {
    setForm(INITIAL_BUDGET_FORM);
    setFieldErrors({});
    setLastPayload(null);
  }

  function handleSubmit(e) {
    e.preventDefault();
    const errs = validateBudgetForm(form);
    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) return;
    const payload = buildBudgetPayload(form);
    setLastPayload(payload);
    req.execute(payload);
  }

  return (
    <div className="bf-root">
      <Card title="Find localities by budget">
        <form className="bf-form" onSubmit={handleSubmit} noValidate>
          <div className="bf-form-grid">
            <Field
              label="Total budget"
              required
              error={fieldErrors.budgetInr}
              hint={budgetReading ? `Reading: ${budgetReading}` : ""}
            >
              <NumberInput
                unit="₹"
                min="1"
                step="any"
                value={form.budgetInr}
                onChange={(e) => setForm({ ...form, budgetInr: e.target.value })}
              />
            </Field>
            <Field label="Plot area" required error={fieldErrors.areaSqft}>
              <NumberInput
                unit="sq ft"
                min="1"
                step="any"
                value={form.areaSqft}
                onChange={(e) => setForm({ ...form, areaSqft: e.target.value })}
              />
            </Field>
            <Field label="Land type" required error={fieldErrors.landType}>
              <Select
                value={form.landType}
                options={landTypeOptions}
                onChange={(e) => setForm({ ...form, landType: e.target.value })}
              />
            </Field>
          </div>

          <div className="cmp-actions">
            <Button type="submit" variant="primary" disabled={req.state === "loading" || isOffline}>
              Find localities
            </Button>
            <Button type="button" variant="quiet" onClick={handleFillSample}>
              Fill with a sample
            </Button>
            <Button type="button" variant="quiet" onClick={handleClear}>
              Clear
            </Button>
          </div>
        </form>
      </Card>

      {req.state === "loading" && <LoadingState label="Ranking localities by budget…" />}
      {req.state === "offline" && (
        <OfflineState
          message="Budget finder is unavailable while the backend is offline."
          onRetry={() => lastPayload && req.execute(lastPayload)}
        />
      )}
      {req.state === "error" && (
        <ErrorState
          error={req.error}
          fallbackMessage="Could not rank localities for this budget."
          onRetry={() => lastPayload && req.execute(lastPayload)}
        />
      )}

      {req.state === "idle" && !adapted && (
        <EmptyState
          title="Enter a budget, plot area, and land type."
          nextStep="Fill the fields above or choose Fill with a sample, then select Find localities."
        />
      )}

      {adapted && (
        <div className="bf-results">
          <Card title="Localities ranked by total cost">
            <div className="bf-notes">
              <div className="cmp-metric-head">
                <p className="cmp-muted">{adapted.disclaimerText}</p>
                <EvidenceBadge
                  kind={
                    adapted.origin === "synthetic"
                      ? "synthetic"
                      : resolveEvidenceKindFromProvenance(req.data?.provenance)
                  }
                />
              </div>
              <p className="cmp-muted">{adapted.ratesNote}</p>
              {Number.isFinite(budget) && <p className="viz-limit">Vertical line shows your budget of {formatInr(budget)}</p>}
              <p className="cmp-muted">{adapted.exploreNoteText}</p>
              {adapted.nothingAffordable && (
                <div className="bf-none-banner" role="status">
                  {adapted.nothingAffordableText}
                </div>
              )}
            </div>
          </Card>

          {adapted.groups
            .filter((g) => g.count > 0)
            .map((group) => (
              <Card key={group.status} title={`${group.label} (${group.count})`}>
                {group.explanation && (
                  <p className="cmp-muted" style={{ marginBottom: "var(--space-2)" }}>
                    {group.explanation}
                  </p>
                )}
                <div className="bf-table-wrap">
                  <table className="bf-table">
                    <thead>
                      <tr>
                        <th>Locality</th>
                        <th className="bf-num">Typical total (median)</th>
                        <th className="bf-num">p25–p75 total range</th>
                        <th className="bf-num">Median / sq ft</th>
                        <th className="bf-num">Parcels</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {group.items.map((row) => (
                        <tr key={row.localityId}>
                          <td>
                            <div className="bf-loc-name">{row.localityName}</div>
                            {row.guidelineNote && (
                              <div className="cmp-muted">{row.guidelineNote}</div>
                            )}
                          </td>
                          <td className="bf-num cmp-tabular" data-label="Typical total">
                            {row.medianTotalText}
                            {row.status !== "insufficient_data" && <PriceBar value={row.medianTotalRaw}
                              max={maxCost} budget={budget} status={row.status}/>}
                          </td>
                          <td className="bf-num cmp-tabular" data-label="Middle 50%">{row.rangeText}</td>
                          <td className="bf-num cmp-tabular" data-label="Median rate">{row.medianPerSqftText}</td>
                          <td className="bf-num cmp-tabular" data-label="Parcels">{row.parcelCount}</td>
                          <td>
                            <Badge tone={statusTone(row.status)}>{row.statusLabel}</Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            ))}
        </div>
      )}
    </div>
  );
}
