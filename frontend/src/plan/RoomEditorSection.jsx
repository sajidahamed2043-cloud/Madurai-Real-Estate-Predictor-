import { makeStarterLayout, starterNames } from "./starterLayouts";
import { buildHouseGeometry, METRES_PER_FOOT } from "./houseGeometry";
import { roomTypes, typeOfRoom, suggestType } from "./interior";
import OpeningEditor from "./OpeningEditor";
import { openingError, wall } from "./openings";
import { roomInsideTrace } from "./traceGeometry";
import React, { useMemo, useRef, useState } from "react";
import { Badge, Button, Card, Field, Select, TextInput } from "../ui";
import {
  BUILT_UP_DEFINITION,
  GRID_SNAP_FT,
  buildExportSvgString,
  deduplicateRoomName,
  estimateRoughCost,
  evaluateFloorRooms,
  findFirstFreeSpot,
  parseAndValidatePlanJson,
  serializePlanJson,
  shouldUseKeyNumberLabel,
  snapToGrid,
  summarizePlanAreas,
} from "./roomEditorLogic";

const EMPTY_ROOM_FORM = { name: "", width: "", depth: "", x: "0", y: "0" };

function fmtInr(value) {
  return `₹${Number(value).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
}

export default function RoomEditorSection({
  cityId = "madurai",
  form,
  result,
  svgSpec,
  rooms,
  setRooms,
  costRate,
  setCostRate,
  envelopeIsCurrent,
  onLoadPlanForm,
}) {
  const floorCount = Math.max(1, Number(result?.floors || 1));
  const [starter, setStarter] = useState("1BHK");
  const [starterNotice, setStarterNotice] = useState("");
  const [pendingStarter, setPendingStarter] = useState(null);
  const [activeFloor, setActiveFloor] = useState(1);
  const [selectedRoomId, setSelectedRoomId] = useState(null);
  const [roomForm, setRoomForm] = useState({ ...EMPTY_ROOM_FORM });
  const [formError, setFormError] = useState("");
  const [freeSpotNote, setFreeSpotNote] = useState("");
  const [ioMessage, setIoMessage] = useState("");
  const [ioError, setIoError] = useState("");
  const dragRef = useRef(null);
  const fileInputRef = useRef(null);

  const invalidOpening = openingError(rooms);
  const safeFloor = Math.min(activeFloor, floorCount);
  const buildableW = Number(result?.buildable_width_ft || 0);
  const buildableD = Number(result?.buildable_depth_ft || 0);

  const stairPlan = useMemo(()=>rooms.some(r=>typeOfRoom(r)==="staircase") && result
    ? buildHouseGeometry(result,rooms,form.buildingHeightM).storeys[safeFloor-1] : null,
    [rooms,result,form.buildingHeightM,safeFloor]);
  const floorRooms = useMemo(
    () => (stairPlan?.floorRooms || evaluateFloorRooms(rooms, safeFloor, buildableW, buildableD)).map(room =>
      result.traced_polygon && !roomInsideTrace(room, result.traced_polygon)
        ? { ...room, hasIssue: true, flags: [...room.flags, "Outside the traced plot"] } : room),
    [rooms, safeFloor, buildableW, buildableD, stairPlan, result]
  );

  const summary = useMemo(
    () => summarizePlanAreas(rooms, floorCount, result),
    [rooms, floorCount, result]
  );

  const roughCost = useMemo(
    () => estimateRoughCost(summary.totalAreaSqft, costRate),
    [summary.totalAreaSqft, costRate]
  );

  const br = svgSpec?.buildableRect || null;
  const scaleX = br && buildableW > 0 ? br.w / buildableW : 1;
  const scaleY = br && buildableD > 0 ? br.h / buildableD : 1;

  function blurOnWheel(e) {
    e.currentTarget.blur();
  }

  function updateSizeField(key, val) {
    setRoomForm((rf) => {
      const next = { ...rf, [key]: val };
      if (!selectedRoomId) {
        const w = Number(next.width);
        const d = Number(next.depth);
        if (Number.isFinite(w) && w > 0 && Number.isFinite(d) && d > 0) {
          const spot = findFirstFreeSpot(w, d, rooms, safeFloor, buildableW, buildableD);
          if (spot) {
            next.x = String(spot.x);
            next.y = String(spot.y);
            setFreeSpotNote("");
          } else {
            setFreeSpotNote("No free spot fits inside the buildable area for this room size.");
          }
        } else {
          setFreeSpotNote("");
        }
      }
      return next;
    });
  }

  function selectRoom(rm) {
    setSelectedRoomId(rm.id);
    setRoomForm({
      name: rm.name,
      type: typeOfRoom(rm),
      width: String(rm.width),
      depth: String(rm.depth),
      x: String(rm.x),
      y: String(rm.y),
    });
    setFormError("");
    setFreeSpotNote("");
  }

  function handleSaveRoom(e) {
    e.preventDefault();
    const type = typeOfRoom(roomForm);
    const rawName = roomForm.name.trim();
    const width = Number(roomForm.width);
    const depth = Number(roomForm.depth);
    const x = snapToGrid(Number(roomForm.x));
    const y = snapToGrid(Number(roomForm.y));
    if (!rawName) {
      setFormError("Enter a room name.");
      return;
    }
    if (!Number.isFinite(width) || width <= 0 || !Number.isFinite(depth) || depth <= 0) {
      setFormError("Enter positive width and depth in feet.");
      return;
    }
    setFormError("");
    const name = deduplicateRoomName(rawName, rooms, safeFloor, selectedRoomId);
    if (selectedRoomId && rooms.some((r) => r.id === selectedRoomId)) {
      setRooms((prev) =>
        prev.map((r) =>
          r.id === selectedRoomId ? { ...r, name, type, width, depth, x, y } : r
        )
      );
    } else {
      const id = `rm_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
      setRooms((prev) => [...prev, { id, name, type, floor: safeFloor, width, depth, x, y }]);
      setSelectedRoomId(null);
      setRoomForm({ ...EMPTY_ROOM_FORM });
      setFreeSpotNote("");
    }
  }

  function handleDeleteRoom(id) {
    setRooms((prev) => prev.filter((r) => r.id !== id));
    if (selectedRoomId === id) {
      setSelectedRoomId(null);
      setRoomForm({ ...EMPTY_ROOM_FORM });
    }
  }

  function moveRoomBy(id, dx, dy) {
    setRooms((prev) =>
      prev.map((r) => {
        if (r.id !== id) return r;
        const nx = snapToGrid(r.x + dx);
        const ny = snapToGrid(r.y + dy);
        if (selectedRoomId === id) {
          setRoomForm((rf) => ({ ...rf, x: String(nx), y: String(ny) }));
        }
        return { ...r, x: nx, y: ny };
      })
    );
  }

  function handleCanvasKeyDown(e) {
    if (!selectedRoomId) return;
    if (e.key === "ArrowLeft") {
      e.preventDefault();
      moveRoomBy(selectedRoomId, -GRID_SNAP_FT, 0);
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      moveRoomBy(selectedRoomId, GRID_SNAP_FT, 0);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      moveRoomBy(selectedRoomId, 0, -GRID_SNAP_FT);
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      moveRoomBy(selectedRoomId, 0, GRID_SNAP_FT);
    }
  }

  function onRoomPointerDown(e, rm) {
    e.stopPropagation();
    selectRoom(rm);
    const svg = e.currentTarget.ownerSVGElement;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    dragRef.current = {
      id: rm.id,
      startClientX: e.clientX,
      startClientY: e.clientY,
      origX: rm.x,
      origY: rm.y,
      pxPerSvgX: rect.width / (svgSpec?.viewWidth || 480),
      pxPerSvgY: rect.height / (svgSpec?.viewHeight || 360),
    };
    e.currentTarget.setPointerCapture?.(e.pointerId);
  }

  function onRoomPointerMove(e) {
    const drag = dragRef.current;
    if (!drag) return;
    const dxFt = (e.clientX - drag.startClientX) / (drag.pxPerSvgX * scaleX);
    const dyFt = (e.clientY - drag.startClientY) / (drag.pxPerSvgY * scaleY);
    const nx = snapToGrid(drag.origX + dxFt);
    const ny = snapToGrid(drag.origY + dyFt);
    setRooms((prev) => prev.map((r) => (r.id === drag.id ? { ...r, x: nx, y: ny } : r)));
    if (selectedRoomId === drag.id) {
      setRoomForm((rf) => ({ ...rf, x: String(nx), y: String(ny) }));
    }
  }

  function onRoomPointerUp() {
    dragRef.current = null;
  }

  function downloadFile(filename, content, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  function handleExportSvg() {
    if (!envelopeIsCurrent) return;
    const svgStr = buildExportSvgString(svgSpec, result, floorRooms, safeFloor);
    downloadFile(`plan-floor-${safeFloor}.svg`, svgStr, "image/svg+xml");
    setIoError("");
    setIoMessage(`Exported floor ${safeFloor} SVG drawing.`);
  }

  function handleSaveJson() {
    if (!envelopeIsCurrent) return;
    const raw = serializePlanJson({ form, rooms, costRate, cityId });
    downloadFile(`${cityId}-plan.json`, raw, "application/json");
    setIoError("");
    setIoMessage("Saved plan JSON.");
  }

  function handleLoadJsonFile(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    file.text().then((txt) => {
      const parsed = parseAndValidatePlanJson(txt);
      if (!parsed.ok) {
        setIoError(parsed.error);
        setIoMessage("");
        return;
      }
      if ((parsed.data.cityId || "madurai") !== cityId) {
        setIoError("This plan belongs to another city. Switch cities before loading it.");
        setIoMessage("");
        return;
      }
      setIoError("");
      setRooms(parsed.data.rooms);
      setCostRate(parsed.data.costRate);
      if (onLoadPlanForm && parsed.data.form) {
        onLoadPlanForm(parsed.data.form);
      }
      setSelectedRoomId(null);
      setIoMessage(`Loaded ${parsed.data.rooms.length} room(s) from plan JSON.`);
    });
    e.target.value = "";
  }

  function applyStarter(confirm = false) {
    if (!envelopeIsCurrent) return;
    const next = makeStarterLayout(starter, result);
    if (!next) {
      setStarterNotice("This layout does not fit the buildable area.");
      setPendingStarter(null);
      return;
    }
    if (rooms.length && (!confirm || pendingStarter?.rooms !== rooms || pendingStarter?.result !== result)) {
      setPendingStarter({ rooms, result });
      setStarterNotice("");
      return;
    }
    setRooms(next.map(room => ({ ...room, id: crypto.randomUUID() })));
    setActiveFloor(1);
    setSelectedRoomId(null);
    setRoomForm({ ...EMPTY_ROOM_FORM });
    setPendingStarter(null);
    setStarterNotice("Starter layout added. You can edit each room.");
  }

  return (
    <Card
      title="Room Editor, Area Summary & Rough Cost"
      subtitle={BUILT_UP_DEFINITION}
      actions={!result.traced_polygon &&
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
          <Button variant="secondary" size="sm" onClick={handleExportSvg} disabled={!envelopeIsCurrent}>
            Download SVG
          </Button>
          <Button variant="secondary" size="sm" onClick={handleSaveJson} disabled={!envelopeIsCurrent || !!invalidOpening}>
            Save JSON
          </Button>
          <Button variant="secondary" size="sm" onClick={() => fileInputRef.current?.click()}>
            Load JSON
          </Button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".json,application/json"
            onChange={handleLoadJsonFile}
            style={{ display: "none" }}
          />
        </div>
      }
    >
      <style>{`
        .plan-editor-split { display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(280px, 1fr); gap: 1rem; align-items: start; }
        @media (max-width: 900px) { .plan-editor-split { grid-template-columns: 1fr; } }
      `}</style>

      {!envelopeIsCurrent && (
        <div className="warning-callout" role="status" style={{ marginBottom: "0.6rem" }}>
          Envelope is out of date. Recompute the buildable envelope before exporting SVG or saving JSON. Rooms are kept.
        </div>
      )}

      <section aria-label="Starter layouts">
        <h3>Starter layouts</h3>
        <p>Starting ideas only. Designs are unapproved.</p>
        <div className="next-fields">
          <label>Starter layout<select value={starter} onChange={e => {
            setStarter(e.target.value);
            setPendingStarter(null);
            setStarterNotice("");
          }}>{starterNames.map(name => <option key={name}>{name}</option>)}</select></label>
          <Button onClick={() => applyStarter()} disabled={!envelopeIsCurrent}>Place starter layout</Button>
        </div>
        {pendingStarter && <div role="group" aria-label="Confirm room replacement">
          <p role="status">Replace all existing rooms on every floor with this layout?</p>
          <Button onClick={() => applyStarter(true)} disabled={!envelopeIsCurrent}>Replace rooms</Button>
          <Button onClick={() => setPendingStarter(null)}>Keep my rooms</Button>
        </div>}
        {starterNotice && <p role="status">{starterNotice}</p>}
      </section>
      {ioError && (
        <div className="alert-error" role="alert" style={{ marginBottom: "0.6rem" }}>
          {ioError}
        </div>
      )}
      {ioMessage && (
        <div className="prefill-banner" role="status" style={{ marginBottom: "0.6rem" }}>
          {ioMessage}
        </div>
      )}

      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem", marginBottom: "0.75rem" }}>
        {Array.from({ length: floorCount }, (_, idx) => idx + 1).map((f) => (
          <Button
            key={f}
            variant={safeFloor === f ? "primary" : "secondary"}
            size="sm"
            onClick={() => {
              setActiveFloor(f);
              setSelectedRoomId(null);
              setRoomForm({ ...EMPTY_ROOM_FORM });
              setFreeSpotNote("");
            }}
          >
            Floor {f}
          </Button>
        ))}
      </div>

      {invalidOpening && <p role="alert">{invalidOpening} Correct openings before saving.</p>}
      {floorRooms.length > 0 && <OpeningEditor key={safeFloor} rooms={rooms} floor={safeFloor}
        road={result.road_side} setRooms={setRooms} current={envelopeIsCurrent} />}

      <p className="muted-note">Room type follows the name until you select one. Staircases need room for a straight flight and a landing above. Fit checks are illustrative.</p>
      {/* Add / Edit room strictly by form; wheel blurred to stop accidental spinner edits */}
      <form
        noValidate
        onSubmit={handleSaveRoom}
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(110px, 1fr))",
          gap: "0.5rem",
          alignItems: "end",
          marginBottom: "0.5rem",
        }}
      >
        <Field label="Room name">
          <TextInput
            placeholder="e.g. Hall"
            value={roomForm.name}
            onChange={(e) => setRoomForm((rf) => ({ ...rf, name: e.target.value }))}
          />
        </Field>
        <Field label="Room type">
          <Select value={roomForm.type || suggestType(roomForm.name)}
            onChange={e=>setRoomForm(rf=>({...rf,type:e.target.value}))}>
            {roomTypes.map(t=><option key={t} value={t}>{t[0].toUpperCase()+t.slice(1)}</option>)}
          </Select>
        </Field>
        <Field label="Width (ft)">
          <TextInput
            type="number"
            step="any"
            placeholder="e.g. 12"
            value={roomForm.width}
            onWheel={blurOnWheel}
            onChange={(e) => updateSizeField("width", e.target.value)}
          />
        </Field>
        <Field label="Depth (ft)">
          <TextInput
            type="number"
            step="any"
            placeholder="e.g. 15"
            value={roomForm.depth}
            onWheel={blurOnWheel}
            onChange={(e) => updateSizeField("depth", e.target.value)}
          />
        </Field>
        <Field label="X offset (ft)">
          <TextInput
            type="number"
            step="0.5"
            value={roomForm.x}
            onWheel={blurOnWheel}
            onChange={(e) => setRoomForm((rf) => ({ ...rf, x: e.target.value }))}
          />
        </Field>
        <Field label="Y offset (ft)">
          <TextInput
            type="number"
            step="0.5"
            value={roomForm.y}
            onWheel={blurOnWheel}
            onChange={(e) => setRoomForm((rf) => ({ ...rf, y: e.target.value }))}
          />
        </Field>
        <div style={{ display: "flex", gap: "0.4rem" }}>
          <Button type="submit" variant="primary" size="sm">
            {selectedRoomId ? "Update room" : "Add room"}
          </Button>
          {selectedRoomId && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => {
                setSelectedRoomId(null);
                setRoomForm({ ...EMPTY_ROOM_FORM });
              }}
            >
              Cancel
            </Button>
          )}
        </div>
      </form>
      {freeSpotNote && (
        <div className="warning-callout" role="status" style={{ marginBottom: "0.5rem" }}>
          {freeSpotNote}
        </div>
      )}
      {formError && (
        <div className="alert-error" role="alert" style={{ marginBottom: "0.5rem" }}>
          {formError}
        </div>
      )}

      {/* Side-by-side split: large canvas left, room key & summary right; stacks below 900px */}
      <div className="plan-editor-split">
        {svgSpec && br && (
          <div
            tabIndex={0}
            onKeyDown={handleCanvasKeyDown}
            aria-label="Room layout canvas. Select a room and press arrow keys to move by 0.5 ft."
            style={{ outlineOffset: "2px" }}
          >
            <svg
              viewBox={`0 0 ${svgSpec.viewWidth} ${svgSpec.viewHeight}`}
              style={{
                width: "100%",
                height: "auto",
                background: "var(--color-bg, #F6F1E7)",
                border: "1px solid var(--color-border, #E2D9C8)",
                borderRadius: "4px",
                userSelect: "none",
              }}
              onPointerMove={onRoomPointerMove}
              onPointerUp={onRoomPointerUp}
              onPointerLeave={onRoomPointerUp}
            >
              <defs>
                <pattern
                  id="plan-issue-hatch"
                  width="6"
                  height="6"
                  patternUnits="userSpaceOnUse"
                  patternTransform="rotate(45)"
                >
                  <line x1="0" y1="0" x2="0" y2="6" stroke="#C4622D" strokeWidth="1.6" strokeOpacity="0.6" />
                </pattern>
              </defs>

              {/* Road strip */}
              <rect
                x={svgSpec.roadRect.x}
                y={svgSpec.roadRect.y}
                width={svgSpec.roadRect.w}
                height={svgSpec.roadRect.h}
                fill="#6B6358"
                opacity="0.24"
                stroke="#6B6358"
                visibility={result.traced_polygon ? "hidden" : "visible"}
              />
              <text
                x={svgSpec.roadRect.x + svgSpec.roadRect.w / 2}
                y={svgSpec.roadRect.y + svgSpec.roadRect.h / 2 + 4}
                textAnchor="middle"
                fontSize="10.5"
                fill="#26221C"
                fontWeight="600"
              >
                {result.traced_polygon ? "Road side shown on traced plot" : `ROAD (${result.road_width_ft} ft · ${svgSpec.roadSide})`}
              </text>

              {/* Plot boundary + dimensions */}
              <rect
                x={svgSpec.plotRect.x}
                y={svgSpec.plotRect.y}
                width={svgSpec.plotRect.w}
                height={svgSpec.plotRect.h}
                fill="#FFFFFF"
                stroke="#26221C"
                strokeWidth="1.5"
                visibility={result.traced_polygon ? "hidden" : "visible"}
              />
              {result.traced_polygon && <polygon points={result.traced_polygon.map(p => `${br.x + p.x * scaleX},${br.y + p.y * scaleY}`).join(" ")} fill="#e6eedc" stroke="#244d39" strokeWidth="2" />}
              <text
                x={svgSpec.plotRect.x + svgSpec.plotRect.w / 2}
                y={svgSpec.plotRect.y - 8}
                textAnchor="middle"
                fontSize="10"
                fill="#26221C"
              >
                Width: {result.plot_width_ft} ft
              </text>
              <text
                x={12}
                y={svgSpec.plotRect.y + svgSpec.plotRect.h / 2}
                textAnchor="middle"
                fontSize="10"
                fill="#26221C"
                transform={`rotate(-90 12 ${svgSpec.plotRect.y + svgSpec.plotRect.h / 2})`}
              >
                Depth: {result.plot_depth_ft} ft
              </text>

              {/* Buildable rectangle + (0,0) origin marker */}
              <rect
                x={br.x}
                y={br.y}
                width={br.w}
                height={br.h}
                fill="#1F6F54"
                fillOpacity="0.06"
                stroke="#1F6F54"
                strokeDasharray="4 3"
                visibility={result.traced_polygon ? "hidden" : "visible"}
              />
              <circle cx={br.x} cy={br.y} r="3" fill="#26221C" />
              <text x={br.x + 5} y={br.y - 4} fontSize="8.5" fill="#26221C" fontWeight="600">
                (0,0) X → · Y ↓
              </text>

              {floorRooms.map((rm, idx) => {
                const rx = br.x + rm.x * scaleX;
                const ry = br.y + rm.y * scaleY;
                const rw = rm.width * scaleX;
                const rh = rm.depth * scaleY;
                const isSel = rm.id === selectedRoomId;
                const fullText = `${rm.name} (${rm.width}×${rm.depth})`;
                const useNum = shouldUseKeyNumberLabel(rw, rh, fullText);
                const strokeColor = isSel ? "#26221C" : rm.hasIssue ? "#C4622D" : "#1F6F54";
                return (
                  <g
                    key={rm.id}
                    onPointerDown={(e) => onRoomPointerDown(e, rm)}
                    style={{ cursor: "grab" }}
                  >
                    <rect
                      x={rx}
                      y={ry}
                      width={rw}
                      height={rh}
                      fill={rm.hasIssue ? "url(#plan-issue-hatch)" : "#1F6F54"}
                      fillOpacity={rm.hasIssue ? 1 : isSel ? 0.34 : 0.18}
                      stroke={strokeColor}
                      strokeWidth={isSel ? 2.6 : 1.5}
                      strokeDasharray={rm.hasIssue && !isSel ? "4 2" : undefined}
                    />
                    {stairPlan?.stairs.find(stair=>stair.id===rm.id)?.steps.map((step,i)=>{
                      const origin=stairPlan.rectangles[idx];
                      const x=rx+(step.x-origin.x)*scaleX/METRES_PER_FOOT;
                      const y=ry+(step.z-origin.z)*scaleY/METRES_PER_FOOT;
                      return <rect key={i} x={x} y={y} width={step.w*scaleX/METRES_PER_FOOT} height={step.d*scaleY/METRES_PER_FOOT}
                        fill="var(--color-surface-alt)" stroke="var(--color-muted)" strokeWidth=".5" />;
                    })}
                    {rm.openings?.map((o,i) => {
                      const { vertical, edge, start } = wall(rm, o.side);
                      const along = start + o.position;
                      const x = br.x + (vertical ? edge : along) * scaleX;
                      const y = br.y + (vertical ? along : edge) * scaleY;
                      return <line key={i} x1={x} y1={y} x2={x + (vertical ? 0 : o.width * scaleX)}
                        y2={y + (vertical ? o.width * scaleY : 0)} strokeWidth="5"
                        stroke={o.type === "door" ? "var(--color-accent)" : "var(--color-info)"} />;
                    })}
                    <text
                      x={rx + rw / 2}
                      y={ry + rh / 2 + 4}
                      textAnchor="middle"
                      fontSize={useNum ? "10" : "9.5"}
                      fill="#26221C"
                      fontWeight="700"
                      style={{ pointerEvents: "none" }}
                    >
                      {useNum ? `${idx + 1}` : fullText}
                    </text>
                  </g>
                );
              })}
            </svg>
            <p className="muted-note" style={{ margin: "0.25rem 0 0" }}>
              Drag rooms to snap to 0.5 ft, or select a room and use arrow keys (0.5 ft steps). North not assumed.
            </p>
          </div>
        )}

        <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
          {/* Numbered room key / list */}
          {floorRooms.length === 0 ? (
            <p className="muted-note" style={{ margin: 0 }}>
              No rooms added on Floor {safeFloor} yet.
            </p>
          ) : (
            <ul style={{ listStyle: "none", padding: 0, margin: 0, display: "grid", gap: "0.4rem" }}>
              {floorRooms.map((rm, idx) => (
                <li
                  key={rm.id}
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: "0.4rem",
                    padding: "0.45rem 0.6rem",
                    border: `1.5px solid ${
                      rm.id === selectedRoomId
                        ? "#26221C"
                        : rm.hasIssue
                        ? "#C4622D"
                        : "var(--color-border, #E2D9C8)"
                    }`,
                    borderRadius: "4px",
                    background: "#FFFFFF",
                  }}
                >
                  <div style={{ fontSize: "0.85rem" }}>
                    <strong>
                      {idx + 1}. {rm.name} ({typeOfRoom(rm)})
                    </strong>{" "}
                    · {rm.width} × {rm.depth} ft ({rm.areaSqft} sq ft) at ({rm.x}, {rm.y})
                    {rm.flags.length > 0 && (
                      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.3rem", marginTop: "0.2rem" }}>
                        {rm.flags.map((f, fIdx) => (
                          <Badge key={fIdx} tone="danger">
                            {f}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </div>
                  <div style={{ display: "flex", gap: "0.3rem" }}>
                    <Button variant="secondary" size="sm" onClick={() => selectRoom(rm)}>
                      Edit
                    </Button>
                    <Button variant="quiet" size="sm" onClick={() => handleDeleteRoom(rm.id)}>
                      Delete
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}

          {/* Per-floor & total vs FSI + rough cost */}
          <div className="metric-grid" style={{ gridTemplateColumns: "1fr" }}>
            {summary.floors.map((fl) => (
              <div key={fl.floor} className="metric-card">
                <div className="metric-label">Floor {fl.floor} Room Area</div>
                <div className="metric-value side-panel-value-sm">
                  {fl.roomAreaSqft.toLocaleString("en-IN")} sq ft
                </div>
                <div className="muted-note">
                  Footprint: {fl.footprintSqft != null ? `${fl.footprintSqft.toLocaleString("en-IN")} sq ft` : "—"}
                  {fl.overFootprint ? " · Over footprint" : ""}
                </div>
              </div>
            ))}

            <div className="metric-card">
              <div className="metric-label">Total Built-Up Area vs FSI Limit</div>
              <div className="metric-value side-panel-value-sm">
                {summary.totalAreaSqft.toLocaleString("en-IN")} sq ft
                {summary.fsiLimitSqft != null
                  ? ` / ${summary.fsiLimitSqft.toLocaleString("en-IN")} sq ft`
                  : ""}
              </div>
              <div style={{ marginTop: "0.2rem" }}>
                <Badge tone={summary.overFsi ? "danger" : "success"}>{summary.fsiStatusText}</Badge>
              </div>
            </div>

            <div className="metric-card">
              <div className="metric-label">Rough Cost (rough estimate from your rate)</div>
              <div style={{ marginTop: "0.25rem", marginBottom: "0.25rem" }}>
                <TextInput
                  type="number"
                  step="any"
                  min="0"
                  aria-label="Rate per sq ft"
                  placeholder="Enter rate (₹ / sq ft)"
                  value={costRate}
                  onWheel={blurOnWheel}
                  onChange={(e) => setCostRate(e.target.value)}
                />
              </div>
              <div className="metric-value side-panel-value-sm">
                {roughCost != null ? fmtInr(roughCost) : "Enter a rate"}
              </div>
            </div>
          </div>
        </div>
      </div>
    </Card>
  );
}
