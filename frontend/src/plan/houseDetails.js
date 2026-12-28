import * as THREE from "three";
import { strip, subtract } from "./houseGeometry";

// All dimensions here are illustrative metres. Nothing feeds the plan totals.
export function facade(box, group, o, base, height, plot) {
  const door = o.type === "door";
  const w = o.width;
  const sill = door ? 0 : Math.min(.85, height * .31);
  const head = Math.min(2.2, height * .82);
  const h = head - sill;
  const outer = o.shared ? .075 : 0;
  function part(x, width, y, dy, offset, depth, finish) {
    box(group, strip(o,x,width,offset+outer,depth), base+y, dy, finish);
  }
  part(0,w,0,sill,-.15,.15,"wall");
  part(0,w,head,height-head,-.15,.15,"wall");
  for (const x of [0,w-.065]) part(x,.065,sill,h,-.15,.15,"trim");
  part(.065,w-.13,head-.07,.07,-.15,.15,"trim");
  part(.065,w-.13,sill,h-.07,-.099,.042,door ? "wood" : "pane");
  if (door) {
    for (let i=1; i<6; i++) part(.075,w-.15,h*i/6,.012,-.057,.006,"roof");
    part(w*.72,.035,h*.36,h*.26,-.05,.045,"cream");
    const canopy = strip(o,0,w,0,.82);
    if (!o.shared && o.clearance > .82 && within(canopy,plot)) {
      box(group,canopy,base+head,.14,"trim");
      part(0,w,head+.14,.055,0,.82,"cream");
      for(const x of [0,w-.065]) part(x,.065,0,head,0,.24,"wood");
    }
  } else {
    part(.065,w-.13,sill,.06,-.15,.15,"trim");
    part(.065,w-.13,sill+h*.68,.035,-.057,.05,"trim");
    for (const fraction of [.33,.67]) part(w*fraction-.019,.038,sill,h-.07,-.057,.05,"trim");
    const depth = Math.min(.5,o.clearance);
    if (depth > .02) {
      const shade = strip(o,0,w,0,depth);
      if (within(shade,plot)) {
        box(group,shade,base+head,.09,"roof");
        box(group,strip(o,0,w,0,depth*.38),base+sill-.07,.07,"cream");
      }
    }
  }
}

function within(r, model) {
  return r.x >= 0 && r.z >= 0 && r.x+r.w <= model.width && r.z+r.d <= model.depth;
}

