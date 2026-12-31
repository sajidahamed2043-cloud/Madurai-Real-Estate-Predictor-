import React, { useEffect, useRef } from "react";
import { TOUR_STEPS } from "./tourSteps";

export default function Tour({ step, onNext, onBack, onSkip }) {
  const panel = useRef(null);
  useEffect(() => {
    panel.current?.focus();
    function onKey(event) { if (event.key === "Escape") onSkip(); }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [step, onSkip]);
  const item = TOUR_STEPS[step];
  return <section className="app-tour" role="dialog" aria-modal="false" aria-label="Guided tour"
    tabIndex={-1} ref={panel}>
    <p className="app-tour-count">Screen {step + 1} of {TOUR_STEPS.length}</p>
    <h2>{item.title}</h2>
    <p>{item.text}</p>
    {step === 0 && <p>Switch between English and Tamil without clearing your work.</p>}
    <div className="app-tour-actions">
      <button type="button" onClick={onBack} disabled={step === 0}>Back</button>
      <button type="button" onClick={onNext}>{step === TOUR_STEPS.length - 1 ? "Finish" : "Next"}</button>
      <button type="button" onClick={onSkip}>Skip tour</button>
    </div>
  </section>;
}
