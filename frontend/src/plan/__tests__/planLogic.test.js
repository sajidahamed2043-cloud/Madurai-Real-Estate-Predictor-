import assert from "node:assert/strict";
import test from "node:test";
import { buildHouseGeometry, houseVisibility } from "../houseGeometry.js";
import {
  EMPTY_PLAN_FORM,
  PLAN_DISCLAIMER,
  SAMPLE_PLOT_VALUES,
  buildPlanPayload,
  computeEnvelopeSvg,
  planFormSignature,
  validatePlanForm,
} from "../planLogic.js";

const housePlot = {
  plot_width_ft: 40, plot_depth_ft: 60, road_width_ft: 30, road_side: "east",
  floors: 2, building_height_m: 6.5, buildable_width_ft: 25, buildable_depth_ft: 50,
  setbacks: { front: { value_ft: 10 }, rear: { value_ft: 5 }, left: { value_ft: 3 }, right: { value_ft: 7 } },
};
const room = { id: "a", name: "Hall", floor: 1, x: 0, y: 0, width: 10, depth: 10 };
const near = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-8, `${actual} ≠ ${expected}`);

test("house uses metres and stacks floors at the entered height divided by floors", () => {
  const model = buildHouseGeometry(housePlot, [room, { ...room, id: "b", floor: 2 }], "6.54");
  near(model.width, 12.192);
  near(model.roadWidth, 9.144);
  near(model.envelope.x, 1.524);
  near(model.envelope.z, 0.9144);
  near(model.storeys[0].slab[0].w, 3.048);
  near(model.storeys[1].base, 3.27);
  near(model.roof.base, 6.54);
});

test("wall volumes stay inside the footprint and touching rooms share one 150 mm wall", () => {
  const model = buildHouseGeometry(housePlot, [room, { ...room, id: "b", x: 10 }]);
  const { x, z } = model.envelope;
  const { walls } = model.storeys[0];
  for (const wall of walls) {
    assert.ok(wall.x >= x - 1e-8 && wall.x + wall.w <= x + 6.096 + 1e-8);
    assert.ok(wall.z >= z - 1e-8 && wall.z + wall.d <= z + 3.048 + 1e-8);
  }
  const centre = z + 1.524;
  const shared = walls.filter((wall) => wall.z < centre && wall.z + wall.d > centre
    && Math.abs(wall.x + wall.w / 2 - (x + 3.048)) < 0.15);
  near(shared.reduce((width, wall) => width + wall.w, 0), 0.15);
  near(Math.min(...shared.map((wall) => wall.x)), x + 3.048 - 0.075);
  assert.equal(model.storeys[0].issues.length, 0);
});

test("floor and roof visibility are independent and invalid rooms retain their positions", () => {
  const outside = { ...room, id: "b", x: -1 };
  const model = buildHouseGeometry(housePlot, [room, outside]);
  assert.deepEqual(houseVisibility(model, [1], true), { floors: [false, true], roof: true });
  assert.deepEqual(houseVisibility(model, [], false), { floors: [true, true], roof: false });
  assert.equal(model.storeys[0].issues.find(({ id }) => id === "b").x, -1);
  assert.equal(houseVisibility(buildHouseGeometry(housePlot, []), [], true).roof, false);
});

test("validatePlanForm rejects blank defaults and accepts explicit sample plot", () => {
  const emptyErrs = validatePlanForm(EMPTY_PLAN_FORM);
  assert.ok(emptyErrs.plotWidthFt && emptyErrs.plotDepthFt && emptyErrs.roadWidthFt && emptyErrs.floors);
  assert.deepEqual(validatePlanForm(SAMPLE_PLOT_VALUES), {});
  assert.ok(PLAN_DISCLAIMER.includes("not an approval"));
});

test("planFormSignature changes when any plot input changes", () => {
  const current = planFormSignature(SAMPLE_PLOT_VALUES);
  assert.equal(current, planFormSignature({ ...SAMPLE_PLOT_VALUES }));
  assert.notEqual(
    current,
    planFormSignature({ ...SAMPLE_PLOT_VALUES, plotWidthFt: "41" })
  );
});

