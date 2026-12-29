import React, { useEffect, useRef, useState } from "react";
import { Button, Card, Field, TextInput } from "../ui";
import { isSimplePolygon, pointInPolygon, polygonArea, scaleFromPoints } from "./traceGeometry";

const EMPTY = { points: [], road: 0, items: [] };
const TYPES = ["room", "tree", "lawn", "path", "parking", "gate", "compound wall", "well", "sump"];
function validDesign(value) {
  if (!value || value.kind !== "traced-land-design" || value.version !== 1 || !Array.isArray(value.points) || !Array.isArray(value.items)) return false;
  if (!value.points.every(p => Number.isFinite(p.x) && Number.isFinite(p.y))) return false;
  if (!isSimplePolygon(value.points) || !Number.isInteger(value.road) || value.road < 0 || value.road >= value.points.length) return false;
  return value.items.every(item => Object.keys(item).every(key => ["type", "x", "y", "width", "depth", "rotation"].includes(key)) && TYPES.includes(item.type) && [item.x, item.y, item.width, item.depth, item.rotation].every(Number.isFinite) && item.width > 0 && item.depth > 0 && pointInPolygon(item, value.points));
}
export default function TraceLand({ cityId }) {
  const [design, setDesign] = useState(EMPTY), [image, setImage] = useState(null), [cal, setCal] = useState([]);
  const [mode, setMode] = useState("scale"), [distance, setDistance] = useState(""), [scale, setScale] = useState(null);
  const [x, setX] = useState(""), [y, setY] = useState(""), [length, setLength] = useState(""), [angle, setAngle] = useState("0");
  const [error, setError] = useState(""), [history, setHistory] = useState([]);
  const [drawingHeight, setDrawingHeight] = useState(700);
  const imageRef = useRef(null);
  useEffect(() => () => { if (imageRef.current) URL.revokeObjectURL(imageRef.current); }, []);
  function imageChange(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!["image/png", "image/jpeg"].includes(file.type) || file.size > 10 * 1024 * 1024) { setError("Choose a PNG or JPG no larger than 10 MB."); return; }
    if (imageRef.current) URL.revokeObjectURL(imageRef.current);
    imageRef.current = URL.createObjectURL(file);
    const nextUrl = imageRef.current;
    const probe = new Image();
    probe.onload = () => { if (imageRef.current === nextUrl) { setDrawingHeight(1000 * probe.naturalHeight / probe.naturalWidth); setImage(nextUrl); } };
    probe.onerror = () => setError("The selected image could not be opened.");
    probe.src = nextUrl;
    setCal([]); setScale(null); setError("");
  }
  function update(next) { setHistory(old => [...old, design]); setDesign(next); setError(""); }
  function addPoint(point) {
    if (![point.x, point.y].every(Number.isFinite)) { setError("Enter valid coordinates."); return; }
    const points = [...design.points, point];
    if (points.length >= 3 && !isSimplePolygon(points)) { setError("Outline crosses itself or has zero area."); return; }
    update({ ...design, points });
  }
  function clickImage(event) {
    const rect = event.currentTarget.getBoundingClientRect();
    const px = { x: (event.clientX - rect.left) / rect.width * 1000, y: (event.clientY - rect.top) / rect.height * drawingHeight };
    if (mode === "scale") { setCal(old => old.length === 2 ? [px] : [...old, px]); return; }
    if (!scale) { setError("Set the scale first."); return; }
    addPoint({ x: px.x * scale, y: px.y * scale });
  }
  function save() {
    if (!validDesign({ ...design, kind: "traced-land-design", version: 1 })) { setError("Complete a valid outline before saving."); return; }
    const blob = new Blob([JSON.stringify({ kind: "traced-land-design", version: 1, cityId, ...design }, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob), anchor = document.createElement("a"); anchor.href = url; anchor.download = "land-design.json"; anchor.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  async function load(event) {
    try { const file = event.target.files?.[0]; if (!file || file.size > 1024 * 1024) throw Error(); const data = JSON.parse(await file.text()); if (!validDesign(data) || (data.cityId && data.cityId !== cityId)) throw Error(); update({ points: data.points, road: data.road, items: data.items }); }
    catch { setError("Invalid design file or city."); } finally { event.target.value = ""; }
  }
  return <Card title="Trace my land" subtitle="Traced by you, not a survey. Rules not checked.">
    <p>The image stays in this browser and is not included in the design file.</p>
    <Field label="Background image, PNG or JPG up to 10 MB"><input type="file" accept="image/png,image/jpeg" onChange={imageChange} /></Field>
    {error && <p role="alert">{error}</p>}
    <div role="group" aria-label="Tracing mode"><Button aria-pressed={mode === "scale"} onClick={() => setMode("scale")}>Scale points</Button> <Button aria-pressed={mode === "outline"} onClick={() => setMode("outline")}>Outline corners</Button></div>
    <p>Click two points on the image, enter their distance, and select Set scale. Then select Outline corners and click each corner.</p>
    <Field label="Distance between scale points (ft)"><TextInput type="number" min="0" value={distance} onChange={e => setDistance(e.target.value)} /></Field>
    <Button onClick={() => { const value = cal.length === 2 && scaleFromPoints(cal[0], cal[1], distance); if (!value) setError("Choose two different points and a positive distance."); else { setScale(value); setError(""); } }}>Set scale</Button>
    <p role="status">{scale ? `Scale set. ${scale.toFixed(4)} ft per drawing unit.` : `${cal.length} of 2 scale points selected.`}</p>
    <svg role="img" aria-label="Tracing surface" viewBox={`0 0 1000 ${drawingHeight}`} onClick={clickImage} style={{ width: "100%", maxWidth: 800, background: "#ede7d8", border: "1px solid #687b68", touchAction: "manipulation" }}>
      {image && <image href={image} x="0" y="0" width="1000" height={drawingHeight} />}
      {scale && design.points.length > 0 && <polyline points={design.points.map(p => `${p.x / scale},${p.y / scale}`).join(" ")} fill="none" stroke="#165b42" strokeWidth="5" />}
      {cal.map((p, i) => <circle key={i} cx={p.x} cy={p.y} r="8" fill="#9b4e24" />)}
    </svg>
    <h3>Enter a corner</h3><p>Coordinates are in feet. This form provides a keyboard alternative to clicking.</p>
    <Field label="Corner X (ft)"><TextInput type="number" value={x} onChange={e => setX(e.target.value)} /></Field>
    <Field label="Corner Y (ft)"><TextInput type="number" value={y} onChange={e => setY(e.target.value)} /></Field>
    <Button onClick={() => { if (x === "" || y === "") { setError("Enter both coordinates."); return; } addPoint({ x: Number(x), y: Number(y) }); }}>Add corner</Button>
    <h3>Enter a side</h3><p>The angle is measured in degrees from the positive X axis. The first side starts at the last corner.</p>
    <Field label="Side length (ft)"><TextInput type="number" value={length} onChange={e => setLength(e.target.value)} /></Field>
    <Field label="Side angle (degrees)"><TextInput type="number" value={angle} onChange={e => setAngle(e.target.value)} /></Field>
    <Button onClick={() => { const l = Number(length), a = Number(angle) * Math.PI / 180, p = design.points.at(-1) || { x: 0, y: 0 }; if (!(l > 0) || !Number.isFinite(a)) { setError("Enter a positive length and an angle."); return; } if (!design.points.length) { update({ ...design, points: [p, { x: p.x + l * Math.cos(a), y: p.y + l * Math.sin(a) }] }); } else addPoint({ x: p.x + l * Math.cos(a), y: p.y + l * Math.sin(a) }); }}>Add side</Button>
    <ol>{design.points.map((p, i) => <li key={i}>Corner {i + 1}: ({p.x.toFixed(2)}, {p.y.toFixed(2)}) ft {design.points.length > 1 && `· side ${Math.hypot(p.x - design.points[(i + 1) % design.points.length].x, p.y - design.points[(i + 1) % design.points.length].y).toFixed(2)} ft`} <Button onClick={() => { const nx = Number(x), ny = Number(y); if (x === "" || y === "" || !Number.isFinite(nx) || !Number.isFinite(ny)) { setError("Enter replacement coordinates."); return; } const points = design.points.map((v, j) => j === i ? { x: nx, y: ny } : v); if (points.length >= 3 && !isSimplePolygon(points)) { setError("Outline crosses itself or has zero area."); return; } update({ ...design, points }); }}>Replace with entered corner</Button></li>)}</ol>
    <p>Area: {polygonArea(design.points).toFixed(2)} sq ft · traced by you, not a survey.</p>
    <Field label="Road side"><select value={design.road} onChange={e => update({ ...design, road: Number(e.target.value) })}>{design.points.map((_, i) => <option key={i} value={i}>Side {i + 1}</option>)}</select></Field>
    <Button disabled={!history.length} onClick={() => { setDesign(history.at(-1)); setHistory(history.slice(0, -1)); }}>Undo</Button> <Button onClick={() => { update(EMPTY); setCal([]); setScale(null); }}>Reset design</Button> <Button onClick={save}>Save design JSON</Button>
    <Field label="Load traced design JSON"><input type="file" accept="application/json,.json" onChange={load} /></Field>
  </Card>;
}
