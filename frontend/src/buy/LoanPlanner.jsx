import React, { useState } from "react";
import { formatInr } from "../valuate/formatters";
import { calculateLoan } from "./loanMath";

export default function LoanPlanner({ total }) {
  const [downMode, setDownMode] = useState("amount");
  const [downPayment, setDownPayment] = useState("");
  const [yearlyRate, setYearlyRate] = useState("");
  const [years, setYears] = useState("");
  const [income, setIncome] = useState("");
  const result = total > 0 && (downPayment !== "" || yearlyRate !== "" || years !== "")
    ? calculateLoan({ cost: total, downPayment, downMode, yearlyRate, years, income }) : null;
  return <section className="loan-planner" aria-label="Loan and EMI planner">
    <h2>Loan and EMI planner</h2>
    <p>Arithmetic only, not a loan offer. Lenders set their own limits, fees and terms.</p>
    <p>Total acquisition cost: {total > 0 ? formatInr(total) : "Not available. Check the plot first."}</p>
    <div className="loan-fields">
      <label>Down payment type<select value={downMode} onChange={event => setDownMode(event.target.value)}>
        <option value="amount">Amount (₹)</option><option value="percent">Percent (%)</option>
      </select></label>
      <label>Down payment<input type="number" min="0" step="any" value={downPayment} onChange={event => setDownPayment(event.target.value)} /></label>
      <label>Yearly interest rate (%)<input type="number" min="0" step="any" value={yearlyRate} onChange={event => setYearlyRate(event.target.value)} /></label>
      <label>Loan years<input type="number" min="1" max="50" step="1" value={years} onChange={event => setYears(event.target.value)} /></label>
      <label>Monthly income (optional, stays in this browser session)<input type="number" min="0.01" step="any" value={income} onChange={event => setIncome(event.target.value)} /></label>
    </div>
    {result?.error && <p role="alert">{result.error}</p>}
    {result && !result.error && <div aria-live="polite">
      <p>Loan amount: {formatInr(result.principal)} · Monthly EMI: {formatInr(result.emi, { decimals: 2 })}</p>
      <p>Total interest: {formatInr(result.totalInterest, { decimals: 2 })} · Total paid to lender: {formatInr(result.totalPaid, { decimals: 2 })}</p>
      {result.incomeShare != null && <p>EMI as a share of entered monthly income: {result.incomeShare.toFixed(1)}%. No affordability judgment.</p>}
      <p>Reducing balance formula: EMI = P × r ÷ (1 − (1 + r)−n), where P is loan amount, r is yearly rate ÷ 12, and n is years × 12. At 0% interest, EMI = P ÷ n.</p>
      <div className="loan-bar" role="img" aria-label={`Principal ${formatInr(result.principal)}; interest ${formatInr(result.totalInterest, { decimals: 2 })}`}>
        <span style={{ width: `${result.totalPaid ? result.principal / result.totalPaid * 100 : 100}%` }} />
      </div>
      <p>Principal {formatInr(result.principal)} · Interest {formatInr(result.totalInterest, { decimals: 2 })}</p>
      <div className="loan-table"><table><caption>Year-by-year reducing balance</caption><thead><tr><th>Year</th><th>Principal paid</th><th>Interest paid</th><th>Balance</th></tr></thead>
        <tbody>{result.yearly.map(row => <tr key={row.year}><th scope="row">{row.year}</th><td>{formatInr(row.principal, { decimals: 2 })}</td><td>{formatInr(row.interest, { decimals: 2 })}</td><td>{formatInr(row.balance, { decimals: 2 })}</td></tr>)}</tbody></table></div>
    </div>}
  </section>;
}
