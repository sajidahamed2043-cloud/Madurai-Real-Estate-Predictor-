import React, { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { formatInr } from "../valuate/formatters";
import {
  PRICE_3D_FALLBACK_MESSAGES,
  buildColumnSpecs,
  checkWebGLSupport,
  computeScaleBarKm,
} from "./price3dLogic";

const DEFAULT_CAMERA = { theta: 0.65, phi: 0.92, radius: 18.5 };

function makeLabelTexture(text, bgColor = "#FFFFFF", fgColor = "#26221C") {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 96;
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  ctx.fillStyle = bgColor;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.strokeStyle = "#E2D9C8";
  ctx.lineWidth = 4;
  ctx.strokeRect(2, 2, canvas.width - 4, canvas.height - 4);
  ctx.fillStyle = fgColor;
  ctx.font = "bold 44px system-ui, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, canvas.width / 2, canvas.height / 2);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

/**
 * Lazy-loaded Three.js 3D price columns view for Explore.
 * Flat forest-and-sand palette, render-on-change only, DPR capped at 1.5, full dispose on unmount.
 */
export default function PriceColumns3D({
  localities = [],
  bands = [],
  selectedLocality = null,
  onSelectLocality = null,
  onFallback = null,
}) {
  const hostRef = useRef(null);
  const [hovered, setHovered] = useState(null);
  const stateRef = useRef({
    cameraState: { ...DEFAULT_CAMERA },
    renderer: null,
    scene: null,
    camera: null,
    meshes: [],
    outline: null,
    renderOnce: () => {},
  });

  const spec = useMemo(
    () => buildColumnSpecs(localities, bands),
    [localities, bands]
  );

  // Sync Three.js scene lifecycle
  useEffect(() => {
    const host = hostRef.current;
    if (!host) return undefined;

    const webgl = checkWebGLSupport();
    if (!webgl.ok) {
      if (onFallback) onFallback(webgl.message);
      return undefined;
    }

    const width = Math.max(host.clientWidth || 640, 260);
    const height = Math.max(host.clientHeight || 420, 280);

    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "low-power" });
    } catch {
      if (onFallback) onFallback(PRICE_3D_FALLBACK_MESSAGES.no_webgl);
      return undefined;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
    renderer.setSize(width, height);
    renderer.setClearColor(0xf6f1e7, 1); // --color-bg (#F6F1E7)
    renderer.domElement.style.display = "block";
    renderer.domElement.style.width = "100%";
    renderer.domElement.style.height = "100%";
    renderer.domElement.setAttribute("role", "img");
    renderer.domElement.setAttribute(
      "aria-label",
      "3D price columns of Madurai localities scaled from zero"
    );
    host.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(42, width / height, 0.2, 200);

    // Subtle flat lighting (no glows/bloom/gradients)
    const ambient = new THREE.AmbientLight(0xffffff, 0.78);
    const dir = new THREE.DirectionalLight(0xffffff, 0.45);
    dir.position.set(12, 22, 10);
    scene.add(ambient, dir);

    const disposables = { geometries: [], materials: [], textures: [] };

    // Ground plane + crisp hairline grid
    const planeSize = Math.max(spec.spanXKm + 3.5, spec.spanZKm + 3.5, 10);
    const groundGeo = new THREE.PlaneGeometry(planeSize, planeSize);
    const groundMat = new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide });
    const ground = new THREE.Mesh(groundGeo, groundMat);
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = -0.01;
    scene.add(ground);
    disposables.geometries.push(groundGeo);
    disposables.materials.push(groundMat);

    const grid = new THREE.GridHelper(planeSize, Math.round(planeSize), 0xe2d9c8, 0xede6d8);
    grid.position.y = 0;
    scene.add(grid);
    if (grid.geometry) disposables.geometries.push(grid.geometry);
    if (Array.isArray(grid.material)) {
      disposables.materials.push(...grid.material);
    } else if (grid.material) {
      disposables.materials.push(grid.material);
    }

    // North marker ("N" at -Z edge)
    const northTex = makeLabelTexture("N ↑", "#FFFFFF", "#1F6F54");
    if (northTex) {
      const northMat = new THREE.SpriteMaterial({ map: northTex });
      const northSprite = new THREE.Sprite(northMat);
      northSprite.position.set(0, 0.65, -(planeSize / 2) + 0.5);
      northSprite.scale.set(1.8, 0.68, 1);
      scene.add(northSprite);
      disposables.textures.push(northTex);
      disposables.materials.push(northMat);
    }

    // Scale bar on south edge (+Z)
    const scaleKm = computeScaleBarKm(planeSize);
    const barGeo = new THREE.BoxGeometry(scaleKm, 0.04, 0.14);
    const barMat = new THREE.MeshBasicMaterial({ color: 0x26221c });
    const barMesh = new THREE.Mesh(barGeo, barMat);
    barMesh.position.set(-(planeSize / 2) + 1.0 + scaleKm / 2, 0.02, planeSize / 2 - 0.55);
    scene.add(barMesh);
    disposables.geometries.push(barGeo);
    disposables.materials.push(barMat);

    const scaleTex = makeLabelTexture(`${scaleKm} km`, "#F6F1E7", "#26221C");
    if (scaleTex) {
      const scaleMat = new THREE.SpriteMaterial({ map: scaleTex });
      const scaleSprite = new THREE.Sprite(scaleMat);
      scaleSprite.position.set(barMesh.position.x, 0.42, barMesh.position.z);
      scaleSprite.scale.set(1.8, 0.65, 1);
      scene.add(scaleSprite);
      disposables.textures.push(scaleTex);
      disposables.materials.push(scaleMat);
    }

    // Locality columns (strictly from Y=0)
    const meshes = [];
    for (const col of spec.columns) {
      const h = Math.max(col.height, 0.06); // thin plate only if price is 0 so still clickable
      const w = col.halfWidth * 2;
      const geo = new THREE.BoxGeometry(w, h, w);
      const mat = new THREE.MeshLambertMaterial({ color: new THREE.Color(col.color) });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(col.x, h / 2, col.z);
      mesh.userData = { column: col, width: w, height: h };
      scene.add(mesh);
      meshes.push(mesh);
      disposables.geometries.push(geo);
      disposables.materials.push(mat);
    }

    // Selection highlight outline (re-positioned when selectedLocality changes)
    const outlineMat = new THREE.LineBasicMaterial({ color: 0x26221c });
    disposables.materials.push(outlineMat);

    function updateCamera() {
      const { theta, phi, radius } = stateRef.current.cameraState;
      const sinPhi = Math.sin(phi);
      camera.position.set(
        radius * sinPhi * Math.sin(theta),
        radius * Math.cos(phi),
        radius * sinPhi * Math.cos(theta)
      );
      camera.lookAt(0, 1.4, 0);
    }

    function renderOnce() {
      updateCamera();
      renderer.render(scene, camera);
    }

    stateRef.current = {
      ...stateRef.current,
      renderer,
      scene,
      camera,
      meshes,
      outlineMat,
      disposables,
      renderOnce,
    };

    renderOnce();

    // Pointer orbit + raycast hover/click
    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let dragging = false;
    let moved = false;
    let lastX = 0;
    let lastY = 0;

    function hitTest(clientX, clientY) {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(meshes, false);
      return hits.length > 0 ? hits[0].object.userData.column : null;
    }

    function onPointerDown(e) {
      dragging = true;
      moved = false;
      lastX = e.clientX;
      lastY = e.clientY;
    }

    function onPointerMove(e) {
      if (dragging) {
        const dx = e.clientX - lastX;
        const dy = e.clientY - lastY;
        if (Math.abs(dx) > 2 || Math.abs(dy) > 2) moved = true;
        lastX = e.clientX;
        lastY = e.clientY;
        const cs = stateRef.current.cameraState;
        cs.theta -= dx * 0.008;
        cs.phi = Math.max(0.28, Math.min(1.42, cs.phi - dy * 0.007));
        renderOnce();
        return;
      }
      const hit = hitTest(e.clientX, e.clientY);
      if (hit) {
        const rect = host.getBoundingClientRect();
        setHovered({
          name: hit.name,
          price: hit.price,
          x: Math.min(Math.max(e.clientX - rect.left + 12, 8), rect.width - 170),
          y: Math.max(e.clientY - rect.top - 42, 8),
        });
        renderer.domElement.style.cursor = "pointer";
      } else {
        setHovered(null);
        renderer.domElement.style.cursor = "grab";
      }
    }

    function onPointerUp(e) {
      if (dragging && !moved) {
        const hit = hitTest(e.clientX, e.clientY);
        if (hit && onSelectLocality) {
          onSelectLocality(hit.locality);
        }
      }
      dragging = false;
    }

    function onPointerLeave() {
      dragging = false;
      setHovered(null);
    }

    function onWheel(e) {
      e.preventDefault();
      const cs = stateRef.current.cameraState;
      cs.radius = Math.max(6, Math.min(34, cs.radius + e.deltaY * 0.015));
      renderOnce();
    }

    function onContextLost(e) {
      e.preventDefault();
      if (onFallback) onFallback(PRICE_3D_FALLBACK_MESSAGES.context_lost);
    }

    function onResize() {
      if (!host) return;
      const w = Math.max(host.clientWidth || 640, 260);
      const h = Math.max(host.clientHeight || 420, 280);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
      renderOnce();
    }

    const dom = renderer.domElement;
    dom.addEventListener("pointerdown", onPointerDown);
    dom.addEventListener("pointermove", onPointerMove);
    dom.addEventListener("pointerup", onPointerUp);
    dom.addEventListener("pointerleave", onPointerLeave);
    dom.addEventListener("wheel", onWheel, { passive: false });
    dom.addEventListener("webglcontextlost", onContextLost, false);
    window.addEventListener("resize", onResize);

    return () => {
      dom.removeEventListener("pointerdown", onPointerDown);
      dom.removeEventListener("pointermove", onPointerMove);
      dom.removeEventListener("pointerup", onPointerUp);
      dom.removeEventListener("pointerleave", onPointerLeave);
      dom.removeEventListener("wheel", onWheel);
      dom.removeEventListener("webglcontextlost", onContextLost);
      window.removeEventListener("resize", onResize);

      if (stateRef.current.outline) {
        scene.remove(stateRef.current.outline);
        stateRef.current.outline.geometry?.dispose?.();
        stateRef.current.outline = null;
      }
      disposables.geometries.forEach((g) => g.dispose?.());
      disposables.materials.forEach((m) => m.dispose?.());
      disposables.textures.forEach((t) => t.dispose?.());
      renderer.dispose();
      if (dom.parentNode === host) {
        host.removeChild(dom);
      }
    };
  }, [spec, onSelectLocality, onFallback]);

  // Update dark highlight outline whenever selectedLocality changes
  useEffect(() => {
    const st = stateRef.current;
    if (!st.scene || !st.outlineMat) return;
    if (st.outline) {
      st.scene.remove(st.outline);
      st.outline.geometry?.dispose?.();
      st.outline = null;
    }
    if (selectedLocality?.locality_id != null) {
      const target = st.meshes.find(
        (m) => m.userData.column?.localityId === selectedLocality.locality_id
      );
      if (target) {
        const edgesGeo = new THREE.EdgesGeometry(target.geometry);
        const line = new THREE.LineSegments(edgesGeo, st.outlineMat);
        line.position.copy(target.position);
        line.scale.set(1.04, 1.01, 1.04);
        st.scene.add(line);
        st.outline = line;
      }
    }
    st.renderOnce();
  }, [selectedLocality, spec]);

  function handleResetView() {
    stateRef.current.cameraState = { ...DEFAULT_CAMERA };
    stateRef.current.renderOnce();
  }

  return (
    <div style={{ position: "relative", width: "100%", height: "420px", background: "#F6F1E7" }}>
      <div ref={hostRef} style={{ width: "100%", height: "100%" }} />

      <button
        type="button"
        onClick={handleResetView}
        style={{
          position: "absolute",
          top: "10px",
          right: "10px",
          padding: "4px 10px",
          fontSize: "0.8rem",
          background: "#FFFFFF",
          color: "#26221C",
          border: "1px solid #E2D9C8",
          borderRadius: "4px",
          cursor: "pointer",
        }}
      >
        Reset view
      </button>

      {hovered && (
        <div
          role="tooltip"
          style={{
            position: "absolute",
            left: `${hovered.x}px`,
            top: `${hovered.y}px`,
            pointerEvents: "none",
            padding: "4px 8px",
            background: "#FFFFFF",
            color: "#26221C",
            border: "1px solid #26221C",
            borderRadius: "4px",
            fontSize: "0.8rem",
            fontVariantNumeric: "tabular-nums",
          }}
        >
          <strong>{hovered.name}</strong>
          <div>{hovered.price > 0 ? `${formatInr(hovered.price)} / sq ft` : "Unavailable"}</div>
        </div>
      )}
    </div>
  );
}
