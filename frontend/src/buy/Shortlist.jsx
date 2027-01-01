import React, { useState } from "react";
import { Button } from "../ui";
import { formatInr } from "../valuate/formatters";
import { addShortlisted, outdated, shortlistSnapshot, SHORTLIST_KEY, SHORTLIST_LIMIT } from "./shortlist.js";

function readShortlist() {
  try {
    const stored = JSON.parse(localStorage.getItem(SHORTLIST_KEY));
    return Array.isArray(stored) ? stored.filter(item => item && Number.isFinite(item.savedAt)).slice(0, SHORTLIST_LIMIT) : [];
  } catch {
    return [];
  }
}

const currency = value => value == null ? "Not available" : formatInr(value);
const fields = [
  ["Area (sq ft)", item => item.area],
  ["Estimated rate", item => formatInr(item.estimate)],
  ["Asking price (₹/sq ft)", item => currency(item.asking)],
  ["Total acquisition cost", item => currency(item.total)],
  ["Cost per buildable sq ft", item => currency(item.unitCost)],
  ["Data source", item => item.synthetic ? "Synthetic data" : "Unverified source"],
  ["Status", item => outdated(item) ? "Outdated" : "Saved estimate"],
];

export default function Shortlist({ plot }) {
  const [entries, setEntries] = useState(readShortlist);
  const [notice, setNotice] = useState("");
  function write(next, message) {
    try {
      localStorage.setItem(SHORTLIST_KEY, JSON.stringify(next));
      setEntries(next);
      setNotice(message);
    } catch {
      setNotice("Browser storage is unavailable.");
    }
  }
  return <section className="no-print" aria-label="Shortlist">
    <h2>Shortlist</h2>
    <p>Saved in this browser. Estimates are marked outdated after 30 days.</p>
    <Button disabled={!plot || entries.length >= SHORTLIST_LIMIT} onClick={() => {
      const entry = shortlistSnapshot({ ...plot, savedAt: Date.now() });
      write(addShortlisted(entries, entry), "Plot saved.");
    }}>Save to shortlist</Button>
    {entries.length >= SHORTLIST_LIMIT && <p>Five plots saved. Remove one to add another.</p>}
    {notice && <p role="status">{notice}</p>}
    {entries.length === 0 ? <p>No shortlisted plots.</p> : <>
      <div className="buy-shortlist-table" tabIndex={0} role="region" aria-label="Shortlist comparison">
        <table><thead><tr><th scope="col">Plot details</th>
          {entries.map((entry, i) => <th scope="col" key={i}>Plot {i + 1}</th>)}</tr></thead>
          <tbody>{fields.map(([label, value]) => <tr key={label}><th scope="row">{label}</th>
            {entries.map((entry, i) => <td key={i}>{value(entry)}</td>)}</tr>)}
          <tr><th scope="row">Remove</th>{entries.map((entry, i) => <td key={i}>
            <Button onClick={() => write(entries.filter((_, j) => i !== j), "Plot removed.")}>
              Remove <span className="sr-only">Plot {i + 1}</span>
            </Button>
          </td>)}</tr></tbody>
        </table>
      </div>
      <p>Building limits and acquisition charges may be unverified.</p>
      <Button onClick={() => write([], "Shortlist cleared.")}>Clear shortlist</Button>
    </>}
  </section>;
}
