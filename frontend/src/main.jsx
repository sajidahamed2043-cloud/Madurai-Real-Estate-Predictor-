import React, { Suspense, useEffect, useState } from "react";
import ReactDOM from "react-dom/client";
import "leaflet/dist/leaflet.css";
import "./styles/tokens.css";
import "./index.css";
import "./ui/ui.css";
import App from "./App";

const DevStyleGuide = import.meta.env.DEV
  ? React.lazy(() => import("./dev/StyleGuidePage"))
  : null;

function RootRouter() {
  const [hash, setHash] = useState(() =>
    typeof window !== "undefined" ? window.location.hash : ""
  );

  useEffect(() => {
    if (!import.meta.env.DEV) {
      return undefined;
    }
    const onHashChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  if (import.meta.env.DEV && DevStyleGuide && hash === "#styleguide") {
    return (
      <Suspense fallback={<div style={{ padding: "24px" }}>Loading style guide…</div>}>
        <DevStyleGuide />
      </Suspense>
    );
  }

  return <App />;
}

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <RootRouter />
  </React.StrictMode>
);
