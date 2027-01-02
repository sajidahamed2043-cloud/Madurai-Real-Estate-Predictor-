import Shortlist from "./Shortlist.jsx";
import LoanPlanner from "./LoanPlanner.jsx";
import React, { useEffect, useRef, useState } from "react";
import { fetchLocalityContextWithClient, postAcquisitionCostWithClient, postFairPriceWithClient, postPlanEnvelopeWithClient } from "../api/httpClient";
import { buildFairPricePayload, adaptFairPriceResponse, SAMPLE_PLOT } from "../valuate/valuateLogic";
import { useLocalityLandTypes, reconcileLandType, landTypeOptions } from "../hooks/useLocalityLandTypes";
import { buildAcquisitionCostPayload, adaptAcquisitionCostResponse } from "../valuate/acquisitionCostLogic";
import { formatInr } from "../valuate/formatters";
import { EMPTY_PLAN_FORM, SAMPLE_PLOT_VALUES, buildPlanPayload, PLAN_AMENDMENT_NOTE, PLAN_DISCLAIMER } from "../plan/planLogic";
import { matchesBuyScreening, costPerBuildable, mismatch, priceStatus, budgetStatus, covered } from "./check";
import "./buy.css";
import { TAMIL_REVIEW_NOTICE } from "../language/notice";

const sample = { ...SAMPLE_PLOT, ...SAMPLE_PLOT_VALUES, areaSqft: "2400", askingPrice: "5000", budget: "13000000" };
const fields = {
  localityId: "Locality", landType: "Land type", areaSqft: "Area (sq ft)", roadWidthFt: "Road width (ft)",
  askingPrice: "Asking price (₹/sq ft)", budget: "Budget (₹)", plotWidthFt: "Width (ft)", plotDepthFt: "Depth (ft)",
  roadSide: "Road side", areaType: "Area type", floors: "Floors", dwellings: "Dwellings", buildingHeightM: "Height (m)",
};

async function estimate(form) {
  const context = await fetchLocalityContextWithClient(form.localityId);
  const raw = await postFairPriceWithClient(buildFairPricePayload(form, context));
  return adaptFairPriceResponse(raw, { areaSqft: +form.areaSqft });
}

