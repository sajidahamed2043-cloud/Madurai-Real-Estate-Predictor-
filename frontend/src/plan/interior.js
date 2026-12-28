export const roomTypes = ["hall","bedroom","kitchen","bathroom","staircase","other"];

export function suggestType(name) {
  if (/\bstair(s|case|way)?\b/i.test(name)) return "staircase";
  if (/\b(bath(room)?|wc|toilet)\b/i.test(name)) return "bathroom";
  if (/\bbed(room)?\b/i.test(name)) return "bedroom";
  if (/\bkitchen\b/i.test(name)) return "kitchen";
  if (/\b(hall|living|lounge)\b/i.test(name)) return "hall";
  return "other";
}

export const typeOfRoom = room => room.type || suggestType(room.name);
const inset = (r,m) => ({x:r.x+m,z:r.z+m,w:r.w-2*m,d:r.d-2*m});
const contains = (r,b) => b.x>=r.x && b.z>=r.z && b.x+b.w<=r.x+r.w+1e-8 && b.z+b.d<=r.z+r.d+1e-8;
export const intersects = (a,b) => a.x < b.x+b.w && a.x+a.w > b.x && a.z < b.z+b.d && a.z+a.d > b.z;

// Illustrative model dimensions in metres, not building rules.
export function flight(rect, height, above, blocked=[]) {
  const count=Math.ceil(height/.19);
  if (!Number.isFinite(count) || count<1 || count>200) return null;
  const run=count*.25;
  const clear=inset(rect,.16);
  for (const alongZ of [true,false]) {
    const w=alongZ ? .95 : run, d=alongZ ? run : .95;
    const dx=alongZ ? 0 : .55, dz=alongZ ? .55 : 0;
    if (clear.w<w+2*dx || clear.d<d+2*dz) continue;
    for (const across of [.5,0,1]) {
      const x=clear.x+(clear.w-w)*(alongZ ? across : .5);
      const z=clear.z+(clear.d-d)*(alongZ ? .5 : across);
      const hole={x,z,w,d};
      const landing={x:x-dx,z:z-dz,w:w+2*dx,d:d+2*dz};
      if (!above.some(r=>contains(inset(r,.15),landing)) || blocked.some(r=>intersects(r,hole))) continue;
      const steps=Array.from({length:count},(_,i)=>({
        x:alongZ ? x : x+i*.25, z:alongZ ? z+(count-1-i)*.25 : z,
        w:alongZ ? w : .25, d:alongZ ? .25 : d, height:(i+1)*height/count,
      }));
      return {hole,landing,steps,alongZ};
    }
  }
  return null;
}

const pieces = {
  hall:[["sofa",2.1,.86,.85],["table",1.08,.58,.46]],
  bedroom:[["bed",1.58,2.04,.92],["wardrobe",1.48,.58,2]],
  kitchen:[["counter",2.5,.66,1.06]],
  bathroom:[["toilet",.52,.76,.88],["basin",.67,.48,.95]],
};

export function furnish(type, rect, blocked=[], height=3) {
  const clear=inset(rect,.2);
  const placed=[];
  for (const [kind,w,d,h] of pieces[type] || []) {
    if (h>height) continue;
    const candidates=[];
    for (const fz of [0,1,.25,.75,.5]) for (const fx of [.5,0,1]) {
      candidates.push({x:clear.x+(clear.w-w)*fx,z:clear.z+(clear.d-d)*fz,w,d});
    }
    const sofa=placed.find(p=>p.kind==="sofa");
    if (sofa && kind==="table") candidates.unshift({x:sofa.x+(sofa.w-w)/2,z:sofa.z+sofa.d+.4,w,d});
    const spot=candidates.find(r=>contains(clear,r) &&
      !blocked.some(b=>intersects(r,b)) && !placed.some(b=>intersects(r,inset(b,-.14))));
    if (spot) placed.push({...spot,kind});
  }
  return placed;
}

// Find a free floor patch for the label. A text key remains available for tight rooms.
export function labelPatch(rect, obstacles) {
  const room=inset(rect,.21);
  room.d-=.18;
  // Tall cabinets project towards the rear of the cutaway in the Inside preset.
  const reserved=obstacles.map(o=>o.kind==="wardrobe"
    ? {...o,x:o.x-.25,w:o.w+.5,z:o.z-.7,d:o.d+.7} : o);
  for (const w of [2.3,1.9,1.45,1.1]) {
    const d=w*160/512;
    for (const fz of [.65,.5,.85,.25,1,0]) for(const fx of [.5,0,1]) {
      const patch={x:room.x+(room.w-w)*fx,z:room.z+(room.d-d)*fz,w,d};
      if (contains(room,patch) && !reserved.some(o=>intersects(patch,inset(o,-.08)))) return patch;
    }
  }
  return null;
}
