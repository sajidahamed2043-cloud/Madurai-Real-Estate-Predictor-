import React, { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { Button } from "../ui";
import { buildHouseGeometry, houseVisibility } from "./houseGeometry.js";

const ROAD_DIRECTION = {
  north: [0, 0, -1], south: [0, 0, 1], west: [-1, 0, 0], east: [1, 0, 0],
};

export default function HouseView({ result, rooms, enteredHeight, onFallback }) {
  const hostRef = useRef(null);
  const viewRef = useRef(null);
  const [hiddenFloors, setHiddenFloors] = useState([]);
  const [showRoof, setShowRoof] = useState(true);
  const [imageError, setImageError] = useState("");
  const model = useMemo(() => buildHouseGeometry(result, rooms, enteredHeight), [result, rooms, enteredHeight]);
  const visibility = useMemo(() => houseVisibility(model, hiddenFloors, showRoof), [model, hiddenFloors, showRoof]);

  useEffect(() => {
    const host = hostRef.current;
    const scene = new THREE.Scene();
    const camera = new THREE.OrthographicCamera();
    const geometry = new THREE.BoxGeometry();
    const materials = [];
    const lines = [];
    let renderer;
    let controls;
    let resizeObserver;
    let sun;
    let floorGroups;
    let roofGroup;
    const onContextLost = (event) => {
      event.preventDefault();
      onFallback();
    };
    const render = () => renderer.render(scene, camera);

    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "low-power" });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = THREE.PCFShadowMap;
      renderer.domElement.style.display = "block";
      renderer.domElement.setAttribute("role", "img");
      renderer.domElement.setAttribute("aria-label", "Three-dimensional room plan");
      host.appendChild(renderer.domElement);
      renderer.domElement.addEventListener("webglcontextlost", onContextLost);

      const tokens = getComputedStyle(host);
      const color = (token) => tokens.getPropertyValue(token).trim();
      scene.background = new THREE.Color(color("--color-page"));
      const material = (token) => {
        const value = new THREE.MeshStandardMaterial({ color: color(token), roughness: 0.92 });
        materials.push(value);
        return value;
      };
      const ground = material("--color-border");
      const road = material("--color-muted");
      const plaster = material("--color-surface");
      const slab = material("--color-surface-alt");
      const roof = material("--color-border-strong");
      const box = (parent, rect, base, height, finish, cast = true) => {
        const mesh = new THREE.Mesh(geometry, finish);
        mesh.scale.set(rect.w, height, rect.d);
        mesh.position.set(rect.x + rect.w / 2, base + height / 2, rect.z + rect.d / 2);
        mesh.castShadow = cast;
        mesh.receiveShadow = true;
        parent.add(mesh);
      };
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
      };
      const { width, depth, roadWidth, side, storeyHeight } = model;
      const margin = Math.max(width, depth) * 0.16;
      box(scene, { x: -margin, z: -margin, w: width + 2 * margin, d: depth + 2 * margin }, -0.16, 0.16, ground, false);
      const roadRect = {
        north: { x: 0, z: -roadWidth, w: width, d: roadWidth },
        south: { x: 0, z: depth, w: width, d: roadWidth },
        west: { x: -roadWidth, z: 0, w: roadWidth, d: depth },
        east: { x: width, z: 0, w: roadWidth, d: depth },
      }[side];
      box(scene, roadRect, -0.12, 0.125, road, false);
      outline({ x: 0, z: 0, w: width, d: depth }, "--color-text");
      outline(model.envelope, "--color-primary", true);

      const slabHeight = Math.min(0.2, storeyHeight * 0.12);
      floorGroups = model.storeys.map(({ base, slab: footprint, walls }) => {
        const group = new THREE.Group();
        footprint.forEach((rect) => box(group, rect, base, slabHeight, slab));
        walls.forEach((rect) => box(group, rect, base + slabHeight, storeyHeight - slabHeight, plaster));
        scene.add(group);
        return group;
      });
      roofGroup = new THREE.Group();
      if (model.roof) {
        const { base, slab: footprint, parapet } = model.roof;
        footprint.forEach((rect) => box(roofGroup, rect, base, slabHeight, roof));
        parapet.forEach((rect) => box(roofGroup, rect, base + slabHeight, Math.min(0.65, storeyHeight * 0.3), plaster));
        scene.add(roofGroup);
      }

      const bounds = new THREE.Box3().setFromObject(scene);
      const center = bounds.getCenter(new THREE.Vector3());
      const span = Math.max(1, bounds.getSize(new THREE.Vector3()).length());
      scene.add(new THREE.HemisphereLight(0xfff9ee, 0xc0b39e, 1.7));
      sun = new THREE.DirectionalLight(0xfff5e2, 2.25);
      sun.position.copy(center).add(new THREE.Vector3(-span / 2, span, span / 2));
      sun.target.position.copy(center);
      sun.castShadow = true;
      sun.shadow.mapSize.set(1024, 1024);
      Object.assign(sun.shadow.camera, { left: -span, right: span, top: span, bottom: -span, far: span * 4 });
      sun.shadow.camera.updateProjectionMatrix();
      sun.shadow.normalBias = 0.025;
      sun.shadow.radius = 3;
      scene.add(sun, sun.target);

      controls = new OrbitControls(camera, renderer.domElement);
      controls.minZoom = 0.35;
      controls.maxZoom = 8;
      camera.near = 0.01;
      camera.far = span * 10;
      const front = new THREE.Vector3(...ROAD_DIRECTION[side]);
      const preset = (name) => {
        const direction = front.clone();
        if (name === "Corner") direction.add(new THREE.Vector3(front.z * 0.85, 0.9, -front.x * 0.85));
        if (name === "Top") direction.multiplyScalar(0.0001).setY(1);
        controls.target.copy(center);
        camera.position.copy(center).addScaledVector(direction.normalize(), span * 1.5);
        camera.zoom = 1;
        camera.updateProjectionMatrix();
        controls.update();
        render();
      };
      const resize = () => {
        const width = Math.max(host.clientWidth, 1);
        const height = Math.max(host.clientHeight, 1);
        const aspect = width / height;
        const half = span * 0.54 / Math.min(1, aspect);
        Object.assign(camera, { left: -half * aspect, right: half * aspect, top: half, bottom: -half });
        camera.updateProjectionMatrix();
        renderer.setSize(width, height);
        render();
      };
      resize();
      preset("Corner");
      controls.saveState();
      controls.addEventListener("change", render);
      resizeObserver = new ResizeObserver(resize);
      resizeObserver.observe(host);
      viewRef.current = {
        preset,
        reset: () => controls.reset(),
        visibility: (visible) => {
          floorGroups.forEach((group, index) => { group.visible = visible.floors[index]; });
          roofGroup.visible = visible.roof;
          render();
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
      controls?.removeEventListener("change", render);
      controls?.dispose();
      geometry.dispose();
      lines.forEach((line) => line.dispose());
      materials.forEach((value) => value.dispose());
      sun?.shadow.dispose();
      renderer?.domElement.removeEventListener("webglcontextlost", onContextLost);
      renderer?.dispose();
      renderer?.forceContextLoss();
      renderer?.domElement.remove();
    };
  }, [model, onFallback]);

  useEffect(() => { viewRef.current?.visibility(visibility); }, [visibility]);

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
    <section aria-label="3D house">
      <p role="note">Visual model for layout only. Not a structural or construction drawing.</p>
      <p>Solid line: plot boundary. Dashed green line: setbacks. Grey strip: road.</p>
      {!hasRooms && <p role="status">Add rooms in the 2D plan to see the house.</p>}
      {issues.length > 0 && (
        <ul className="warning-callout" aria-label="Room layout issues">
          {issues.map((room) => <li key={room.id}>Floor {room.floor}, {room.name}: {room.flags.join(". ")}.</li>)}
        </ul>
      )}
      <div role="group" aria-label="Camera and visibility" style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem", marginBottom: "0.75rem" }}>
        {["Corner", "Front", "Top"].map((name) => (
          <Button key={name} size="sm" variant="secondary" onClick={() => viewRef.current?.preset(name)}>{name}</Button>
        ))}
        <Button size="sm" variant="secondary" onClick={() => viewRef.current?.reset()}>Reset</Button>
        {model.storeys.map(({ floor, slab }) => (
          <Button key={floor} size="sm" variant="secondary" disabled={!slab.length}
            aria-pressed={!hiddenFloors.includes(floor)}
            onClick={() => setHiddenFloors((previous) => previous.includes(floor)
              ? previous.filter((item) => item !== floor) : [...previous, floor])}>Floor {floor}</Button>
        ))}
        <Button size="sm" variant="secondary" disabled={!hasRooms} aria-pressed={visibility.roof}
          onClick={() => setShowRoof((previous) => !previous)}>Roof</Button>
        <Button size="sm" variant="secondary" onClick={saveImage}>Save image</Button>
      </div>
      {imageError && <p role="alert">{imageError}</p>}
      <div ref={hostRef} style={{ width: "100%", height: "clamp(310px, 62vw, 600px)", overflow: "hidden" }} />
    </section>
  );
}
