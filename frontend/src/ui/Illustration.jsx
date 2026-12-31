import React from "react";

// Small landscape vignettes share the same ink and fill tokens as the town.
const art = {
  explore: <>
    <path d="M5 24l18-6 19 6 17-6v28l-17 6-19-6-18 6Z"/>
    <path d="M23 18v28m19-22v28M6 39l17-8 18 10 18-8" fill="none"/>
    <path className="ink-warm" d="M32 32C-1 -4 65 -4 32 32Z"/><circle cx="32" cy="15" r="4"/>
  </>,
  valuate: <>
    <path d="M4 37l27-12 27 12-27 13Z"/>
    <path d="M13 37V25h8v12Zm15-5V15h8v17Z"/>
    <path className="ink-warm" d="M43 37V6h8v31Z"/>
  </>,
  compare: <>
    <path d="M7 15l50-6M32 6v41M19 48h26M3 34l11-20 10 20m16-5 10-19 10 19" fill="none"/>
    <path className="ink-warm" d="M3 34h21q-11 16-21 0ZM40 29h20q-10 16-20 0Z"/><circle cx="32" cy="12" r="4"/>
  </>,
  "what-if": <>
    <path d="M6 42l26-11 26 11-26 11Z"/>
    <path d="M30 42V25L13 10m-1 10V9h10" fill="none"/>
    <path className="ink-warm" d="M30 28L52 6M40 6h12v12" fill="none"/>
    <circle cx="30" cy="29" r="4"/>
  </>,
  plan: <>
    <path d="M6 37l27-12 25 12-25 13Z"/>
    <path d="M12 35V21l13-12 14 12v15l-14 7Z"/>
    <path className="ink-warm" d="M25 9l15-5 14 13-15 4Z"/>
    <path d="M39 21l15-4v14l-15 5ZM19 39V27l7 4v11"/>
  </>,
  verify: <>
    <path d="M10 5h24l10 10v34H10ZM34 5v11h10M17 22h18M17 29h9"/>
    <circle className="ink-warm" cx="41" cy="34" r="10"/><path d="M48 42l9 9M36 34l4 4 6-8" fill="none"/>
  </>,
  data: <>
    <path d="M9 14v28c0 12 46 12 46 0V14Z"/>
    <ellipse className="ink-warm" cx="32" cy="14" rx="23" ry="8"/>
    <path d="M9 24c0 12 46 12 46 0M9 34c0 12 46 12 46 0" fill="none"/>
  </>,
  empty: <>
    <path d="M6 23v25h50V23L43 12H19Z"/>
    <path d="M6 26h16q9 18 19 0h15" fill="none"/>
    <path className="ink-warm" d="M32 4v13m-7-7 7 7 7-7" fill="none"/>
  </>,
  offline: <>
    <path d="M14 42a12 12 0 0 1 2-24 16 16 0 0 1 31 5 10 10 0 0 1 0 20Z"/>
    <path className="ink-warm" strokeWidth="4" d="M9 6l44 45"/>
  </>,
  error: <>
    <path className="ink-warm" d="M29 8q3-5 6 0l23 37H6Z"/>
    <path strokeWidth="4" d="M32 20v10m0 7v1"/>
  </>,
  upload: <path d="M9 31v14h46V31M32 36V8L20 20M32 8l12 12" fill="none"/>,
  confirm: <><circle cx="32" cy="28" r="21"/><path d="M20 28l8 8 16-17" fill="none"/></>,
  screen: <path d="M7 8h50v31H7ZM32 40v8m-13 0h26M16 30l11-10 8 6 11-10"/>,
};

export default function Illustration({kind}) {
  return <svg className="land-ink" viewBox="0 0 64 56" aria-hidden="true">{art[kind]}</svg>;
}

export function VerificationSteps({status, checked}) {
  const active = status === "confirmed" ? 3 : status === "pending" ? (checked ? 2 : 1) : 0;
  return <ol className="verification-steps" aria-label="Document steps">
    {["Upload", "Check", "Confirm", "Screen"].map((label,i) =>
      <li key={label} aria-current={active === i ? "step" : undefined}>
        <Illustration kind={i === 1 ? "verify" : label.toLowerCase()}/>{i === 3 ? "Screen document" : label}
      </li>)}
  </ol>;
}
