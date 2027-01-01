import React, { useEffect, useRef, useState } from "react";
import { postPinValuationWithClient } from "../api/httpClient";
import { pinError } from "../explore/mapSpot";
import { formatInr } from "./formatters";
import { Button, Card } from "../ui";

export default function PinValuation({ spot, onClose }) {
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const request = useRef(null);
  useEffect(() => () => request.current?.abort(), []);

  async function submit(event) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const payload = { ...spot, land_type: values.get("land"), area_sqft: Number(values.get("area")) };
    if (values.get("road")) payload.road_width_ft = Number(values.get("road"));
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setResult(null);
    setError("");
    try {
      setResult(await postPinValuationWithClient(payload, { signal: controller.signal }));
    } catch (failure) {
      if (!controller.signal.aborted) setError(pinError(failure));
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return <Card title="Map spot valuation">
    <p>{spot.lat.toFixed(5)}, {spot.lng.toFixed(5)}</p>
    <form className="next-fields" onSubmit={submit} onChange={() => { setResult(null); setError(""); }}>
      <fieldset disabled={busy}>
        <label>Land type<select name="land" required><option value="">Choose…</option>
          <option value="residential">Residential</option><option value="commercial">Commercial</option>
          <option value="agricultural">Agricultural</option></select></label>
        <label>Area (sq ft)<input name="area" type="number" min="0.01" step="any" required /></label>
        <label>Road width (optional)<input name="road" type="number" min="0.01" step="any" /></label>
        <Button type="submit">Estimate map spot</Button>
      </fieldset>
    </form>
    <Button onClick={onClose}>Use locality valuation</Button>
    {busy && <p role="status">Estimating map spot…</p>}
    {error && <p role="alert">{error}</p>}
    {result && <div role="status">
      <strong>Synthetic data</strong>
      <p>{result.pin.assigned_locality} · {formatInr(result.predicted_price_per_sqft)} / sq ft</p>
      <p>Estimated 80% range {formatInr(result.interval_80_low)} – {formatInr(result.interval_80_high)}</p>
      <p>Model estimate. Verify independently.</p>
    </div>}
  </Card>;
}
