import React, { useState } from "react";
import { Button } from "../ui";
import { inspect, sides, typical } from "./openings";


export default function OpeningEditor({ rooms, floor, setRooms, road, current }) {
  const list = rooms.filter(r => r.floor === floor);
  const [id, select] = useState("");
  const room = list.find(r => r.id === id) || list[0];
  const [edit, setEdit] = useState(null);
  const [draft, set] = useState({ side: road, type: "door", position: 1, width: 3 });
  const [message, notify] = useState("");
  const items = room.openings || [];
  const update = openings => setRooms(rooms.map(r => r === room ? { ...r, openings } : r));
  function save(e) {
    e.preventDefault();
    const value = { ...draft, width: Number(draft.width), position: Number(draft.position) };
    const { error } = inspect(rooms, room, value, edit);
    if (error) return notify(error);
    update(items.includes(edit) ? items.map(o => o === edit ? value : o) : [...items,value]);
    setEdit(null);
    notify("Saved " + value.type + " in " + room.name + ".");
  }
  function generate() {
    const { plan, entry } = typical(rooms, road);
    const count = rs => rs.reduce((n,r) => n + (r.openings?.length || 0),0);
    setRooms(plan);
    setEdit(null);
    notify("Added " + (count(plan)-count(rooms)) + " openings across all floors. " +
      (entry ? "Entry faces " + road + "." : "No clear ground-floor entry facing the road."));
  }
  const field = key => ({ value: draft[key], onChange: e => set({ ...draft, [key]: e.target.value }) });
  return <section className="openings" aria-label="Doors and windows">
    <strong>Doors and windows</strong>
    <p>Typical openings add a ground-floor entry and exterior windows across all floors. Existing openings stay.</p>
    <Button size="sm" disabled={!current} onClick={generate}>Add typical doors and windows</Button>
    <details>
      <summary>Edit openings on Floor {floor}</summary>
      <p>Measure from the left on north/south walls or the top on east/west walls. Leave 0.5 ft at corners. Orange marks doors and blue marks windows.</p>
      <form onSubmit={save}>
        <label>Room<select value={room.id} onChange={e => { select(e.target.value); setEdit(null); notify(""); }}>
          {list.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label>
        <label>Opening<select {...field("type")}><option value="door">Door</option><option value="window">Window</option></select></label>
        <label>Wall<select {...field("side")}>{sides.map(s => <option key={s}>{s}</option>)}</select></label>
        <label>Position (ft)<input type="number" required min=".5" step="any" {...field("position")} /></label>
        <label>Width (ft)<input type="number" required min="1" step="any" {...field("width")} /></label>
        <Button size="sm" variant="primary" type="submit">{items.includes(edit) ? "Update" : "Add opening"}</Button>
        {items.includes(edit) && <Button size="sm" onClick={() => setEdit(null)}>Cancel</Button>}
      </form>
      {items.map((o,i) => <div className="house-row" key={i}>
        <span>{o.side} {o.type} at {o.position} ft, {o.width} ft wide</span>
        <Button size="sm" onClick={() => { setEdit(o); set(o); notify(""); }}>Edit {o.type}</Button>
        <Button size="sm" onClick={() => { update(items.filter(p => p !== o)); setEdit(null); notify("Removed " + o.type); }}>Remove {o.type}</Button>
      </div>)}
    </details>
    <div role="status">{message}</div>
  </section>;
}
