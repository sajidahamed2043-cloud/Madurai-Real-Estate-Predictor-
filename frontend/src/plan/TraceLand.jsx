import React, { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Button, Card, Field, TextInput } from "../ui";
import { isSimplePolygon, itemCorners, itemInsidePolygon, polygonArea, scaleFromPoints, traceToEditor } from "./traceGeometry";

import RoomEditorSection from "./RoomEditorSection";
import { computeEnvelopeSvg } from "./planLogic";
import { parseAndValidatePlanJson } from "./roomEditorLogic";
const HouseView = React.lazy(() => import("./HouseView"));

class HouseBoundary extends React.Component {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch() { this.props.onFallback(); }
  render() { return this.state.failed ? null : this.props.children; }
}

const EMPTY = { points: [], road: 0, items: [] };
const TYPES = ["room", "tree", "lawn", "path", "parking", "gate", "compound wall", "well", "sump"];
function validDesign(value) {
  if (!value || value.kind !== "traced-land-design" || value.version !== 1 || !Array.isArray(value.points) || !Array.isArray(value.items)) return false;
  if (!value.points.every(p => p && Object.keys(p).every(key => key === "x" || key === "y") && Number.isFinite(p.x) && Number.isFinite(p.y))) return false;
  if (!isSimplePolygon(value.points) || !Number.isInteger(value.road) || value.road < 0 || value.road >= value.points.length) return false;
  return value.items.every(item => Object.keys(item).every(key => ["type", "x", "y", "width", "depth", "rotation"].includes(key)) && TYPES.includes(item.type) && [item.x, item.y, item.width, item.depth, item.rotation].every(Number.isFinite) && item.width > 0 && item.depth > 0 && itemInsidePolygon(item, value.points));
}
export default function TraceLand({ latitude, cityId }) {
  const [design, setDesign] = useState(EMPTY), [image, setImage] = useState(null), [cal, setCal] = useState([]);
  const [mode, setMode] = useState("scale"), [distance, setDistance] = useState(""), [scale, setScale] = useState(null);
  const [x, setX] = useState(""), [y, setY] = useState(""), [length, setLength] = useState(""), [angle, setAngle] = useState("0");
  const [error, setError] = useState(""), [history, setHistory] = useState([]);
  const [drawingHeight, setDrawingHeight] = useState(700);
  const [rooms, setRooms] = useState([]), [costRate, setCostRate] = useState("");
  const [floors, setFloors] = useState("2"), [buildingHeight, setBuildingHeight] = useState("6.5");
  const frame = useMemo(() => traceToEditor(design.points), [design.points]);
  const form = { buildingHeightM: buildingHeight };
  const result = useMemo(() => {
    if (!frame || !Number.isInteger(Number(floors)) || Number(floors) < 1 || Number(floors) > 10 || !Number.isFinite(Number(buildingHeight)) || !(Number(buildingHeight) > 0)) return null;
    const zero = { value_ft: 0 }, edgeA = frame.polygon[design.road], edgeB = frame.polygon[(design.road + 1) % frame.polygon.length];
    const mx = (edgeA.x + edgeB.x) / 2, my = (edgeA.y + edgeB.y) / 2;
    const distances = { west: mx, east: frame.width - mx, north: my, south: frame.depth - my };
    const side = Object.keys(distances).reduce((a, b) => distances[a] < distances[b] ? a : b);
    return { plot_width_ft: frame.width, plot_depth_ft: frame.depth, buildable_width_ft: frame.width,
      buildable_depth_ft: frame.depth, road_width_ft: 0, road_side: side, floors: Number(floors),
      building_height_m: Number(buildingHeight), feasible: true, setbacks: { front: zero, rear: zero, left: zero, right: zero },
      traced_polygon: frame.polygon, traced_road: design.road, traced_items: design.items.map(entry => ({ ...entry, x: entry.x - frame.origin.x, y: entry.y - frame.origin.y })) };
  }, [frame, floors, buildingHeight, design.road, design.items]);
  const [item, setItem] = useState({ type: "tree", x: "", y: "", width: "", depth: "", rotation: "0" });
  const [selected, setSelected] = useState(null);
  const [show3d, setShow3d] = useState(false), [failed3d, setFailed3d] = useState(false);
  const onFallback = useCallback(() => { setFailed3d(true); setShow3d(false); }, []);
  const imageRef = useRef(null);
  const dragItem = useRef(null);
  const roomOrigin = useRef(null);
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
  function rebaseRooms(points) {
    const after = traceToEditor(points), before = roomOrigin.current;
    if (before && after && (before.x !== after.origin.x || before.y !== after.origin.y)) {
      setRooms(current => current.map(room => ({ ...room,
        x: room.x + before.x - after.origin.x,
        y: room.y + before.y - after.origin.y })));
    }
    if (after) roomOrigin.current = after.origin;
  }
  function update(next) {
    rebaseRooms(next.points);
    setHistory(old => [...old, design]);
    setDesign({ ...next, road: Math.min(next.road, Math.max(0, next.points.length - 1)) });
    setError("");
  }
  function moveItem(index, x, y) {
    const entry = { ...design.items[index], x, y };
    if (!itemInsidePolygon(entry, design.points)) {
      setError("The item must remain inside the plot.");
      return;
    }
    const items = design.items.map((item, i) => i === index ? entry : item);
    update({ ...design, items });
  }
  const xs = design.points.map(p => p.x), ys = design.points.map(p => p.y);
  const minX = Math.min(...xs, 0), minY = Math.min(...ys, 0);
  const width = Math.max(1, Math.max(...xs, 0) - minX), height = Math.max(1, Math.max(...ys, 0) - minY);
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
    const blob = new Blob([JSON.stringify({ kind: "traced-land-design", version: 1, cityId, ...design, rooms, floors, buildingHeight, costRate }, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob), anchor = document.createElement("a"); anchor.href = url; anchor.download = "land-design.json"; anchor.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  async function load(event) {
    try { const file = event.target.files?.[0]; if (!file || file.size > 1024 * 1024) throw Error(); const data = JSON.parse(await file.text()); if (!validDesign(data) || (data.cityId && data.cityId !== cityId)) throw Error(); const checked = parseAndValidatePlanJson(JSON.stringify({ schemaVersion: 1, form: {}, rooms: data.rooms || [], costRate: data.costRate || "", cityId })); if (!checked.ok) throw Error();
      const nextFloors = data.floors == null ? "2" : String(data.floors), nextHeight = data.buildingHeight == null ? "6.5" : String(data.buildingHeight);
      if (!Number.isInteger(Number(nextFloors)) || Number(nextFloors) < 1 || Number(nextFloors) > 10 || !(Number(nextHeight) > 0) || !Number.isFinite(Number(nextHeight))) throw Error();
      update({ points: data.points, road: data.road, items: data.items }); setRooms(checked.data.rooms); setFloors(nextFloors); setBuildingHeight(nextHeight); setCostRate(checked.data.costRate); }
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
      {scale && design.points.length >= 3 && <polygon points={design.points.map(p => `${p.x / scale},${p.y / scale}`).join(" ")} fill="none" stroke="#165b42" strokeWidth="5" />}
      {scale && design.items.map((entry, i) => <polygon key={i} points={itemCorners(entry).map(p => `${p.x / scale},${p.y / scale}`).join(" ")} fill={entry.type === "room" ? "#c5aa80" : "#76916c"} fillOpacity="0.7" stroke="#244d39" strokeWidth="3" />)}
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
    {design.points.length >= 3 && <svg role="group" aria-label="Traced plot and site items" viewBox={`${minX - width * 0.1} ${minY - height * 0.1} ${width * 1.2} ${height * 1.2}`} style={{ width: "100%", maxWidth: 600, maxHeight: 400, background: "#ede7d8", touchAction: "none" }} onPointerUp={event => {
      if (!dragItem.current) return;
      const { index, offsetX, offsetY } = dragItem.current;
      const matrix = event.currentTarget.getScreenCTM();
      dragItem.current = null;
      if (!matrix) return;
      const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
      moveItem(index, point.x + offsetX, point.y + offsetY);
    }} onPointerCancel={() => { dragItem.current = null; }}>
      <polygon points={design.points.map(p => `${p.x},${p.y}`).join(" ")} fill="#e3e7d4" stroke="#244d39" strokeWidth={Math.max(width, height) / 250} />
      <line x1={design.points[design.road]?.x} y1={design.points[design.road]?.y} x2={design.points[(design.road + 1) % design.points.length]?.x} y2={design.points[(design.road + 1) % design.points.length]?.y} stroke="#9b4e24" strokeWidth={Math.max(width, height) / 90} />
      {design.items.map((entry, index) => <polygon key={index} points={itemCorners(entry).map(p => `${p.x},${p.y}`).join(" ")} fill={entry.type === "room" ? "#c5aa80" : "#76916c"} stroke="#244d39" strokeWidth={Math.max(width, height) / 350} tabIndex="0" role="button" aria-label={`${entry.type} ${index + 1}, use arrow keys to move`} onPointerDown={event => {
        const svg = event.currentTarget.ownerSVGElement;
        const matrix = svg?.getScreenCTM();
        if (!matrix) return;
        const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
        dragItem.current = { index, offsetX: entry.x - point.x, offsetY: entry.y - point.y };
        svg.setPointerCapture(event.pointerId);
      }} onKeyDown={event => {
        const direction = { ArrowLeft: [-0.5, 0], ArrowRight: [0.5, 0], ArrowUp: [0, -0.5], ArrowDown: [0, 0.5] }[event.key];
        if (direction) { event.preventDefault(); moveItem(index, entry.x + direction[0], entry.y + direction[1]); }
      }} />)}
    </svg>}
    <Button disabled={!history.length} onClick={() => { const previous = history.at(-1); rebaseRooms(previous.points); setDesign(previous); setHistory(history.slice(0, -1)); }}>Undo</Button> <Button onClick={() => { update(EMPTY); setCal([]); setScale(null); }}>Reset design</Button> <Button onClick={save}>Save design JSON</Button>
    <div role="group" aria-label="Traced design view"><Button aria-pressed={!show3d} onClick={() => setShow3d(false)}>2D land</Button> <Button aria-pressed={show3d} disabled={!result} onClick={() => { setFailed3d(false); setShow3d(true); }}>3D land</Button></div>
    {failed3d && <p role="status">3D is unavailable. Continue in 2D.</p>}
    {show3d && result && <HouseBoundary onFallback={onFallback}><Suspense fallback={<p role="status">Loading 3D land…</p>}><HouseView latitude={latitude} result={result} rooms={rooms} enteredHeight={buildingHeight} onFallback={onFallback} /></Suspense></HouseBoundary>}
    <Field label="Floors"><TextInput type="number" min="1" max="10" step="1" value={floors} onChange={e => setFloors(e.target.value)} /></Field>
    <Field label="Building height (m)"><TextInput type="number" min="0" value={buildingHeight} onChange={e => setBuildingHeight(e.target.value)} /></Field>
    {result && <RoomEditorSection cityId={cityId} form={form} result={result} svgSpec={computeEnvelopeSvg(result)} rooms={rooms} setRooms={setRooms} costRate={costRate} setCostRate={setCostRate} envelopeIsCurrent />}
    <h3>Rooms and site items</h3><p>Items are illustrative. Enter centre coordinates and dimensions in feet. Select an item to edit, move or rotate it.</p>
    {design.items.some(entry => entry.type === "room") && <p role="alert">This older design contains room placeholders. They remain in the 2D site list but are not shown in the furnished house. Add them in the room editor to use floors and openings.</p>}
    {design.items.some(entry => !itemInsidePolygon(entry, design.points)) && <p role="alert">An item is outside the plot. Edit it before saving.</p>}
    <Field label="Item type"><select value={item.type} onChange={e => setItem({ ...item, type: e.target.value })}>{TYPES.filter(type => type !== "room").map(type => <option key={type} value={type}>{type}</option>)}</select></Field>
    {[["x", "Centre X (ft)"], ["y", "Centre Y (ft)"], ["width", "Item width (ft)"], ["depth", "Item depth (ft)"], ["rotation", "Rotation (degrees)"]].map(([key, label]) => <Field key={key} label={label}><TextInput type="number" value={item[key]} onChange={e => setItem({ ...item, [key]: e.target.value })} /></Field>)}
    <Button onClick={() => { const entry = { type: item.type, ...Object.fromEntries(["x", "y", "width", "depth", "rotation"].map(k => [k, Number(item[k])])) }; if (["x", "y", "width", "depth", "rotation"].some(k => item[k] === "" || !Number.isFinite(entry[k])) || entry.width <= 0 || entry.depth <= 0 || !itemInsidePolygon(entry, design.points)) { setError("Enter positive dimensions and place the entire item inside the plot."); return; } const items = [...design.items]; if (selected === null) items.push(entry); else items[selected] = entry; update({ ...design, items }); setSelected(null); }}> {selected === null ? "Place item" : "Update item"}</Button>
    <ul>{design.items.map((entry, index) => <li key={index}>{entry.type} at {entry.x}, {entry.y} ft, rotation {entry.rotation}° <Button onClick={() => { setSelected(index); setItem(Object.fromEntries(Object.entries(entry).map(([k, v]) => [k, String(v)]))); }}>Edit</Button> <Button onClick={() => { update({ ...design, items: design.items.filter((_, i) => i !== index) }); setSelected(null); }}>Delete</Button></li>)}</ul>
    <Field label="Load traced design JSON"><input type="file" accept="application/json,.json" onChange={load} /></Field>
  </Card>;
}
