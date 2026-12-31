export const TOUR_STORAGE_KEY = "mli-tour-offered-v1";

export const TOUR_STEPS = Object.freeze([
  { view: "home", title: "Welcome", text: "Your journey suggests five stops. Hover or focus a stop to move the house, or open any tool directly from its card." },
  { view: "explore", title: "Explore", text: "See localities on the map and read what is known about each one." },
  { view: "valuate", title: "Valuate", text: "Enter a plot to see a model estimate and its uncertainty; sample values appear only if you choose them." },
  { view: "compare", title: "Compare", text: "Put two plots side by side to compare their estimates." },
  { view: "what-if", title: "What-If", text: "Change an assumption to see how a possible project might affect an estimate." },
  { view: "plan", title: "Plan", text: "Enter or trace a plot, arrange rooms and set north in 3D to explore approximate shadows." },
  { view: "verify", title: "Verify", text: "Review a document and confirm extracted details before using them." },
  { view: "buy", title: "Buy Check", text: "Compare an asking price with the estimate and your budget, then see cost per buildable square foot and missing checks." },
  { view: "data", title: "Data", text: "See data sources, notices, and what has or has not been verified." },
]);
