import * as THREE from "three";

const road = { north:[0,0,-1],south:[0,0,1],east:[1,0,0],west:[-1,0,0] };

export function fit(camera,controls,model,name,index) {
  const inside = name==="Inside";
  const front = new THREE.Vector3(...road[model.side]);
  const bounds = new THREE.Box3();
  const points=[];
  for (const [i,level] of model.storeys.entries()) {
    if (inside && i!==index) continue;
    const low = inside ? level.base+.32 : level.base;
    const high = low + (inside ? model.storeyHeight*.24 : model.storeyHeight+.32+
      (model.roof?.base===level.base+model.storeyHeight ? .95 : 0));
    for(const r of level.slab) for(const x of [r.x,r.x+r.w]) for(const z of [r.z,r.z+r.d])
      for(const y of [low,high]) points.push(new THREE.Vector3(x,y,z));
  }
  if(!points.length) points.push(new THREE.Vector3(),new THREE.Vector3(model.width,0,model.depth));
  bounds.setFromPoints(points);
  const center=bounds.getCenter(new THREE.Vector3());
  const span=bounds.getSize(new THREE.Vector3()).length();
  const direction=front.clone();
  if(name==="Corner") direction.add(new THREE.Vector3(front.z*.76,.54,-front.x*.76));
  if(name==="Inside") direction.set(.045,1,.27);
  if(name==="Top") direction.set(0,1,.0001);
  direction.normalize();
  camera.zoom=1;
  camera.fov=name==="Front"?45:32;
  camera.updateProjectionMatrix();
  // Fit projected building corners, excluding ground, setbacks and planting.
  function place(distance) {
    camera.position.copy(center).addScaledVector(direction,distance);
    if(name==="Front") camera.position.y=1.65;
    camera.lookAt(center);
    camera.updateMatrixWorld();
    let extent=0;
    for(const point of points) {
      const p=point.clone().project(camera);
      if(p.z>1 || p.z< -1) return Infinity;
      extent=Math.max(extent,Math.abs(p.x),Math.abs(p.y));
    }
    return extent;
  }
  let lo=span*.5, hi=span*12;
  for(let i=0;i<18;i++) {
    const distance=(lo+hi)/2;
    if(place(distance)>(inside?.84:.72)) lo=distance;
    else hi=distance;
  }
  place(hi);
  controls.target.copy(center);
  controls.update();
}
