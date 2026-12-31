import React, { useEffect, useState } from "react";
import "./language.css";
import { TAMIL_REVIEW_NOTICE } from "./notice";

// Preserve the source wording used by the English page-guide matchers.
const sources = new WeakMap();
export function originalText(node, attr = "") {
  return sources.get(node)?.[attr]?.source;
}

function localize(translate) {
  const attrs = ["aria-label", "placeholder", "title"];
  const skip = "script, style, textarea, [translate=no], [contenteditable], .leaflet-container, option:not([value])";

  function update(node, attr = "") {
    const current = attr ? node.getAttribute(attr) : node.data;
    if (!current) return;
    const stored = sources.get(node) || {};
    const last = stored[attr];
    const source = last?.shown === current ? last.source : current;
    const shown = translate(source);
    if (shown === current) return;
    stored[attr] = { source, shown };
    sources.set(node, stored);
    // Only update leaf text or descriptive attributes, never HTML, input
    // values or child structure. React keeps ownership of all nodes.
    if (attr) node.setAttribute(attr, shown);
    else node.data = shown;
  }

  function visit(node) {
    if (node.nodeType === Node.TEXT_NODE) update(node);
    if (node.nodeType !== Node.ELEMENT_NODE || node.matches(skip)) return;
    for (const attr of attrs) update(node, attr);
    for (const child of node.childNodes) visit(child);
  }

  visit(document.body);
  const observer = new MutationObserver(records => {
    for (const record of records) {
      const node = record.target;
      if (!node.isConnected || (node.parentElement?.closest(skip))) continue;
      if (record.type === "childList") record.addedNodes.forEach(visit);
      else if (!node.matches?.(skip)) update(node, record.attributeName || "");
    }
  });
  observer.observe(document.body, { subtree:true, childList:true, characterData:true, attributeFilter:attrs });
  return () => {
    observer.disconnect();
    translate = value => value;
    visit(document.body);
  };
}

export default function Language() {
  const [tamil, setTamil] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!tamil) return;
    let cancelled = false, restore;
    import("./ta.js").then(({translate}) => {
      if (cancelled) return;
      document.documentElement.lang = "ta";
      restore = localize(translate);
    }).catch(() => {
      if (!cancelled) { setTamil(false); setFailed(true); }
    });
    return () => {
      cancelled = true;
      restore?.();
      document.documentElement.lang = "en";
    };
  }, [tamil]);
  return <div className="language">
    <button type="button" className="app-shell-tour-button" translate="no"
      lang={tamil ? "en" : "ta"} onClick={() => { setFailed(false); setTamil(!tamil); }}>
      {tamil ? "English" : "தமிழ்"}
    </button>
    {(tamil || failed) && <small role="status" translate="no" lang="en">
      {failed ? "Tamil unavailable. Try again." : TAMIL_REVIEW_NOTICE}
    </small>}
  </div>;
}
