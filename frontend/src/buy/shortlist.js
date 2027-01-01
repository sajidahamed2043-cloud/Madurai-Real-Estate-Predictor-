export const SHORTLIST_KEY = "mli-shortlist-v1";
export const SHORTLIST_LIMIT = 5;
const DAY = 86400000;

export function outdated(entry, now = Date.now()) {
  return !Number.isFinite(entry.savedAt) || now - entry.savedAt >= 30 * DAY ||
    entry.savedAt > now || entry.version !== 1;
}

export function shortlistSnapshot({ cityId, area, estimate, asking, total, unitCost, synthetic, ratesVerified, savedAt }) {
  return { cityId, area, estimate, asking, total, unitCost, synthetic, ratesVerified, savedAt, version: 1 };
}

export function addShortlisted(entries, entry) {
  return entries.length < SHORTLIST_LIMIT ? [...entries, entry] : entries;
}
