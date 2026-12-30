export const TOUR_STORAGE_KEY = "mli-tour-offered-v1";

export const TOUR_STEPS = Object.freeze([
  { view: "home", title: "Welcome", text: "Choose a tool here or follow the tour. Select the site name to come back anytime." },
  { view: "explore", title: "Explore", text: "See localities on the map and read what is known about each one." },
  { view: "valuate", title: "Valuate", text: "Enter a plot to see a model estimate and its uncertainty; sample values appear only if you choose them." },
  { view: "compare", title: "Compare", text: "Put two plots side by side to compare their estimates." },
  { view: "what-if", title: "What-If", text: "Change an assumption to see how a possible project might affect an estimate." },
  { view: "plan", title: "Plan", text: "Check a rectangular building outline or trace your own plot and arrange rooms." },
  { view: "verify", title: "Verify", text: "Review a document and confirm extracted details before using them." },
  { view: "data", title: "Data", text: "See data sources, notices, and what has or has not been verified." },
]);
