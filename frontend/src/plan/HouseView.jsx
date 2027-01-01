import { walkRooms, walkStep } from "./walk.js";
import { sunDirection } from "./sun.js";
import React, { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { Button } from "../ui";
import { buildHouseGeometry, houseVisibility } from "./houseGeometry.js";

import { populate } from "./houseScene";
import { fit } from "./houseCamera";

export default function HouseView({ latitude, result, rooms, enteredHeight, onFallback }) {
  const [walk, setWalk] = useState(null);
  const [wallFinish, setWallFinish] = useState("cream");
  const [roofFinish, setRoofFinish] = useState("clay");
  const [bearing, setBearing] = useState("");
  const [day, setDay] = useState(81);
  const [minutes, setMinutes] = useState(540);
  const direction = useMemo(() => sunDirection(latitude, day, minutes, bearing), [latitude, day, minutes, bearing]);
  const date = new Date(Date.UTC(2025, 0, day)).toLocaleDateString("en-IN", { day:"numeric", month:"short", timeZone:"UTC" });
  const time = [Math.floor(minutes / 60), minutes % 60].map(n => String(n).padStart(2,"0")).join(":");
  const hostRef = useRef(null);
  const viewRef = useRef(null);
  const [hiddenFloors, setHiddenFloors] = useState([]);
  const [view,setView] = useState("Corner");
  const [insideFloor,selectFloor] = useState(0);
  const [fps,setFps] = useState("");
  const [furniture,setFurniture] = useState(true);
  const [setbacks,setSetbacks] = useState(false);
  const [showRoof, setShowRoof] = useState(true);
  const [imageError, setImageError] = useState("");
  const model = useMemo(() => buildHouseGeometry(result, rooms, enteredHeight), [result, rooms, enteredHeight]);
  const walkEntries = useMemo(() => walkRooms(model.storeys), [model]);
  const visibility = useMemo(() => ({ ...houseVisibility(model, hiddenFloors, showRoof), furniture, setbacks }),
    [model, hiddenFloors, showRoof, furniture, setbacks]);

  useEffect(() => {
    const host = hostRef.current;
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera();
    const resources = [];
    const materials = [];
    const lines = [];
    let renderer;
    let controls;
    let resizeObserver;
    let sun;

    const onContextLost = (event) => {
      event.preventDefault();
      onFallback();
    };
    let pending, start=0, frames=0;
    const render = () => {
      renderer.render(scene, camera);
      if (start) frames++;
    };
    const schedule = () => {
      if (!pending) pending=requestAnimationFrame(()=>{
        // OrbitControls emits another change only while the camera is moving.
        pending=undefined;
        if (controls.enabled && controls.enableDamping) controls.update();
        render();
      });
    };

    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "low-power" });
      const stillRatio = Math.min(window.devicePixelRatio || 1, 1.5);
      renderer.setPixelRatio(stillRatio);
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.autoUpdate = false;
      renderer.shadowMap.type = THREE.PCFShadowMap;
      renderer.domElement.style.display = "block";
      renderer.domElement.setAttribute("role", "img");
      renderer.domElement.setAttribute("aria-label", "Three-dimensional room plan");
      host.appendChild(renderer.domElement);
      renderer.domElement.addEventListener("webglcontextlost", onContextLost);

      const tokens = getComputedStyle(host);
      const color = (token) => {
        const finish = token === "--house-wall" && wallFinish !== "cream" ? "--house-" + wallFinish :
          token === "--house-roof" && roofFinish !== "clay" ? "--house-" + roofFinish : token;
        return tokens.getPropertyValue(finish).trim();
      };
      scene.background = new THREE.Color(color("--house-sky"));
      const { floors, roof, site } = populate(scene,model,key=>color("--house-"+key),resources);
      const outline = ({ x, z, w, d }, token, dashed = false) => {
        const points = [[x, z], [x + w, z], [x + w, z + d], [x, z + d], [x, z]];
        const path = new THREE.BufferGeometry().setFromPoints(points.map(([a, b]) => new THREE.Vector3(a, 0.018, b)));
        const options = { color: color(token) };
        const stroke = dashed
          ? new THREE.LineDashedMaterial({ ...options, dashSize: 0.26, gapSize: 0.16 })
          : new THREE.LineBasicMaterial(options);
        const line = new THREE.Line(path, stroke);
        line.computeLineDistances();
        lines.push(path);
        materials.push(stroke);
        scene.add(line);
        return line;
      };
      const { width,depth } = model;
      if (model.tracedPolygon) {
        const vertices = [...model.tracedPolygon, model.tracedPolygon[0]].map(p => new THREE.Vector3(p.x, 0.018, p.z));
        const path = new THREE.BufferGeometry().setFromPoints(vertices);
        const stroke = new THREE.LineBasicMaterial({ color: color("--color-text") });
        lines.push(path); materials.push(stroke); scene.add(new THREE.Line(path, stroke));
        const roadA = model.tracedPolygon[model.tracedRoad];
        const roadB = model.tracedPolygon[(model.tracedRoad + 1) % model.tracedPolygon.length];
        if (roadA && roadB) {
          const roadPath = new THREE.BufferGeometry().setFromPoints([roadA, roadB].map(p => new THREE.Vector3(p.x, 0.025, p.z)));
          const roadStroke = new THREE.LineBasicMaterial({ color: color("--house-trim") });
          lines.push(roadPath); materials.push(roadStroke); scene.add(new THREE.Line(roadPath, roadStroke));
        }
      } else outline({ x: 0, z: 0, w: width, d: depth }, "--color-text");
      const setbackLine=outline(model.envelope, "--color-primary", true);
      const bounds=new THREE.Box3();
      floors.forEach(({full})=>bounds.expandByObject(full));
      if(bounds.isEmpty()) bounds.set(new THREE.Vector3(),new THREE.Vector3(width,0,depth));
      const center=bounds.getCenter(new THREE.Vector3());
      const span=Math.max(3,bounds.getSize(new THREE.Vector3()).length());

      scene.add(new THREE.HemisphereLight(0xfffaff, 0xe7d3b1, 1.85));
      sun = new THREE.DirectionalLight(0xfff2df, 2.35);
      sun.position.copy(center).add(new THREE.Vector3(-.68,1,.58).multiplyScalar(span));
      sun.target.position.copy(center);
      sun.castShadow = true;
      sun.shadow.mapSize.set(1024, 1024);
      Object.assign(sun.shadow.camera, { left: -span, right: span, top: span, bottom: -span, far: span * 4 });
      sun.shadow.camera.updateProjectionMatrix();
      sun.shadow.normalBias = 0.025;
      sun.shadow.radius = 3;
      scene.add(sun, sun.target);

      controls = new OrbitControls(camera, renderer.domElement);
      controls.minDistance=.5;
      controls.maxDistance=span*24;
      camera.near=.025;
      camera.far=span*100;
      let current;

      controls.dampingFactor = 0.38;
      controls.addEventListener("start", () => {
        start = performance.now();
        frames = 0;
        controls.enableDamping = true;
        if (stillRatio > 1) renderer.setPixelRatio(1);
      });

      controls.addEventListener("end",()=>{
        const elapsed=performance.now()-start;
        if(frames>4 && elapsed>150) setFps(Math.round(frames*1000/elapsed)+" fps during last gesture");
        start=0;
        // Consume the remaining motion immediately and stop at full resolution.
        controls.enableDamping = false;
        controls.update();
        if (stillRatio > 1) renderer.setPixelRatio(stillRatio);
        schedule();
      });
      function update(name,index,visible,refit=false) {
        controls.enabled = name !== "Walk";
        const walking = name === "Walk";
        const inside = name === "Inside" || walking;
        setbackLine.visible=visible.setbacks;
        floors.forEach(({full,cut,flights,furnishings,well},i)=>{
          full.visible=walking ? i===index : !inside && visible.floors[i];
          cut.visible=inside && !walking && i===index;
          well.visible=inside && i+1===index;
          flights.visible=full.visible || cut.visible || well.visible;
          furnishings.visible=visible.furniture && (full.visible || cut.visible);
        });
        site.visible=!inside;
        roof.visible=!inside && visible.roof;
        if (!current || visible !== current.visible || (current.name === "Inside") !== inside ||
            (inside && index !== current.index)) renderer.shadowMap.needsUpdate = true;
        if (!walking && (refit || name!==current?.name || index!==current?.index)) fit(camera,controls,model,name,index);
        current={name,index,visible};
        render();
      }
      function resize() {
        const w=Math.max(host.clientWidth,1), h=Math.max(host.clientHeight,1);
        renderer.setSize(w,h);
        camera.aspect=w/h;
        if(current) update(current.name,current.index,current.visible,true);
      }
      resize();
      controls.addEventListener("change",schedule);
      resizeObserver = new ResizeObserver(resize);
      resizeObserver.observe(host);
      viewRef.current = {
        update,
        walk(position) {
          update("Walk", position.floor, visibility);
          const y = model.storeys[position.floor].base + Math.min(1.6, model.storeyHeight * 0.7);
          camera.fov = 64;
          camera.zoom = 1;
          camera.position.set(position.x, y, position.z);
          camera.lookAt(position.x + Math.sin(position.angle), y - 0.32, position.z + Math.cos(position.angle));
          camera.updateProjectionMatrix();
          render();
        },
        light(vector) {
          const offset = vector ? new THREE.Vector3(vector.x, vector.y, vector.z) : new THREE.Vector3(-.68,1,.58);
          sun.position.copy(center).addScaledVector(offset, span);
          sun.intensity = vector ? 2.35 * Math.sqrt(Math.max(0, vector.y)) : 2.35;
          renderer.shadowMap.needsUpdate = true;
          schedule();
        },
        save: (callback) => {
          render();
          renderer.domElement.toBlob(callback, "image/png");
        },
      };
    } catch {
      onFallback();
    }

    return () => {
      viewRef.current = null;
      resizeObserver?.disconnect();
      cancelAnimationFrame(pending);
      controls?.removeEventListener("change", schedule);
      controls?.dispose();
      resources.forEach(resource=>resource.dispose());
      lines.forEach((line) => line.dispose());
      materials.forEach((value) => value.dispose());
      sun?.shadow.dispose();
      renderer?.domElement.removeEventListener("webglcontextlost", onContextLost);
      renderer?.dispose();
      renderer?.forceContextLoss();
      renderer?.domElement.remove();
    };
  }, [model, onFallback, wallFinish, roofFinish]);

  useEffect(() => {
    if (walk) viewRef.current?.walk(walk);
    else viewRef.current?.update(view,insideFloor,visibility,true);
  }, [walk, view, insideFloor, visibility, wallFinish, roofFinish]);

  const inside=view==="Inside";
  useEffect(() => { viewRef.current?.light(direction); }, [direction, model, onFallback]);

  function move(action) {
    setWalk(previous => previous ? walkStep(model.storeys[previous.floor], previous, action) : null);
  }

  function walkKey(event) {
    const actions = { ArrowUp:"forward", ArrowDown:"back", ArrowLeft:"left", ArrowRight:"right" };
    if (event.key === "Escape") {
      preset("Corner");
      return;
    }
    if (!actions[event.key] || event.target.matches("select, input")) return;
    event.preventDefault();
    move(actions[event.key]);
  }

  function preset(name) {
    setWalk(null);
    const index=Math.max(0,model.storeys.findIndex(f=>f.slab.length));
    setView(name);
    if (name==="Corner" || name==="Front") setSetbacks(false);
    selectFloor(index);
    viewRef.current?.update(name,index,visibility,true);
  }

  function saveImage() {
    setImageError("");
    viewRef.current?.save((blob) => {
      if (!blob) {
        setImageError("Could not save the current view.");
        return;
      }
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "madurai-house.png";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
  }

  const issues = model.storeys.flatMap(({ issues }) => issues);
  const hasRooms = Boolean(model.roof);
  return (
    <section aria-label="3D house" onKeyDown={walk ? walkKey : undefined}>
      <p role="note">Visual model for layout only. Not a structural or construction drawing.</p>
      {model.invalid && <p role="alert">{model.invalid} Invalid openings are omitted.</p>}
      {hasRooms && !model.storeys.some(f=>f.openings.length) && <p>Add doors and windows in the 2D plan to see them here.</p>}
      {!hasRooms && <p role="status">Add rooms in the 2D plan to see the house.</p>}
      {issues.length > 0 && (
        <ul className="warning-callout" aria-label="Room layout issues">
          {issues.map((room) => <li key={room.id}>Floor {room.floor}, {room.name}: {room.flags.join(". ")}.</li>)}
        </ul>
      )}
      <div className="house-tools">
        <div className="house-row" role="group" aria-label="Camera">
          <strong>View</strong>
          {["Corner","Front","Top","Inside"].map(name=>
            <Button key={name} size="sm" aria-pressed={view===name} onClick={()=>preset(name)}>{name}</Button>)}
          <Button size="sm" onClick={()=>preset("Corner")}>Reset</Button>
          <Button size="sm" disabled={!walkEntries.length} aria-pressed={Boolean(walk)} onClick={() => setWalk(walkEntries[0])}>Walk through</Button>
          {walk && <Button size="sm" onClick={() => preset("Corner")}>Exit walk-through</Button>}
        </div>
        <div className="house-row" role="group" aria-label="Visibility">
          <strong>{inside ? "Inspect" : "Show"}</strong>
          {model.storeys.map(({floor,slab},i)=>
            <Button key={floor} size="sm" disabled={!slab.length}
              aria-pressed={!!slab.length && (inside ? insideFloor===i : visibility.floors[i])}
              onClick={()=>inside ? selectFloor(i) : setHiddenFloors(prev=>prev.includes(floor)
                ? prev.filter(item=>item!==floor) : [...prev,floor])}>Floor {floor}</Button>)}
          <Button size="sm" disabled={!hasRooms || inside} aria-pressed={!inside && visibility.roof}
            onClick={()=>setShowRoof(prev=>!prev)}>Roof</Button>
          <Button size="sm" aria-pressed={furniture} onClick={()=>setFurniture(v=>!v)}>Furniture</Button>
          {!result.traced_polygon && <Button size="sm" aria-pressed={setbacks} onClick={()=>setSetbacks(v=>!v)}>Setbacks</Button>}
          <Button size="sm" onClick={saveImage}>Save image</Button>
        </div>
      </div>
      <div className="house-row">
        <label>Wall colour <select value={wallFinish} onChange={e => setWallFinish(e.target.value)}>
          <option value="cream">Cream</option><option value="paving">Sand</option><option value="ground">Sage</option>
        </select></label>
        <label>Roof finish <select value={roofFinish} onChange={e => setRoofFinish(e.target.value)}>
          <option value="clay">Clay</option><option value="stone">Stone</option><option value="trim">Forest</option>
        </select></label>
      </div>
      {walk && <div className="house-row" tabIndex={0} role="group" aria-label="Walk controls">
        <label>Room<select value={walkEntries.findIndex(entry => entry.name === walk.name && entry.floor === walk.floor)}
          onChange={e => setWalk(walkEntries[Number(e.target.value)])}>
          {walkEntries.map(({ floor, name }, index) => <option key={index} value={index}>{floor + 1} · {name}</option>)}
        </select></label>
        <p>Use arrow keys to move and turn. Press Escape to exit.</p>
        <Button onClick={() => move("forward")}>Step forward</Button>
        <Button onClick={() => move("back")}>Step back</Button>
        <Button onClick={() => move("left")}>Turn left</Button>
        <Button onClick={() => move("right")}>Turn right</Button>
      </div>}
      {imageError && <p role="alert">{imageError}</p>}
      <div className="sun-controls" role="group" aria-label="Sun path">
        <label>North (° clockwise from plan top)
          <input type="number" min="0" max="359.99" step="any" value={bearing}
            placeholder="Set north" onChange={e => setBearing(e.target.value)} />
        </label>
        <label>Sun date · {date}
          <input type="range" min="1" max="365" value={day} aria-valuetext={date}
            disabled={!direction} onChange={e => setDay(+e.target.value)} />
        </label>
        <label>Solar time · {time}
          <input type="range" min="0" max="1430" step="10" value={minutes} aria-valuetext={time}
            disabled={!direction} onChange={e => setMinutes(+e.target.value)} />
        </label>
        <small>Sun path · Approximate visual aid. Local solar time differs from clock time.{" "}
          {!Number.isFinite(latitude) ? "City latitude unavailable." : !direction ? "Illustrative lighting. Set north from 0 to under 360°." :
            direction.y <= 0 ? "Sun below horizon. Ambient light only." : "Sun altitude " + Math.round(Math.asin(direction.y)*180/Math.PI) + "°"}
        </small>
      </div>
      <div ref={hostRef} className="house-host" />
      {inside && <div className="house-key" aria-label="Room sizes">
        {model.storeys[insideFloor]?.floorRooms.map(room=>
          <span key={room.id}><strong>{room.name}</strong> {room.width} by {room.depth} ft</span>)}
      </div>}
      <small>{fps}</small>
      <p className="muted-note">{setbacks && "Dashed lines show setbacks. "}Furniture, planting and exterior details are illustrative and excluded from area and cost.</p>
    </section>
  );
}
