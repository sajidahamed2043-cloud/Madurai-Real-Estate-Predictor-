import { PriceBar } from "../ui/ResultGraphics";
import React, { useEffect, useMemo, useState } from "react";
import { postInfraScenariosWithClient } from "../api/httpClient";
import EvidenceBadge from "../components/EvidenceBadge";
import { EmptyState, ErrorState, LoadingState, OfflineState } from "../components/RequestStates";
import { useApiRequest } from "../hooks/useApiRequest";
import { Badge, Button, Card, Checkbox, Divider, Field, NumberInput, Select, TextInput } from "../ui";
import { resolveEvidenceKindFromProvenance } from "../utils/sourceProvenance";
import {
  INITIAL_WHATIF_FORM,
  SAMPLE_WHATIF,
  WHATIF_CAPTION,
  WHATIF_PROJECT_TYPES,
  WHATIF_RULES_UNVERIFIED_NOTE,
  WHATIF_SEPARATE_FROM_MODEL_NOTE,
  WHATIF_STATUSES,
  adaptWhatIfResponse,
  buildWhatIfPayload,
  formatProjectTypeLabel,
  formatStageLabel,
  validateWhatIfForm,
} from "./whatIfLogic";
import "./whatif.css";

/**
 * Phase 6 migrated What-If screen (#what-if).
 * Empty locality by default with explicit "Fill with a sample scenario" button.
 */