export function landscape(model, box, site, shape) {
  const { width, depth, side, storeys } = model;
  const ground = storeys[0];
  const rooms = ground.slab;
  rooms.forEach(r => box(site,r,0,.32,"stone"));
  const vertical = side === "east" || side === "west";
  const sign = side === "north" || side === "west" ? -1 : 1;
  const length = vertical ? depth : width;
  const edge = sign < 0 ? 0 : vertical ? width : depth;
  const entry = ground.openings.find(o => o.side === side && o.type === "door" && o.clearance === Infinity);
  const gateWidth = Math.min(length*.7, Math.max(1.75, (entry?.width || 0)+.4));
  const middle = Math.min(length-gateWidth/2,Math.max(gateWidth/2,entry ? entry.start+entry.width/2 : length/2));
  const road = { vertical, edge, sign, start: middle-gateWidth/2 };
  const free = (r, obstacles = rooms) => obstacles.reduce((rs,b) => rs.flatMap(a => subtract(a,b)),[r]);
  const gate = strip(road,0,gateWidth,-.18,.18);
  const obstacles = [...rooms,gate];
  for (const r of [
    { x:0,z:0,w:width,d:.14 }, { x:0,z:depth-.14,w:width,d:.14 },
    { x:0,z:.14,w:.14,d:depth-.28 }, { x:width-.14,z:.14,w:.14,d:depth-.28 },
  ]) {
    for (const piece of free(r,obstacles)) {
      box(site,piece,0,.68,"wall");
      box(site,piece,.68,.065,"trim");
    }
    obstacles.push(r);
  }
  function clear(r) {
    const pieces = free(r);
    return within(r,model) && pieces.length === 1 && pieces[0] === r;
  }
  for (const x of [0,gateWidth-.18]) {
    const post = strip(road,x,.18,-.18,.18);
    if (clear(post)) box(site,post,0,1.08,"stone");
  }
  // Two framed timber leaves with a centre latch and a small hinge gap.
  const leafWidth=(gateWidth-.42)/2;
  if (leafWidth>.15 && clear(gate)) {
    for(const x of [.2,gateWidth/2+.01]) {
      for(const offset of [0,leafWidth-.05])
        box(site,strip(road,x+offset,.05,-.12,.07),.055,.98,"trim");
      for(const y of [.055,.965])
        box(site,strip(road,x+.05,leafWidth-.1,-.12,.07),y,.07,"trim");
      for(let i=0;i<7;i++)
        box(site,strip(road,x+.05,leafWidth-.1,-.105,.04),.14+i*.12,.098,"wood");
    }
    box(site,strip(road,gateWidth/2-.09,.18,-.05,.04),.54,.045,"cream");
  }
  if (entry) {
    const distance = (edge-entry.edge)*sign;
    const step = Math.min(.32,(distance-.2)/3);
    if (step > 0 && distance <= Math.max(width,depth)) {
      for(let i=0;i<3;i++) {
        const r = strip(entry,0,entry.width,i*step,step);
        if (clear(r)) box(site,r,0,(3-i)*.125,"paving");
      }
      const n = Math.min(200,Math.ceil((distance-step*3)/.64));
      const run = (distance-step*3)/n;
      for(let i=0;i<n;i++) {
        const r = strip(entry,0,entry.width,step*3+i*run,run*.96);
        if (clear(r)) box(site,r,0,.028,"paving");
      }
      obstacles.push(strip(entry,0,entry.width,0,distance));
    }
  }
  // Reserve the whole crown footprint before planting.
  const setback = entry ? Math.max(1,Math.abs(edge-entry.edge)-1.35) : 1.4;
  for(const direction of [-1,1]) {
    for(const [offset,back,radius] of [[direction>0 ? length-middle-1.14 : middle-1.14,setback,.82],[2.4,setback-.2,.36],[1.75,setback-.3,.29],[1.6,1,.36],[2.4,1,.42]]) {
      const r = strip(road,gateWidth/2+direction*offset-radius,2*radius,-back-radius,2*radius);
      const pieces = free(r,obstacles);
      if (!within(r,model) || pieces.length !== 1 || pieces[0] !== r) continue;
      obstacles.push(r);
      const x=r.x+radius,z=r.z+radius;
      const tall=radius>.6;
      if (tall) box(site,{x:x-.08,z:z-.08,w:.16,d:.16},0,1.75,"wood");
      shape(site,"leaf",x,tall?1.94:radius*.75,z,radius,radius*1.28,radius,tall?"leaf":"lime");
      if(tall) shape(site,"leaf",x+.23,2.64,z,.55,.74,.55,"lime");
    }
  }
}

export function label(room, rect, y, color) {
  const canvas = document.createElement("canvas");
  canvas.width=512;
  canvas.height=160;
  const ctx=canvas.getContext("2d");
  ctx.fillStyle=color("trim");
  ctx.beginPath();
  ctx.roundRect(0,0,512,160,24);
  ctx.fill();
  ctx.fillStyle=color("cream");
  ctx.textAlign="center";
  ctx.font="bold 60px system-ui";
  ctx.fillText(room.name,256,66,480);
  ctx.font="48px system-ui";
  ctx.fillText(room.width+" × "+room.depth+" ft",256,132,480);
  const map=new THREE.CanvasTexture(canvas);
  map.colorSpace=THREE.SRGBColorSpace;
  const panel=new THREE.Mesh(new THREE.PlaneGeometry(rect.w,rect.d),
    new THREE.MeshBasicMaterial({map,transparent:true}));
  panel.rotation.x=-Math.PI/2;
  panel.position.set(rect.x+rect.w/2,y,rect.z+rect.d/2);
  return panel;
}
