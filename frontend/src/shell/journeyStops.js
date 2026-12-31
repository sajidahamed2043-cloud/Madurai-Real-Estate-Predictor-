import { getViewMeta } from "./hashNav.js";

export const stops = [
  ["explore", "Find an area", "Start anywhere on this optional road or choose Explore to find a neighbourhood."],
  ["valuate", "Estimate a price", "Choose Valuate when you want a price estimate for a plot."],
  ["compare", "Weigh two plots", "Choose Compare to see two plots side by side or search by budget."],
  ["plan", "Sketch your home", "Choose Plan to trace the land and try a room layout."],
  ["verify", "Check documents", "Choose Verify to check the details on a land document."],
].map(([id, caption, help]) => {
  const { label } = getViewMeta(id);
  return { id, label, caption, help, name: label + " · " + caption };
});

// Identical bends make each stop exactly one quarter of the path length apart.
export function roadLayout(vertical) {
  const point = (along, across) => vertical ? [across, along] : [along, across];
  const gap = vertical ? 80 : 200;
  const bend = i => i % 2 ? 36 : 68;
  const positions = stops.map((_, i) => point((i + .5) * gap, bend(i)));
  let path = "M" + positions[0];
  for (let i = 1; i < positions.length; i++) {
    const mid = gap * i;
    path += " C" + point(mid, bend(i-1)) + " " + point(mid, bend(i)) + " " + positions[i];
  }
  return { positions, path };
}