test("buildPlanPayload omits blank setbacks instead of assuming zero", () => {
  const payload = buildPlanPayload({
    ...SAMPLE_PLOT_VALUES,
    userFrontSetbackFt: "",
    userRearSetbackFt: "",
    userLeftSetbackFt: "5",
  });
  assert.equal(Object.prototype.hasOwnProperty.call(payload, "user_front_setback_ft"), false);
  assert.equal(Object.prototype.hasOwnProperty.call(payload, "user_rear_setback_ft"), false);
  assert.equal(payload.user_left_setback_ft, "5");
});

test("computeEnvelopeSvg scales feasible buildable rect and suppresses impossible plots", () => {
  const feasible = computeEnvelopeSvg({
    plot_width_ft: "40.00",
    plot_depth_ft: "60.00",
    road_side: "south",
    feasible: true,
    setbacks: {
      front: { value_ft: "10.00" },
      rear: { value_ft: "5.00" },
      left: { value_ft: "5.00" },
      right: { value_ft: "5.00" },
    },
  });
  assert.ok(feasible.buildableRect && feasible.buildableRect.w > 0 && feasible.buildableRect.h > 0);
  assert.ok(feasible.roadRect.y > feasible.plotRect.y + feasible.plotRect.h - 1);

  const impossible = computeEnvelopeSvg({
    plot_width_ft: "20.00",
    plot_depth_ft: "20.00",
    road_side: "north",
    feasible: false,
    setbacks: {
      front: { value_ft: "15.00" },
      rear: { value_ft: "15.00" },
      left: { value_ft: "5.00" },
      right: { value_ft: "5.00" },
    },
  });
  assert.equal(impossible.buildableRect, null);
});

import { inspect, typical, openingError } from "../openings.js";
import { parseAndValidatePlanJson, serializePlanJson } from "../roomEditorLogic.js";

const door = { type: "door", side: "east", position: 2, width: 3 };
const kitchen = { ...room, id: "b", name: "Kitchen", x: 10 };

test("a shared door removes both wall halves and a window cannot face a solid neighbour", () => {
  const plan = [{ ...room, openings: [door] }, kitchen];
  const level = buildHouseGeometry(housePlot, plan).storeys[0];
  const area = rs => rs.reduce((n,r) => n+r.w*r.d,0);
  near(area(level.walls)-area(level.piers), .15*3*.3048);
  assert.equal(level.openings[0].shared, true);
  assert.ok(inspect([room,kitchen],room,{ ...door,type:"window" }).error);
  assert.ok(inspect([room,{ ...kitchen,y:4 }],room,door).error);
  assert.ok(inspect(plan,kitchen,{ ...door,side:"west" }).error);
});

test("JSON accepts old rooms and round trips optional openings", () => {
  for (const r of [room,{ ...room, openings:[door] }]) {
    const data = parseAndValidatePlanJson(serializePlanJson({ form:SAMPLE_PLOT_VALUES, rooms:[r] }));
    assert.deepEqual(data.data.rooms,[r]);
  }
});

test("JSON rejects malformed, overlapping and out-of-range openings", () => {
  for (const openings of [null,{},[null],[door,door], ...[
    { position:0 }, { position:7 }, { width:.5 }, { width:"3" }, { side:"rear" },
    { type:"arch" }, { extra:1 }
  ].map(fields=>[{ ...door,...fields }])]) {
    const raw=serializePlanJson({form:SAMPLE_PLOT_VALUES,rooms:[{ ...room,openings }]});
    assert.equal(parseAndValidatePlanJson(raw).ok,false);
  }
});

test("typical openings face every road direction, skip shared walls and preserve user edits", () => {
  for(const side of ["east","west","north","south"]) {
    const rooms=[room,kitchen,{ ...room,id:"c",floor:2 }];
    const {plan,entry}=typical(rooms,side);
    assert.equal(entry,true);
    assert.equal(openingError(plan),"");
    const doors=plan.flatMap(r=>r.openings.filter(o=>o.type==="door"));
    assert.deepEqual(doors.map(o=>o.side),[side]);
    assert.ok(plan[2].openings.every(o=>o.type==="window"));
    assert.equal(plan[0].openings.some(o=>o.side==="east"),false);
    assert.deepEqual(typical(plan,side).plan,plan);
    assert.equal(room.openings,undefined);
  }
  assert.equal(typical([{...room,width:2}],"north").entry,false);
});

