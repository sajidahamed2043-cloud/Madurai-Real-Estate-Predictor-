import React, { useEffect, useState } from "react";
import { apiClient } from "../api/httpClient";
import { Button, Card, Field, Select, TextInput } from "../ui";

export default function CityModelPanel({ cityId, localities = [] }) {
  const [info, setInfo] = useState(null);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [form, setForm] = useState({ locality_id: "", latitude: "", longitude: "",
    area_sqft: "", road_width_ft: "", land_type: "residential" });
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    apiClient.get("/api/v1/city-model", { signal: controller.signal })
      .then(setInfo).catch(err => { if (!controller.signal.aborted) setError(err.userMessage || err.message); });
    return () => controller.abort();
  }, []);
  function change(key, value) {
    setForm(old => ({ ...old, [key]: value }));
    setResult(null);
  }
  function chooseLocality(value) {
    const loc = localities.find(row => String(row.locality_id) === value);
    setForm(old => ({ ...old, locality_id: value, latitude: loc?.latitude ?? "", longitude: loc?.longitude ?? "" }));
    setResult(null);
  }
  async function submit(event) {
    event.preventDefault();
    setLoading(true); setError(""); setResult(null);
    try {
      const payload = { ...form };
      for (const key of ["locality_id", "latitude", "longitude", "area_sqft", "road_width_ft"])
        payload[key] = Number(payload[key]);
      setResult(await apiClient.post("/api/v1/city-model/valuation", { json: payload }));
    } catch (err) { setError(err.userMessage || err.message); }
    finally { setLoading(false); }
  }
  return <Card title="City model">
    {error && <p role="alert">{error}</p>}
    {!info && !error && <p role="status">Loading model information…</p>}
    {info && !info.available && <p role="status">Model unavailable for this city.</p>}
    {info?.available && <>
      <p>Version {info.version} · Data basis {info.data_basis} · Test count {info.counts.test}</p>
      <p>{info.split_method} · Test MAE ₹{Number(info.test.mae).toFixed(2)}/sq ft</p>
      {info.held_out && <p>Held-out locality {info.held_out_locality} · MAE ₹{Number(info.held_out.mae).toFixed(2)}/sq ft · {info.held_out.sample_count} samples. Ranges may be unreliable for unseen localities.</p>}
      {info.data_basis === "synthetic" && <p role="note">Synthetic results do not establish real-world accuracy.</p>}
      {cityId !== "madurai" && <form onSubmit={submit}>
        <Field label="Locality">
          <Select value={form.locality_id} onChange={e => chooseLocality(e.target.value)}
            options={[{ value: "", label: "Choose locality" }, ...localities.map(r => ({
              value: String(r.locality_id), label: r.locality_name
            }))]} />
        </Field>
        {["latitude", "longitude", "area_sqft", "road_width_ft"].map(key =>
          <Field key={key} label={{ latitude: "Latitude", longitude: "Longitude",
            area_sqft: "Area (sq ft)", road_width_ft: "Road width (ft)" }[key]}>
            <TextInput type="number" step="any" required value={form[key]}
              onChange={e => change(key, e.target.value)} />
          </Field>)}
        <Field label="Land type">
          <Select value={form.land_type} onChange={e => change("land_type", e.target.value)}
            options={["residential", "commercial", "agricultural"].map(value => ({ value, label: value }))} />
        </Field>
        <Button type="submit" disabled={loading || !form.locality_id}>{loading ? "Estimating…" : "Estimate"}</Button>
      </form>}
      {result && <p role="status">₹{result.price_per_sqft.toFixed(2)}/sq ft · Total ₹{result.total_inr.toFixed(2)}
        {" · "}80% interval ₹{result.interval_80[0].toFixed(2)}–₹{result.interval_80[1].toFixed(2)}/sq ft</p>}
    </>}
  </Card>;
}
