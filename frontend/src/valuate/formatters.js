/**
 * Pure Indian-locale number & currency formatters for the Valuate screen.
 * No React/JSX dependencies — unit-tested directly with `node --test`.
 */

/**
 * Round a positive per-sq-ft value to the nearest whole rupee using round-half-up
 * so displayed rates and totals reconcile cleanly across Summary and Total cost.
 */
export function roundHalfUpRupee(value) {
  return Math.floor(Number(value) + 0.5);
}

/**
 * Format an INR amount using Indian digit grouping (lakh/crore, e.g. 1625387 -> "₹16,25,387").
 */
export function formatInr(value, { decimals = 0 } = {}) {
  const num = Number(value);
  if (!Number.isFinite(num)) {
    return "—";
  }
  const formatted = num.toLocaleString("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
  return `₹${formatted}`;
}

/**
 * Format an INR per sq ft rate (e.g. 9428.26 -> "₹9,428 / sq ft" or with 2 decimals).
 */
export function formatPerSqft(value, { decimals = 0 } = {}) {
  const formatted = formatInr(value, { decimals });
  return formatted === "—" ? "—" : `${formatted} / sq ft`;
}

/**
 * Format a signed INR per sq ft delta (e.g. +2498 -> "+₹2,498 / sq ft", -864 -> "−₹864 / sq ft").
 */
export function formatSignedPerSqft(value, { decimals = 0 } = {}) {
  const num = Number(value);
  if (!Number.isFinite(num)) {
    return "—";
  }
  if (Math.abs(num) < 0.005 && decimals === 0) {
    return "₹0 / sq ft";
  }
  const sign = num > 0 ? "+" : num < 0 ? "−" : "";
  const formatted = Math.abs(num).toLocaleString("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
  return `${sign}₹${formatted} / sq ft`;
}

/**
 * Format a signed percentage (e.g. -9.85 -> "−9.85%", +12.4 -> "+12.4%").
 */
export function formatPercent(value, { decimals = 1, signed = true } = {}) {
  const num = Number(value);
  if (!Number.isFinite(num)) {
    return "—";
  }
  const sign = signed ? (num > 0 ? "+" : num < 0 ? "−" : "") : num < 0 ? "−" : "";
  return `${sign}${Math.abs(num).toFixed(decimals)}%`;
}

/**
 * Format a plot area in sq ft with Indian grouping (e.g. 1723.7 -> "1,723.7 sq ft").
 */
export function formatAreaSqft(value) {
  const num = Number(value);
  if (!Number.isFinite(num)) {
    return "—";
  }
  const decimals = Math.abs(num - Math.round(num)) < 0.01 ? 0 : 1;
  return `${num.toLocaleString("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })} sq ft`;
}