import { flight, furnish, intersects, labelPatch, typeOfRoom } from "../interior.js";
import { summarizePlanAreas } from "../roomEditorLogic.js";

const stairs = { ...room, name:"Steps", type:"staircase", width:6, depth:21 };
const upper = { ...stairs, id:"landing", name:"Landing", floor:2, type:"other" };

test("straight stairs rise to the next slab, remove only the flight and leave the roof intact",()=>{
  const plan=[stairs,upper];
  const model=buildHouseGeometry(housePlot,plan);
  const [lower,higher]=model.storeys;
  const {hole,steps}=lower.stairs[0];
  const area=rs=>rs.reduce((n,r)=>n+r.w*r.d,0);
  near(steps.at(-1).height,3.25);
  near(area(lower.slab)-area(higher.slab),hole.w*hole.d);
  near(area(model.roof.slab),area(lower.slab));
  assert.equal(higher.slab.some(r=>intersects(r,hole)),false);
  assert.equal(summarizePlanAreas(plan,2).totalAreaSqft,252);
});

test("stairs flag short runs, missing or shifted landings and top floors without moving rooms",()=>{
  for(const plan of [[{...stairs,depth:8},upper],[stairs],[stairs,{...upper,x:7}],[{...stairs,floor:2}]]) {
    const before=JSON.stringify(plan);
    const level=buildHouseGeometry(housePlot,plan).storeys[plan[0].floor-1];
    assert.equal(level.stairs.length,0);
    assert.equal(level.issues[0].id,stairs.id);
    assert.equal(JSON.stringify(plan),before);
  }
  const wide={x:0,z:0,w:7,d:2};
  assert.equal(flight(wide,3.25,[wide]).alongZ,false);
  assert.equal(flight(wide,3.25,[wide],[wide]),null);
});

test("furniture stays in clear floor space, away from doors, other items and labels",()=>{
  const rect={x:0,z:0,w:4.5,d:5};
  const door={x:1,z:0,w:2,d:1.05};
  for(const [type,count] of [["hall",2],["bedroom",2],["kitchen",1],["bathroom",2]]) {
    const items=furnish(type,rect,[door]);
    assert.equal(items.length,count);
    const patch=labelPatch(rect,items);
    assert.ok(patch);
    for(const item of items) {
      assert.ok(item.x>=.15 && item.z>=.15 && item.x+item.w<=4.35 && item.z+item.d<=4.85);
      assert.ok(!intersects(item,door) && !intersects(item,patch));
      assert.ok(!items.some(other=>other!==item && intersects(item,other)));
    }
    assert.deepEqual(furnish(type,{...rect,w:.45}),[]);
    assert.deepEqual(furnish(type,rect,[rect]),[]);
  }
});

test("shared door clearance protects both rooms and upstairs furniture avoids stair landings",()=>{
  const a={...room,openings:[door]};
  const b={...kitchen,type:"hall"};
  const [level]=buildHouseGeometry(housePlot,[a,b]).storeys;
  assert.ok(level.furniture.length);
  assert.ok(level.furniture.every(r=>!intersects(r,level.doors[0])));
  const second=buildHouseGeometry(housePlot,[stairs,{...upper,width:14,type:"bedroom"}]).storeys[1];
  assert.ok(second.furniture.length);
  assert.ok(second.furniture.every(r=>!intersects(r,second.landings[0])));
});

test("old JSON suggests room types, an explicit choice wins, invalid types fail validation",()=>{
  const load=r=>parseAndValidatePlanJson(serializePlanJson({form:SAMPLE_PLOT_VALUES,rooms:[r]}));
  assert.equal(typeOfRoom(load(room).data.rooms[0]),"hall");
  assert.equal(typeOfRoom(load({...room,name:"Master Bedroom"}).data.rooms[0]),"bedroom");
  assert.equal(typeOfRoom(load({...room,type:"other"}).data.rooms[0]),"other");
  assert.equal(typeOfRoom(load(stairs).data.rooms[0]),"staircase");
  assert.equal(load({...room,type:"unknown"}).ok,false);
});