export default function WhatIfView({
  localities = [],
  connection = null,
  prefill = null,
  onScenarioResult = null,
}) {
  const [form, setForm] = useState(INITIAL_WHATIF_FORM);
  const [fieldErrors, setFieldErrors] = useState({});
  const [lastPayload, setLastPayload] = useState(null);

  const req = useApiRequest(
    async ({ signal, args }) => {
      const res = await postInfraScenariosWithClient(args[0], { signal });
      if (onScenarioResult) {
        onScenarioResult(res);
      }
      return res;
    },
    { immediate: false }
  );

  useEffect(() => {
    if (!prefill) return;
    setForm((prev) => ({
      ...prev,
      localityId: prefill.localityId != null ? String(prefill.localityId) : prev.localityId,
      projectType: prefill.projectType || prev.projectType,
      status:
        prefill.status === "proposed"
          ? "announced"
          : prefill.status === "approved"
          ? "tendered"
          : prefill.status || prev.status,
      distanceKm: prefill.distanceKm != null ? String(prefill.distanceKm) : prev.distanceKm,
      hypoName: prefill.projectName || prev.hypoName,
      includeHypothetical: false,
    }));
    setFieldErrors({});
  }, [prefill]);

  const adapted = useMemo(() => adaptWhatIfResponse(req.data), [req.data]);
  const isOffline = connection?.phase === "offline";

  const localityOptions = [
    { value: "", label: "Select a locality" },
    ...localities.map((loc) => ({
      value: String(loc.locality_id),
      label: loc.locality_name,
    })),
  ];

  const typeOptions = WHATIF_PROJECT_TYPES.map((t) => ({
    value: t,
    label: formatProjectTypeLabel(t),
  }));

  const statusOptions = WHATIF_STATUSES.map((s) => ({
    value: s,
    label: formatStageLabel(s),
  }));

  function handleFillSample() {
    setForm(SAMPLE_WHATIF);
    setFieldErrors({});
  }

  function handleSubmit(e) {
    e.preventDefault();
    const errs = validateWhatIfForm(form);
    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) return;
    const payload = buildWhatIfPayload(form);
    setLastPayload(payload);
    req.execute(payload);
  }

  return (
    <div className="wif-root">
      <div className="wif-layout">
        <aside className="wif-rail">
          <Card title="Scenario inputs">
            <form className="wif-form" onSubmit={handleSubmit} noValidate>
              <Field label="Locality" required error={fieldErrors.localityId}>
                <Select
                  value={form.localityId}
                  options={localityOptions}
                  onChange={(e) => setForm({ ...form, localityId: e.target.value })}
                />
              </Field>
              <Field label="Plot area (optional)" error={fieldErrors.areaSqft}>
                <NumberInput
                  unit="sq ft"
                  min="1"
                  step="any"
                  value={form.areaSqft}
                  onChange={(e) => setForm({ ...form, areaSqft: e.target.value })}
                />
              </Field>
              <Checkbox
                label="Exclude projects already in model snapshot"
                checked={form.excludeSnapshotProjects}
                onChange={(e) =>
                  setForm({ ...form, excludeSnapshotProjects: e.target.checked })
                }
              />
              <Checkbox
                label="Add a hypothetical project"
                checked={form.includeHypothetical}
                onChange={(e) =>
                  setForm({ ...form, includeHypothetical: e.target.checked })
                }
              />

              {form.includeHypothetical && (
                <div className="wif-hypo">
                  <Field label="Project name">
                    <TextInput
                      value={form.hypoName}
                      onChange={(e) => setForm({ ...form, hypoName: e.target.value })}
                    />
                  </Field>
                  <Field label="Project type">
                    <Select
                      value={form.projectType}
                      options={typeOptions}
                      onChange={(e) => setForm({ ...form, projectType: e.target.value })}
                    />
                  </Field>
                  <Field label="Stage">
                    <Select
                      value={form.status}
                      options={statusOptions}
                      onChange={(e) => setForm({ ...form, status: e.target.value })}
                    />
                  </Field>
                  <Field label="Distance from centre" required error={fieldErrors.distanceKm}>
                    <NumberInput
                      unit="km"
                      min="0"
                      step="any"
                      value={form.distanceKm}
                      onChange={(e) => setForm({ ...form, distanceKm: e.target.value })}
                    />
                  </Field>
                </div>
              )}

              <div className="wif-actions">
                <Button
                  type="submit"
                  variant="primary"
                  disabled={req.state === "loading" || isOffline}
                >
                  Run scenario
                </Button>
                <Button type="button" variant="quiet" onClick={handleFillSample}>
                  Fill with a sample scenario
                </Button>
              </div>
            </form>
          </Card>
        </aside>

        <section className="wif-workspace" aria-label="What-If scenario results">
          {req.state === "loading" && <LoadingState label="Calculating Low / Base / High scenarios…" />}
          {req.state === "offline" && (
            <OfflineState
              message="Scenario calculation is unavailable while the backend is offline."
              onRetry={() => lastPayload && req.execute(lastPayload)}
            />
          )}
          {req.state === "error" && (
            <ErrorState
              error={req.error}
              fallbackMessage="Could not calculate infrastructure scenarios."
              onRetry={() => lastPayload && req.execute(lastPayload)}
            />
          )}

          {req.state === "idle" && !adapted && (
            <EmptyState
              title="Choose a locality to inspect scenario assumptions."
              nextStep="Select a locality on the left, or choose Fill with a sample scenario, then select Run scenario."
            />
          )}

          {adapted && (
            <Card
              title={`${adapted.localityName} — What-If scenarios`}
              subtitle={WHATIF_CAPTION}
              actions={
                <EvidenceBadge
                  kind={
                    adapted.origin === "synthetic"
                      ? "synthetic"
                      : resolveEvidenceKindFromProvenance(req.data?.provenance)
                  }
                />
              }
            >
              <div className="wif-results-stack">
                <p className="wif-muted">{adapted.rulesUnverifiedNote}</p>
                <p className="wif-muted">{adapted.explanation}</p>
                <p className="wif-muted">{adapted.separateFromModelNote}</p>

                <div className="wif-baseline">
                  <span className="wif-label">{adapted.baselineLabel}</span>
                  <strong className="wif-tabular">{adapted.baselineRateText}</strong>
                  {adapted.baselineTotalText && (
                    <span className="wif-muted wif-tabular">
                      Total: {adapted.baselineTotalText}
                    </span>
                  )}
                </div>

                <div className="wif-cards">
                  {adapted.scenarios.map((s) => (
                    <div key={s.key} className="wif-scenario-card">
                      <div className="wif-scenario-head">
                        <span className="wif-label">{s.label}</span>
                        <Badge tone="warning">Assumption</Badge>
                      </div>
                      <div className="wif-scenario-meta">
                        <Badge tone="neutral">{s.pctText}</Badge>
                      </div>
                      <div className="wif-scenario-val wif-tabular">{s.adjustedRateText}</div>
                      <PriceBar value={s.adjustedRate} max={Math.max(...adapted.scenarios.map(item => item.adjustedRate))}/>
                      {s.adjustedTotalText && (
                        <div className="wif-muted wif-tabular">Total: {s.adjustedTotalText}</div>
                      )}
                      {s.capped && (
                        <Badge tone="warning">
                          {s.capPct != null ? `${s.capPct}% cap applied` : "Cap applied"}
                        </Badge>
                      )}
                    </div>
                  ))}
                </div>

                <Divider label={`Projects included (${adapted.projects.length})`} />
                {adapted.projects.length === 0 ? (
                  <p className="wif-muted">{adapted.emptyProjectsText}</p>
                ) : (
                  <ul className="wif-project-list">
                    {adapted.projects.map((p) => (
                      <li key={p.key} className="wif-project-row">
                        <div>
                          <div className="wif-proj-name">{p.name}</div>
                          <div className="wif-muted">
                            {p.typeLabel} · Stage: {p.stageLabel} · {p.distanceText}
                          </div>
                        </div>
                        <EvidenceBadge
                          kind={
                            p.provenanceKind === "news_note"
                              ? "news_note"
                              : p.provenanceKind === "notice_approved"
                              ? "notice_approved"
                              : "seeded_project"
                          }
                        />
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </Card>
          )}
        </section>
      </div>
    </div>
  );
}
