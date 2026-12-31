import { originalText } from "../language/Language";
import React, { useLayoutEffect, useRef, useState } from "react";
import { helpFor } from "./controlHelp";
import "./pageGuide.css";

function sourceLabel(node) {
  if (!node) return "";
  if (node.nodeType === Node.TEXT_NODE) return originalText(node) || node.data;
  if (node.matches?.("input,select,textarea,svg")) return "";
  return Array.from(node.childNodes, sourceLabel).join("");
}

function controlName(node) {
  if (node.matches(".exp-list-row")) return "Locality list";
  const label = node.labels?.[0];
  return (originalText(node, "aria-label") || node.getAttribute("aria-label") || (node.matches(".welcome-tools a") && sourceLabel(node.querySelector("strong"))) ||
    sourceLabel(label) || sourceLabel(node) || originalText(node, "title") || node.title || "")
    .trim().split("\n")[0].replace(/[↗→▼▲*]/g, "").trim();
}

function visibleSteps(page) {
  const steps = [];
  const seen = new Set();
  const main = document.getElementById("main-content");
  const controls = main.querySelectorAll("button, input, select, textarea, summary, a[href], [role=radio], [role=tab]");
  for (const node of controls) {
    if (node.closest("details:not([open])") && !node.matches("summary")) continue;
    if (!node.getClientRects().length || getComputedStyle(node).visibility === "hidden") continue;
    const name = controlName(node);
    const text = helpFor(page, name);
    if (!text || (seen.has(name) && !node.matches("input, select, textarea"))) continue;
    seen.add(name);
    const target = node.closest(".ui-check-label") || node;
    steps.push({ node: target, name, text });
  }
  for (const [selector, name, text] of [
    [".language button", "Language", "Switch between English and Tamil without clearing your work."],
    [".app-shell-city select", "City", "Switch cities before starting to clear results from the previous city."],
    [".app-shell-pill:not(.app-shell-pill-status)", "Data source", "Check the data label before using an estimate as evidence."],
    [".app-shell-pill-status", "Connection", "Recheck the connection if a screen stops loading."],
    [".app-shell-key-btn", "Evidence key", "Open the key when you need to understand a source label."],
  ]) {
    const node = document.querySelector(selector);
    if (node?.getClientRects().length) steps.push({ node, name, text });
  }
  return steps;
}

export default function PageGuide({ page, close }) {
  const [steps, setSteps] = useState([]);
  const [index, setIndex] = useState(0);
  const panel = useRef(null);
  const step = steps[index];

  useLayoutEffect(() => {
    function refresh() {
      const next = visibleSteps(page);
      setSteps(previous => {
        if (previous.length === next.length && previous.every((item, i) =>
          item.node === next[i].node && item.name === next[i].name)) return previous;
        return next;
      });
      setIndex(i => Math.min(i, Math.max(0, next.length - 1)));
    }
    refresh();
    const observer = new MutationObserver(refresh);
    observer.observe(document.getElementById("main-content"), {
      childList: true, subtree: true, attributes: true, attributeFilter: ["open", "hidden", "aria-expanded"],
    });
    window.addEventListener("resize", refresh);
    panel.current.focus({ preventScroll: true });
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", refresh);
    };
  }, [page]);

  useLayoutEffect(() => {
    if (!step) return;
    const { node } = step;
    node.setAttribute("data-guide-current", "");
    function position() {
      if (!node.closest(".app-shell-header")) node.scrollIntoView({ block: "center", inline: "nearest", behavior: "instant" });
      const rect = node.getBoundingClientRect();
      panel.current.classList.toggle("guide-above", rect.bottom + 16 > innerHeight - panel.current.offsetHeight);
    }
    position();
    window.addEventListener("resize", position);
    return () => {
      node.removeAttribute("data-guide-current");
      window.removeEventListener("resize", position);
    };
  }, [step]);

  function move(delta) {
    if (index + delta >= steps.length) return close();
    setIndex(Math.max(0, index + delta));
    panel.current.focus({ preventScroll: true });
  }
  function onKey(event) {
    if (event.key === "Escape") close();
    if (event.key === "ArrowRight") move(1);
    if (event.key === "ArrowLeft") move(-1);
  }

  return <aside ref={panel} className="page-guide" role="dialog" aria-label="Explain this page"
    tabIndex={-1} onKeyDown={onKey}>
    <div aria-live="polite" aria-atomic="true">
      {step && <><strong>{index+1} of {steps.length} · {step.name}</strong>
        <p>{step.text}</p></>}
    </div>
    <div className="guide-actions">
      <button type="button" onClick={close}>Skip</button>
      <button type="button" disabled={!index} onClick={() => move(-1)}>Back</button>
      <button type="button" onClick={() => move(1)}>{index+1 === steps.length ? "Finish" : "Next"}</button>
    </div>
  </aside>;
}
