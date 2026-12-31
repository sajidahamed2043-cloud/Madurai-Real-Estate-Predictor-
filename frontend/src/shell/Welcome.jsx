import React from "react";
import Journey from "./Journey.jsx";
import PlotScene from "./PlotScene";
import { PRIMARY_VIEWS, VIEW_PURPOSES, formatViewHash } from "./hashNav";
import "./welcome.css";

const tools = {
  explore: ["Find localities on the map.", <>
    <path d="M5 18l15-6 16 6 15-6v30l-15 6-16-6-15 6Z"/>
    <path d="M20 12v30m16-24v30M6 39l12-10 18 6 14-11" fill="none"/>
    <path className="warm" d="M28 31Q8 7 28 5Q48 7 28 31Z"/><circle cx="28" cy="15" r="3"/>
  </>],
  valuate: ["Estimate a plot’s price.", <>
    <path d="M5 38l23-12 23 12-23 12Z"/>
    <path className="warm" d="M12 35V19M25 28V12M38 30V6" strokeWidth="7"/>
    <path d="M7 14L22 5" fill="none"/>
  </>],
  compare: ["See two plots side by side.", <>
    <path d="M28 7v39M16 47h24M7 16l42-6M4 34l9-19 9 19M34 29l9-18 9 18" fill="none"/>
    <path className="warm" d="M4 34h18q-9 16-18 0Zm30-5h18q-9 16-18 0Z"/>
    <circle cx="28" cy="13" r="4"/>
  </>],
  "what-if": ["Try a change and see its effect.", <>
    <path d="M7 9v38h42M9 41l15-14 20 10" fill="none"/>
    <path className="warm" d="M24 27L46 8M35 8h11v11" fill="none"/>
    <circle cx="24" cy="27" r="4"/><circle cx="44" cy="37" r="4"/>
  </>],
  plan: ["Trace your land and lay out rooms.", <>
    <path d="M6 8h36v18H28v20H6ZM6 25h13M22 8v10" />
    <path className="warm" d="M32 47l2-9 14-17 6 5-14 17Z"/>
  </>],
  verify: ["Check land document details.", <>
    <path d="M10 5h23l10 10v34H10ZM33 5v11h10M17 21h16M17 28h10"/>
    <circle cx="39" cy="37" r="12"/><path className="warm" fill="none" d="M33 37l4 4 8-9"/>
  </>],
};

export default function Welcome({ city, titleRef, onStart }) {
  const [build, setBuild] = React.useState(0);
  return <div className="welcome">
    <section className="welcome-hero">
      <div>
        <h1 ref={titleRef} tabIndex={-1}>{city},<br/><em>plot by plot.</em></h1>
        <p>{VIEW_PURPOSES.home}</p>
        <div className="welcome-actions">
          <button type="button" onClick={onStart}>Take a tour</button>
          <a href="#explore">Explore the map <span aria-hidden="true">→</span></a>
        </div>
      </div>
      <div className="plot-build">
        <PlotScene key={build}/>
        <button type="button" onClick={() => setBuild(value => value + 1)}>Build again</button>
      </div>
    </section>
    <Journey/>
    <nav className="welcome-tools" aria-label="Land tools">
      {PRIMARY_VIEWS.map(({id,label}) => <a key={id} href={formatViewHash(id)}>
        <svg viewBox="0 0 56 56" aria-hidden="true">{tools[id][1]}</svg>
        <span><strong>{label}</strong>{tools[id][0]}</span>
        <span aria-hidden="true">↗</span>
      </a>)}
    </nav>
    <footer>Demo uses synthetic data <a href="#data">Data</a></footer>
  </div>;
}
