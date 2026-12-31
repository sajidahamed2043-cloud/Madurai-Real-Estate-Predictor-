import React from "react";
import { formatInr as rupees } from "../valuate/formatters";
import { measurable, rangePositions, relativeLength } from "./chartScale";


export function RateRange({ range, estimate, asking }) {
  const marks = rangePositions(range, estimate, asking);
  if (!marks) return null;
  return <figure className="viz-range">
    <figcaption>80% range per sq ft · {rupees(range.low)} – {rupees(range.high)}</figcaption>
    <div className="viz-rail" aria-hidden="true">
      <span className="viz-band" style={{left: marks.start+"%", width: marks.end-marks.start+"%"}}/>
      <i style={{left: marks.estimate+"%"}}/>
      {marks.asking !== null && <i className="viz-ask" style={{left: marks.asking+"%"}}/>}
    </div>
    <div className="viz-key">
      <span>Estimate {rupees(estimate)}</span>
      {marks.asking !== null && <span>Asking {rupees(asking)}</span>}
    </div>
  </figure>;
}

export function CostStack({ model }) {
  const parts = [["Land", model.priceValue], ["Stamp duty", model.stampDutyAmount],
    ["Registration", model.registrationFeeAmount]];
  if (!parts.every(([,v]) => measurable(v)) || !measurable(model.totalAcquisitionCost) ||
      !model.totalAcquisitionCost) return null;
  return <figure className="viz-cost">
    <figcaption>Total cost · {rupees(model.totalAcquisitionCost)}</figcaption>
    <div className="viz-stack" aria-hidden="true">
      {parts.map(([label,value]) => <span key={label} style={{flex: value}}/>)}
    </div>
    <div className="viz-key">
      {parts.map(([label,value]) => <span key={label}>{label} {rupees(value)}</span>)}
    </div>
  </figure>;
}

// The surrounding result already provides the exact value, unit and status in words.
export function PriceBar({ value, max, budget, status }) {
  const ratio = relativeLength(value, max);
  if (ratio === null) return null;
  const limit = relativeLength(budget, max);
  return <div aria-hidden="true" className="viz-price" data-status={status}>
    <span style={{width: ratio*100+"%"}}/>
    {limit !== null && <i style={{left: limit*100+"%"}}/>}
  </div>;
}

export function PlotPair({ plots }) {
  const areas = plots.map(p => p.areaSqft);
  const totals = plots.map(p => p.totalReconciled);
  if (!areas.every(a => measurable(a) && a > 0) || !totals.every(measurable)) return null;
  return <figure className="viz-pair">
    <figcaption>Plot area and estimated total price</figcaption>
    <div>{plots.map((plot,i) => {
      const scale = Math.sqrt(plot.areaSqft / Math.max(...areas));
      return <div className="viz-plot" key={i}>
        <svg viewBox="-51 -28 102 56" aria-hidden="true">
          <g transform={`scale(${scale})`}>
            <path d="M-48 0L0 -24 48 0 0 24Z" stroke="var(--color-primary-text)" fill="var(--house-ground)" strokeWidth="2"/>
            <path d="M-36 0L0 -18 36 0 0 18Z" stroke="var(--house-cream)" strokeDasharray="4 3" fill="none" strokeWidth="2"/>
          </g>
        </svg>
        <span>Plot {i ? "B" : "A"} · {plot.areaSqft.toLocaleString("en-IN")} sq ft</span>
        <strong>{plot.totalText}</strong>
        <PriceBar value={plot.totalReconciled} max={Math.max(...totals)}/>
      </div>;
    })}</div>
  </figure>;
}
