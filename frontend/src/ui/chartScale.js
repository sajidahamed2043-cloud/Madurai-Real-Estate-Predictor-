export const measurable = value => Number.isFinite(value) && value >= 0;

export function relativeLength(value, maximum) {
  if (!measurable(value) || !measurable(maximum) || !maximum || value > maximum) return null;
  return value / maximum;
}

export function rangePositions({low, high}, estimate, asking) {
  if (![low, high, estimate].every(measurable) || low > high) return null;
  const prices = [low, high, estimate];
  if (measurable(asking)) prices.push(asking);
  const min = Math.min(...prices);
  const span = Math.max(...prices) - min;
  const pct = value => span ? 5 + 90 * (value - min) / span : 50;
  return { start: pct(low), end: pct(high), estimate: pct(estimate),
    asking: measurable(asking) ? pct(asking) : null };
}
