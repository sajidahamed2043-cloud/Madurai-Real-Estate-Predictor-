import { drawFurniture } from "./furniture";
import { labelPatch } from "./interior";
import { strip } from "./houseGeometry";
import * as THREE from "three";
import { facade, landscape, label } from "./houseDetails";

// Batch repeated pieces by shape and visibility group, with per-instance colours.
export function populate(scene,model,color,resources) {
  const shapes = {
    box:new THREE.BoxGeometry(), leaf:new THREE.DodecahedronGeometry(1),
    tank:new THREE.CylinderGeometry(1,1,1,32),
  };
  resources.push(...Object.values(shapes));
  const batches = new Map();
  const materials = new Map();
  function shape(parent,type,x,y,z,w,h,d,finish,cast=true) {
    if (Math.min(w,h,d)<=0) return;
    const key = [parent.id,type,cast].join("/");
    if (!batches.has(key)) batches.set(key,{parent,type,cast,matrices:[],colors:[]});
    batches.get(key).colors.push(new THREE.Color(color(finish)));
    batches.get(key).matrices.push(new THREE.Matrix4().makeScale(w,h,d).setPosition(x,y,z));
  }
  function box(parent,r,y,h,finish,cast=true) {
    shape(parent,"box",r.x+r.w/2,y+h/2,r.z+r.d/2,r.w,h,r.d,finish,cast);
  }
  function group() {
    const g=new THREE.Group();
    scene.add(g);
    return g;
  }
  const {width,depth,side,roadWidth,storeyHeight:H}=model;
  const margin = Math.max(width,depth)*2;
  box(scene,{x:-margin,z:-margin,w:width+2*margin,d:depth+2*margin},-.2,.2,"ground",false);
  if (!model.tracedPolygon) box(scene,{
    north:{x:0,z:-roadWidth,w:width,d:roadWidth}, south:{x:0,z:depth,w:width,d:roadWidth},
    east:{x:width,z:0,w:roadWidth,d:depth}, west:{x:-roadWidth,z:0,w:roadWidth,d:depth},
  }[side],-.1,.107,"road",false);
  const site=group();
  const roof=group();
  if (!model.tracedPolygon) landscape(model,box,site,shape);
  if (model.tracedPolygon) {
    const outline = new THREE.Shape();
    outline.moveTo(model.tracedPolygon[0].x, -model.tracedPolygon[0].z);
    model.tracedPolygon.slice(1).forEach(p => outline.lineTo(p.x, -p.z));
    outline.closePath();
    const ground = new THREE.ShapeGeometry(outline);
    const groundMaterial = new THREE.MeshStandardMaterial({ color: color("ground"), roughness: 1 });
    resources.push(ground, groundMaterial);
    const patch = new THREE.Mesh(ground, groundMaterial);
    patch.rotation.x = -Math.PI / 2; patch.position.y = .01; patch.receiveShadow = true; site.add(patch);
    for (const item of model.tracedItems || []) {
      if (item.type === "room") continue;
      const parent = new THREE.Group();
      parent.position.set(item.x, 0, item.z); parent.rotation.y = -item.rotation * Math.PI / 180;
      site.add(parent);
      const w = item.width, d = item.depth;
      if (item.type === "tree") {
        box(parent, { x: -0.1, z: -0.1, w: .2, d: .2 }, 0, 1, "trim");
        shape(parent, "leaf", 0, 1.5, 0, w / 2, Math.min(w, d) / 2, d / 2, "leaf");
      } else if (item.type === "parking") {
        box(parent, { x: -w/2, z: -d/2, w, d }, 0, .04, "stone");
        box(parent, { x: -w*.3, z: -d*.32, w: w*.6, d: d*.64 }, .22, .38, "trim");
        box(parent, { x: -w*.24, z: -d*.12, w: w*.48, d: d*.35 }, .60, .30, "cream");
        for (const x of [-w * .31, w * .23]) for (const z of [-d * .22, d * .14])
          box(parent, { x, z, w: w * .08, d: d * .1 }, .08, .22, "wall");
      } else if (item.type === "gate") {
        box(parent, { x: -w/2, z: -d/2, w: .12, d }, 0, 1.4, "trim");
        box(parent, { x: w/2-.12, z: -d/2, w: .12, d }, 0, 1.4, "trim");
        box(parent, { x: -w/2, z: -Math.min(d,.08)/2, w, d: Math.min(d,.08) }, .15, 1, "cream");
      } else if (item.type === "well" || item.type === "sump") {
        shape(parent, "tank", 0, .25, 0, w/2, .5, d/2, "stone");
        shape(parent, "tank", 0, .51, 0, w*.36, .03, d*.36, "trim");
      } else {
        const h = item.type === "compound wall" ? 1 : .05;
        box(parent, { x: -w/2, z: -d/2, w, d }, 0, h, item.type === "lawn" ? "leaf" : "stone");
      }
    }
  }
  const slab=Math.min(.14,H*.1);
  const floors=model.storeys.map(({base,slab:footprint,piers,openings,rectangles,floorRooms,stairs,landings,furniture})=>{
    const full=group(),cut=group(),furnishings=group(),flights=group(),well=group();
    const y=base+.32;
    for(const r of footprint) {
      box(full,r,y,slab*.4,"roof");
      box(full,r,y+slab*.4,slab*.6,"cream");
      box(cut,r,y,slab,"floor");
    }
    for(const r of piers) {
      box(full,r,y+slab,H-slab,"wall");
      box(cut,r,y+slab,H*.18,"trim");
      box(cut,r,y+slab+H*.18,.055,"cream");
    }
    for(const o of openings) {
      facade(box,full,o,y+slab,H-slab,model);
      if(o.type==="window") {
        const sill=strip(o,0,o.width,-.15,.15);
        box(cut,sill,y+slab,H*.12,"pane");
        box(cut,sill,y+slab+H*.12,.04,"cream");
      }
    }
    // Show the lower floor through the void when viewing just the upper floor.
    if (stairs.length) for(const r of footprint) box(well,r,y,slab,"floor");
    for (const {steps,alongZ} of stairs) {
      for(const step of steps) {
        const top=y+slab+step.height;
        box(flights,step,y+slab,step.height-.035,"stone");
        box(flights,step,top-.035,.035,"floor");
        const edge=alongZ ? {...step,z:step.z+step.d-.03,d:.03} : {...step,w:.03};
        box(flights,edge,top-.036,.037,"trim");
      }
    }
    drawFurniture(furniture,furnishings,y+slab,box,shape);
    const obstacles=[...furniture,...landings,...stairs.map(s=>s.hole)];
    rectangles.forEach((r,i)=>{
      const patch=labelPatch(r,obstacles);
      if(!patch) return;
      const panel=label(floorRooms[i],patch,y+slab+.008,color);
      resources.push(panel.geometry,panel.material.map,panel.material);
      cut.add(panel);
    });
    return {full,cut,flights,furnishings,well};
  });
  if(model.roof) {
    const {base,slab:footprint,parapet}=model.roof;
    const y=base+.32;
    footprint.forEach(r=>box(roof,r,y,slab,"roof"));
    parapet.forEach(r=>{
      box(roof,r,y+slab,.43,"cream");
      box(roof,r,y+slab+.43,.085,"trim");
    });
    const r=footprint.reduce((a,b)=>Math.min(a.w,a.d)>Math.min(b.w,b.d)?a:b);
    const radius=Math.min(.65,Math.min(r.w,r.d)/2-.32);
    if(radius>.22 && r.x>=0 && r.z>=0 && r.x+r.w<=width && r.z+r.d<=depth) {
      const x=r.x+(side==="west"?r.w-radius-.35:radius+.35);
      const z=r.z+(side==="north"?r.d-radius-.35:radius+.35);
      const tank=(offset,h,scale,finish)=>shape(roof,"tank",x,y+slab+offset+h/2,z,radius*scale,h,radius*scale,finish);
      tank(0,.19,1.12,"stone");
      tank(.19,1.15,1,"trim");
      for(let i=0;i<4;i++) tank(.29+i*.26,.05,1.045,"leaf");
      tank(1.34,.12,.62,"trim");
    }
  }
  for(const {parent,type,cast,matrices,colors} of batches.values()) {
    if(!materials.has(type)) {
      const material=new THREE.MeshStandardMaterial({flatShading:type==="leaf",roughness:.9});
      materials.set(type,material);
      resources.push(material);
    }
    const mesh=new THREE.InstancedMesh(shapes[type],materials.get(type),matrices.length);
    matrices.forEach((m,i)=>mesh.setMatrixAt(i,m));
    colors.forEach((c,i)=>mesh.setColorAt(i,c));
    mesh.castShadow=cast;
    mesh.receiveShadow=true;
    parent.add(mesh);
    resources.push(mesh);
  }
  return {site,roof,floors};
}
