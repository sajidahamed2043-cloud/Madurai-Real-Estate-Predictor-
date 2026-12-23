/**
 * Pure roving-tabindex / arrow-key navigation helper for SegmentedControl radio groups.
 * No React/JSX — unit-tested directly with `node --test`.
 */

export function resolveFocusableRadioIndex(options = [], value) {
  const list = Array.isArray(options) ? options : [];
  const activeIdx = list.findIndex((opt) => opt.value === value && !opt.disabled);
  if (activeIdx >= 0) return activeIdx;
  return list.findIndex((opt) => !opt.disabled);
}

/**
 * Given a keydown event key inside a radio group, return the next enabled option index
 * (wrapping at ends) or `null` if the key is not a radio-navigation key.
 */
export function nextRadioIndex(options = [], currentIndex, key) {
  const list = Array.isArray(options) ? options : [];
  const enabled = [];
  for (let i = 0; i < list.length; i += 1) {
    if (!list[i]?.disabled) enabled.push(i);
  }
  if (enabled.length === 0) return null;

  if (key === " " || key === "Spacebar" || key === "Enter") {
    return list[currentIndex] && !list[currentIndex].disabled ? currentIndex : null;
  }

  const pos = enabled.indexOf(currentIndex);
  if (key === "ArrowRight" || key === "ArrowDown") {
    return enabled[pos < 0 ? 0 : (pos + 1) % enabled.length];
  }
  if (key === "ArrowLeft" || key === "ArrowUp") {
    return enabled[pos < 0 ? enabled.length - 1 : (pos - 1 + enabled.length) % enabled.length];
  }
  if (key === "Home") {
    return enabled[0];
  }
  if (key === "End") {
    return enabled[enabled.length - 1];
  }
  return null;
}
