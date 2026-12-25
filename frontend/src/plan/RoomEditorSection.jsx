import React, { useMemo, useRef, useState } from "react";
import { Badge, Button, Card, Field, TextInput } from "../ui";
import {
  BUILT_UP_DEFINITION,
  GRID_SNAP_FT,
  buildExportSvgString,
  estimateRoughCost,
  evaluateFloorRooms,
  parseAndValidatePlanJson,
  serializePlanJson,
  snapToGrid,
  summarizePlanAreas,
} from "./roomEditorLogic";

const EMPTY_ROOM_FORM = { name: "", width: "", depth: "", x: "0", y: "0" };

function fmtInr(value) {
  return `₹${Number(value).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
}

export default function RoomEditorSection({
  form,
  result,
  svgSpec,
  rooms,
  setRooms,
  costRate,
  setCostRate,
  onLoadPlanForm,
}) {
  const floorCount = Math.max(1, Number(result?.floors || 1));
  const [activeFloor, setActiveFloor] = useState(1);
  const [selectedRoomId, setSelectedRoomId] = useState(null);
  const [roomForm, setRoomForm] = useState({ ...EMPTY_ROOM_FORM });
  const [formError, setFormError] = useState("");
  const [ioMessage, setIoMessage] = useState("");
  const [ioError, setIoError] = useState("");
  const dragRef = useRef(null);
  const fileInputRef = useRef(null);

  const safeFloor = Math.min(activeFloor, floorCount);
  const buildableW = Number(result?.buildable_width_ft || 0);
  const buildableD = Number(result?.buildable_depth_ft || 0);

  const floorRooms = useMemo(
    () => evaluateFloorRooms(rooms, safeFloor, buildableW, buildableD),
    [rooms, safeFloor, buildableW, buildableD]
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

  function selectRoom(rm) {
    setSelectedRoomId(rm.id);
    setRoomForm({
      name: rm.name,
      width: String(rm.width),
      depth: String(rm.depth),
      x: String(rm.x),
      y: String(rm.y),
    });
    setFormError("");
  }

  function handleSaveRoom(e) {
    e.preventDefault();
    const name = roomForm.name.trim();
    const width = Number(roomForm.width);
    const depth = Number(roomForm.depth);
    const x = snapToGrid(Number(roomForm.x));
    const y = snapToGrid(Number(roomForm.y));
    if (!name) {
      setFormError("Enter a room name.");
      return;
    }
    if (!Number.isFinite(width) || width <= 0 || !Number.isFinite(depth) || depth <= 0) {
      setFormError("Enter positive width and depth in feet.");
      return;
    }
    setFormError("");
    if (selectedRoomId && rooms.some((r) => r.id === selectedRoomId)) {
      setRooms((prev) =>
        prev.map((r) =>
          r.id === selectedRoomId ? { ...r, name, width, depth, x, y } : r
        )
      );
    } else {
      const id = `rm_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
      setRooms((prev) => [...prev, { id, name, floor: safeFloor, width, depth, x, y }]);
      setSelectedRoomId(null);
      setRoomForm({ ...EMPTY_ROOM_FORM });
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
    const svgStr = buildExportSvgString(svgSpec, result, floorRooms, safeFloor);
    downloadFile(`plan-floor-${safeFloor}.svg`, svgStr, "image/svg+xml");
    setIoError("");
    setIoMessage(`Exported floor ${safeFloor} SVG drawing.`);
  }

  function handleSaveJson() {
    const raw = serializePlanJson({ form, rooms, costRate });
    downloadFile("madurai-plan.json", raw, "application/json");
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

  return (
    <Card
      title="Room Editor, Area Summary & Rough Cost"
      subtitle={BUILT_UP_DEFINITION}
      actions={
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
          <Button variant="secondary" size="sm" onClick={handleExportSvg}>
            Download SVG
          </Button>
          <Button variant="secondary" size="sm" onClick={handleSaveJson}>
            Save JSON
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => fileInputRef.current?.click()}
          >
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

      {/* Floor tabs */}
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
            }}
          >
            Floor {f}
          </Button>
        ))}
      </div>

      {/* Add / Edit room strictly by form */}
      <form
        onSubmit={handleSaveRoom}
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))",
          gap: "0.5rem",
          alignItems: "end",
          marginBottom: "0.75rem",
        }}
      >
        <Field label="Room name">
          <TextInput
            placeholder="e.g. Hall"
            value={roomForm.name}
            onChange={(e) => setRoomForm((rf) => ({ ...rf, name: e.target.value }))}
          />
        </Field>
        <Field label="Width (ft)">
          <TextInput
            type="number"
            step="0.5"
            min="0.5"
            value={roomForm.width}
            onChange={(e) => setRoomForm((rf) => ({ ...rf, width: e.target.value }))}
          />
        </Field>
        <Field label="Depth (ft)">
          <TextInput
            type="number"
            step="0.5"
            min="0.5"
            value={roomForm.depth}
            onChange={(e) => setRoomForm((rf) => ({ ...rf, depth: e.target.value }))}
          />
        </Field>
        <Field label="X offset (ft)">
          <TextInput
            type="number"
            step="0.5"
            value={roomForm.x}
            onChange={(e) => setRoomForm((rf) => ({ ...rf, x: e.target.value }))}
          />
        </Field>
        <Field label="Y offset (ft)">
          <TextInput
            type="number"
            step="0.5"
            value={roomForm.y}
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
      {formError && (
        <div className="alert-error" role="alert" style={{ marginBottom: "0.5rem" }}>
          {formError}
        </div>
      )}

      {/* Interactive SVG canvas (drag 0.5 ft snap + arrow keys) */}
      {svgSpec && br && (
        <div
          tabIndex={0}
          onKeyDown={handleCanvasKeyDown}
          aria-label="Room layout canvas. Select a room and press arrow keys to move by 0.5 ft."
          style={{ outlineOffset: "2px", marginBottom: "0.75rem" }}
        >
          <svg
            viewBox={`0 0 ${svgSpec.viewWidth} ${svgSpec.viewHeight}`}
            style={{
              width: "100%",
              maxWidth: "560px",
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
            <rect
              x={svgSpec.plotRect.x}
              y={svgSpec.plotRect.y}
              width={svgSpec.plotRect.w}
              height={svgSpec.plotRect.h}
              fill="#FFFFFF"
              stroke="#26221C"
              strokeWidth="1.5"
            />
            <rect
              x={br.x}
              y={br.y}
              width={br.w}
              height={br.h}
              fill="#1F6F54"
              fillOpacity="0.07"
              stroke="#1F6F54"
              strokeDasharray="4 3"
            />
            {floorRooms.map((rm) => {
              const rx = br.x + rm.x * scaleX;
              const ry = br.y + rm.y * scaleY;
              const rw = rm.width * scaleX;
              const rh = rm.depth * scaleY;
              const isSel = rm.id === selectedRoomId;
              const color = rm.hasIssue ? "#C4622D" : "#1F6F54";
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
                    fill={color}
                    fillOpacity={isSel ? 0.34 : 0.2}
                    stroke={isSel ? "#26221C" : color}
                    strokeWidth={isSel ? 2.2 : 1.4}
                  />
                  <text
                    x={rx + rw / 2}
                    y={ry + rh / 2 + 4}
                    textAnchor="middle"
                    fontSize="10"
                    fill="#26221C"
                    fontWeight="600"
                    style={{ pointerEvents: "none" }}
                  >
                    {rm.name} ({rm.width}×{rm.depth})
                  </text>
                </g>
              );
            })}
          </svg>
          <p className="muted-note" style={{ margin: "0.25rem 0 0" }}>
            Drag rooms to snap to 0.5 ft, or select a room and use arrow keys (0.5 ft steps).
          </p>
        </div>
      )}

      {/* Room list with plain-word flags */}
      {floorRooms.length === 0 ? (
        <p className="muted-note">No rooms added on Floor {safeFloor} yet.</p>
      ) : (
        <ul style={{ listStyle: "none", padding: 0, margin: "0 0 0.85rem", display: "grid", gap: "0.4rem" }}>
          {floorRooms.map((rm) => (
            <li
              key={rm.id}
              style={{
                display: "flex",
                flexWrap: "wrap",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "0.5rem",
                padding: "0.45rem 0.65rem",
                border: `1px solid ${rm.hasIssue ? "#C4622D" : "var(--color-border, #E2D9C8)"}`,
                borderRadius: "4px",
                background: "#FFFFFF",
              }}
            >
              <div>
                <strong>{rm.name}</strong> · {rm.width} × {rm.depth} ft ({rm.areaSqft} sq ft) at ({rm.x}, {rm.y}) ft
                {rm.flags.length > 0 && (
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "0.3rem", marginTop: "0.2rem" }}>
                    {rm.flags.map((f, idx) => (
                      <Badge key={idx} tone="danger">
                        {f}
                      </Badge>
                    ))}
                  </div>
                )}
              </div>
              <div style={{ display: "flex", gap: "0.35rem" }}>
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

      {/* Per-floor & total summary vs FSI + rough cost */}
      <div className="metric-grid">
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
          <div className="metric-label">Total Built-Up Area</div>
          <div className="metric-value side-panel-value-sm">
            {summary.totalAreaSqft.toLocaleString("en-IN")} sq ft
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
              onChange={(e) => setCostRate(e.target.value)}
            />
          </div>
          <div className="metric-value side-panel-value-sm">
            {roughCost != null ? fmtInr(roughCost) : "Enter a rate"}
          </div>
        </div>
      </div>
    </Card>
  );
}
