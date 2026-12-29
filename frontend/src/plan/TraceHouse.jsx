import React, { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { Button } from "../ui";
import "./house.css";

export default function TraceHouse({ design, onFallback }) {
  const host = useRef(null), viewer = useRef(null);
  useEffect(() => {
    const el = host.current, resources = [], scene = new THREE.Scene();
    let renderer, controls, observer;
    try {
      const tokens = getComputedStyle(el), color = name => tokens.getPropertyValue(`--house-${name}`).trim() || "#d8cfbb";
      scene.background = new THREE.Color(color("sky"));
      const camera = new THREE.PerspectiveCamera(42, 1, 0.01, 10000);
      renderer = new THREE.WebGLRenderer({ antialias: true }); renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.5));
      renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
      renderer.domElement.setAttribute("role", "img"); renderer.domElement.setAttribute("aria-label", "Three-dimensional traced land design");
      el.appendChild(renderer.domElement);
      renderer.domElement.addEventListener("webglcontextlost", onFallback);
      const mat = name => { const m = new THREE.MeshStandardMaterial({ color: color(name), roughness: 0.85 }); resources.push(m); return m; };
      const materials = { ground: mat("ground"), wall: mat("wall"), trim: mat("trim"), floor: mat("floor"), leaf: mat("leaf"), stone: mat("stone") };
      const box = (parent, x, y, z, w, h, d, material) => { const g = new THREE.BoxGeometry(w, h, d); resources.push(g); const mesh = new THREE.Mesh(g, material); mesh.position.set(x, y, z); mesh.castShadow = true; mesh.receiveShadow = true; parent.add(mesh); };
      const ft = 0.3048, points = design.points.map(p => ({ x: p.x * ft, y: p.y * ft }));
      const shape = new THREE.Shape(); shape.moveTo(points[0].x, -points[0].y); points.slice(1).forEach(p => shape.lineTo(p.x, -p.y)); shape.closePath();
      const geometry = new THREE.ShapeGeometry(shape); resources.push(geometry); const ground = new THREE.Mesh(geometry, materials.ground); ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true; scene.add(ground);
      const lineGeometry = new THREE.BufferGeometry().setFromPoints([...points, points[0]].map(p => new THREE.Vector3(p.x, 0.025, p.y))); resources.push(lineGeometry);
      const lineMaterial = new THREE.LineBasicMaterial({ color: color("trim") }); resources.push(lineMaterial); scene.add(new THREE.Line(lineGeometry, lineMaterial));
      const roadA = points[design.road], roadB = points[(design.road + 1) % points.length];
      const roadGeometry = new THREE.BufferGeometry().setFromPoints([roadA, roadB].map(p => new THREE.Vector3(p.x, 0.045, p.y))); resources.push(roadGeometry);
      const roadMaterial = new THREE.LineBasicMaterial({ color: 0xa55c2f }); resources.push(roadMaterial); scene.add(new THREE.Line(roadGeometry, roadMaterial));
      design.items.forEach(item => {
        const g = new THREE.Group(); g.position.set(item.x * ft, 0, item.y * ft); g.rotation.y = -item.rotation * Math.PI / 180; scene.add(g);
        const w = item.width * ft, d = item.depth * ft;
        if (item.type === "room") {
          const t = Math.min(.15, w / 4, d / 4), h = 2.7;
          box(g, 0, .06, 0, w, .12, d, materials.floor);
          box(g, -w/2+t/2, h/2+.12, 0, t, h, d, materials.wall); box(g, w/2-t/2, h/2+.12, 0, t, h, d, materials.wall);
          box(g, 0, h/2+.12, -d/2+t/2, w-2*t, h, t, materials.wall); box(g, 0, h/2+.12, d/2-t/2, w-2*t, h, t, materials.wall);
        } else if (item.type === "tree") {
          box(g, 0, .5, 0, Math.min(w,.2), 1, Math.min(d,.2), materials.trim);
          const sphere = new THREE.IcosahedronGeometry(1, 0); resources.push(sphere); const crown = new THREE.Mesh(sphere, materials.leaf); crown.scale.set(w/2, Math.min(w,d)/2, d/2); crown.position.y = 1 + Math.min(w,d)/2; crown.castShadow = true; g.add(crown);
        } else {
          const h = item.type === "compound wall" ? 1 : item.type === "gate" ? 1.2 : item.type === "well" || item.type === "sump" ? .4 : .06;
          box(g, 0, h/2, 0, w, h, d, item.type === "lawn" ? materials.leaf : materials.stone);
        }
      });
      const bounds = new THREE.Box3().setFromObject(scene), center = bounds.getCenter(new THREE.Vector3()), span = Math.max(bounds.getSize(new THREE.Vector3()).length(), 5);
      scene.add(new THREE.HemisphereLight(0xffffff, 0xb5a68c, 2)); const sun = new THREE.DirectionalLight(0xffffff, 2); sun.position.set(center.x-span, span*2, center.z+span); sun.castShadow = true; scene.add(sun);
      controls = new OrbitControls(camera, renderer.domElement); controls.target.copy(center); controls.addEventListener("change", () => renderer.render(scene, camera));
      function preset(name) { const dirs = { Corner: [1,1,1], Front: [0,.3,1], Top: [0,2,.001] }; const dir=dirs[name] || dirs.Corner; camera.position.set(center.x+dir[0]*span, center.y+dir[1]*span, center.z+dir[2]*span); controls.target.copy(center); controls.update(); renderer.render(scene,camera); }
      function resize() { const w=el.clientWidth || 1, h=el.clientHeight || 1; renderer.setSize(w,h); camera.aspect=w/h; camera.updateProjectionMatrix(); renderer.render(scene,camera); }
      observer = new ResizeObserver(resize); observer.observe(el); preset("Corner"); resize(); viewer.current = { preset };
    } catch { onFallback(); }
    return () => { viewer.current = null; observer?.disconnect(); controls?.dispose(); resources.forEach(r => r.dispose()); renderer?.domElement.removeEventListener("webglcontextlost", onFallback); renderer?.dispose(); renderer?.domElement.remove(); };
  }, [design, onFallback]);
  return <section aria-label="3D traced land"><p>Visual model for layout only. Not a structural or construction drawing. Site items are illustrative.</p><div role="group" aria-label="3D views">{["Corner", "Front", "Top", "Reset"].map(name => <Button key={name} onClick={() => viewer.current?.preset(name)}>{name}</Button>)}</div><div ref={host} style={{ width: "100%", height: 420 }} /></section>;
}