export default function BuyCheck({ cityId, localities, loading, screening, documentId }) {
  const [form, setForm] = useState({});
  const [results, setResults] = useState({});
  const [busy, setBusy] = useState(false);
  const [included, setIncluded] = useState(null);
  const checkVersion = useRef(0);
  const { context, status: typeStatus } = useLocalityLandTypes(form.localityId);
  useEffect(() => {
    if (!context) return;
    const next = reconcileLandType(form.landType, context);
    if (next !== form.landType) update({ ...form, landType: next });
  }, [context, form]);
  const { cost, plan, valuation, errors } = results;
  const options = {
    localityId: Object.fromEntries(localities.map(l => [l.locality_id, l.locality_name])),
    landType: Object.fromEntries(landTypeOptions(context).map(item => [item.value, item.label])), roadSide: ["north", "south", "east", "west"],
    areaType: { other: "Other areas", cba: "Continuous building area", ews: "Economically weaker section" },
  };
  const conflict = mismatch(form);
  const matches = matchesBuyScreening(screening, form, documentId, cityId);
  const showDocument = matches && included === screening;
  const range = valuation?.range80;
  const total = cost?.configured ? cost.totalAcquisitionCost : null;
  const unitCost = costPerBuildable(total, plan);
  const price = priceStatus(form.askingPrice, range);
  const budget = budgetStatus(total, form.budget);
  const missing = Object.keys(fields).filter(k => !form[k]).map(k => fields[k]);
  const unknown = [
    missing.length ? missing.join(", ") : null,
    price === "Not checked" && "Asking price comparison",
    budget === "Not checked" && "Budget comparison",
    cost?.guidelineMissing && "Matching guideline value",
    !covered(plan) && "Allowed building area",
    !showDocument && "Document screening",
    "Ownership, legal title and current approvals",
  ].filter(Boolean);

  function update(next) {
    checkVersion.current += 1;
    if (next.localityId !== form.localityId) next = { ...next, landType: "" };
    setForm(next);
    setResults({});
    setIncluded(null);
  }

  async function check(event) {
    event.preventDefault();
    const version = ++checkVersion.current;
    setBusy(true);
    setResults({});
    const next = { errors: [] };
    const has = (...keys) => keys.every(key => form[key]);
    async function attempt(key, label, run) {
      try { next[key] = await run(); }
      catch { next.errors.push(label + " unavailable. Check the inputs and connection, then retry."); }
    }
    if (has("localityId", "landType", "areaSqft", "roadWidthFt")) {
      await attempt("valuation", "Estimate", () => estimate(form));
      if (next.valuation && form.askingPrice) {
        await attempt("cost", "Cost", async () => adaptAcquisitionCostResponse(
          await postAcquisitionCostWithClient(buildAcquisitionCostPayload({
            pricePerSqft: +form.askingPrice, areaSqft: +form.areaSqft, guideline: next.valuation.guideline,
          }))));
      }
    }
    if (!conflict && form.landType === "residential" && has("areaSqft", "plotWidthFt", "plotDepthFt",
      "roadSide", "areaType", "roadWidthFt", "floors", "buildingHeightM", "dwellings")) {
      await attempt("plan", "Building rules", () => postPlanEnvelopeWithClient(buildPlanPayload({ ...EMPTY_PLAN_FORM, ...form })));
    }
    if (checkVersion.current === version) setResults(next);
    setBusy(false);
  }

  return <div className="buy">
    <form onSubmit={check}>
      <fieldset disabled={busy}>
        <legend>Plot details</legend>
        <button type="button" onClick={() => update(sample)}>Fill sample plot</button>
        {Object.entries(fields).map(([key, label]) => {
          const opts = options[key];
          const props = { value: form[key] ?? "", onChange: e => update({ ...form, [key]: e.target.value }) };
          return <label key={key}>{label}
            {opts ? <select {...props}><option value="">Choose…</option>
              {Object.entries(opts).map(([id, text]) => <option key={id} value={Array.isArray(opts) ? text : id}>{text}</option>)}
            </select> : <input type="number" step={["floors","dwellings"].includes(key) ? 1 : "any"}
              {...props} min={["floors","dwellings"].includes(key) ? 1 : 0.000001}/>}
          </label>;
        })}
        <small>Only types with data in this locality are listed.{typeStatus === "loading" ? " Loading types…" : typeStatus === "error" ? " Types unavailable; check your connection." : ""}</small>
        <button type="submit">{busy ? "Checking…" : "Check plot"}</button>
      </fieldset>
    </form>
    <div aria-live="polite">
      <small className="buy-print-review" lang="en" translate="no">{TAMIL_REVIEW_NOTICE}</small>
      <strong>Madurai · Synthetic estimates · Unverified rules</strong>
      {loading ? <p>Loading localities…</p> : !localities.length && <p>Localities unavailable. Check your connection and reload.</p>}
      {conflict && <p role="alert">Area mismatch. Width × depth gives {form.plotWidthFt * form.plotDepthFt} sq ft. Check dimensions before using building rules.</p>}
      {errors?.map(e => <p role="alert" key={e}>{e}</p>)}
      <section><h2>Asking price · {price}</h2>
        {range?.low > 0 && range.high > 0 && <>Estimated 80% range {formatInr(range.low)} – {formatInr(range.high)} per sq ft. Synthetic model, not a sale price.</>}
      </section>
      <section><h2>Acquisition cost · {budget}</h2>
        {total > 0 && <>{formatInr(total)} including stamp duty and registration. Rates {cost.ratesVerified ? "verified" : "unverified"} {cost.ratesAsOf}. {cost.dutyBaseReason}</>}
      </section>
      <LoanPlanner total={total} />
      <section><h2>Residential rectangle · {covered(plan) ? "Preliminary limits" : "Not checked"}</h2>
        {covered(plan) && <p>Footprint {plan.buildable_footprint_sqft} sq ft · Floor area limit {plan.floor_area_limit_sqft} sq ft</p>}
        {plan?.message} {PLAN_DISCLAIMER} {PLAN_AMENDMENT_NOTE}
      </section>
      <section><h2>Cost per buildable sq ft · {unitCost == null ? "Not available" : formatInr(unitCost, { decimals: 2 })}</h2>
        Total acquisition cost ÷ floor area limit under the rules
        {unitCost != null && <> = {formatInr(total)} ÷ {plan.floor_area_limit_sqft} sq ft</>}.
        {" "}Unverified limit, actual usable area may be smaller.
      </section>
      <section><h2>Document · {showDocument ? "Screened" : "Not checked"}</h2>
        {matches ? <label><input type="checkbox" checked={showDocument} onChange={e => setIncluded(e.target.checked ? screening : null)}/> Verify screening #{screening.document_id} is for this same plot</label>
          : screening ? "Screening details do not match. Review in Verify." : "Use Verify to screen a document."}
        {showDocument && <>{screening.checks.map(c => <p key={c.id}>{c.label} · {c.status} — {c.detail}</p>)}{screening.disclaimer}</>}
      </section>
      <section><h2>Still unknown</h2>{unknown.join(" · ")}</section>
      <Shortlist plot={!busy && valuation?.estimatePerSqft > 0 ? {
        cityId, area: Number(form.areaSqft), estimate: valuation.estimatePerSqft,
        asking: Number(form.askingPrice) || null, total, unitCost, synthetic: true,
        ratesVerified: Boolean(cost?.ratesVerified),
      } : null} />
      <button disabled={busy} onClick={() => window.print()}>Print checks</button>
    </div>
  </div>;
}
