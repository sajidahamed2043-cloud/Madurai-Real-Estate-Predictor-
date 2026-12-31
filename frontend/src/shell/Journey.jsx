import React, { useState } from "react";
import Illustration from "../ui/Illustration";
import { formatViewHash } from "./hashNav";
import { roadLayout, stops } from "./journeyStops.js";
import "./journey.css";

function Road({ vertical, active }) {
  const { positions, path } = roadLayout(vertical);
  return <svg className={vertical ? "road-tall" : "road-wide"} aria-hidden="true"
    viewBox={vertical ? "0 0 104 400" : "0 0 1000 90"} preserveAspectRatio="none">
    <g fill="none" strokeLinecap="round">
      <path d={path} stroke="var(--house-paving)" strokeWidth="23"/>
      <path d={path} stroke="var(--house-road)" strokeWidth="17"/>
      <path d={path} stroke="var(--house-cream)" strokeWidth="2" strokeDasharray="9 9"/>
    </g>
    {positions.map(([x,y],i) => <g key={i} transform={`translate(${x} ${y})`}>
      <circle r="14" fill="var(--house-cream)" stroke="var(--color-primary-text)" strokeWidth="3"/>
      <text y="5" textAnchor="middle" fill="var(--color-primary-text)" fontSize="15" fontWeight="700">{i+1}</text>
    </g>)}
    <g className="road-house" style={{offsetPath: `path("${path}")`,
      offsetDistance: active * 100 / (positions.length - 1) + "%"}}>
      <g stroke="var(--house-trim)" strokeWidth="2" strokeLinejoin="round">
        <path fill="var(--house-cream)" d="M-17 16V-3L0-18 17-3V16Z"/>
        <path fill="var(--color-accent)" d="M-22-4L0-23 22-4 18 1 0-14-18 1Z"/>
        <path fill="var(--house-wood)" d="M-4 16V2H4V16Z"/>
        <path fill="var(--house-sky)" d="M-13 2h5v6h-5ZM8 2h5v6H8Z"/>
      </g>
    </g>
  </svg>;
}

export default function Journey() {
  const [active, setActive] = useState(0);
  return <nav className="journey" aria-labelledby="journey-heading">
    <div className="journey-heading">
      <h2 id="journey-heading">Your journey</h2>
      <span>Suggested route · Start anywhere</span>
    </div>
    <div className="journey-route">
      <Road active={active} vertical={false}/>
      <Road active={active} vertical/>
      {stops.map(({id, label, caption, name}, i) =>
        <a key={id} href={formatViewHash(id)} aria-label={name}
          onPointerMove={() => setActive(i)} onFocus={() => setActive(i)}>
          <Illustration kind={id}/>
          <span><strong>{label}</strong>{caption}</span>
        </a>)}
    </div>
  </nav>;
}
