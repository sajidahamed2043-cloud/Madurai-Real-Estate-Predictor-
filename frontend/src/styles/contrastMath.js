/**
 * Pure WCAG 2.1 contrast calculation & `tokens.css` parser (zero dependencies).
 * Shared between `node --test` contrast suite and the dev-only `#styleguide` page.
 */

export function parseTokensCss(cssText) {
  const withoutComments = String(cssText).replace(/\/\*[\s\S]*?\*\//g, "");
  // Only inspect main :root declarations (ignore @media blocks which override durations only)
  const rootMatch = withoutComments.match(/:root\s*\{([\s\S]*?)\}/);
  const block = rootMatch ? rootMatch[1] : withoutComments;

  const tokens = {};
  const propRe = /(--[A-Za-z0-9\-]+)\s*:\s*([^;]+);/g;
  let match = propRe.exec(block);
  while (match !== null) {
    tokens[match[1].trim()] = match[2].trim();
    match = propRe.exec(block);
  }
  return tokens;
}

export function hexToRgb(hex) {
  const clean = String(hex).trim().replace(/^#/, "");
  if (clean.length === 3) {
    return [
      Number.parseInt(clean[0] + clean[0], 16),
      Number.parseInt(clean[1] + clean[1], 16),
      Number.parseInt(clean[2] + clean[2], 16),
    ];
  }
  if (clean.length !== 6) {
    throw new Error(`Expected 3- or 6-digit hex colour, got: ${hex}`);
  }
  return [
    Number.parseInt(clean.slice(0, 2), 16),
    Number.parseInt(clean.slice(2, 4), 16),
    Number.parseInt(clean.slice(4, 6), 16),
  ];
}

function srgbChannelToLinear(channel255) {
  const c = channel255 / 255;
  return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
}

export function relativeLuminance(hex) {
  const [r, g, b] = hexToRgb(hex);
  return (
    0.2126 * srgbChannelToLinear(r) +
    0.7152 * srgbChannelToLinear(g) +
    0.0722 * srgbChannelToLinear(b)
  );
}

export function contrastRatio(foregroundHex, backgroundHex) {
  const l1 = relativeLuminance(foregroundHex);
  const l2 = relativeLuminance(backgroundHex);
  const lighter = Math.max(l1, l2);
  const darker = Math.min(l1, l2);
  return (lighter + 0.05) / (darker + 0.05);
}

/**
 * Authoritative list of declared token pairs enforced by `tokensContrast.test.js`.
 * - Normal body/UI text requires >= 4.5:1 (WCAG 2.1 AA 1.4.3).
 * - Large text (>= 24px) and interactive UI control boundaries / focus ring require >= 3.0:1 (1.4.3 / 1.4.11).
 */
export const DECLARED_CONTRAST_PAIRS = Object.freeze([
  // Primary ink across all 3 surfaces
  { label: "Primary text on page", fg: "--color-text", bg: "--color-page", minRatio: 4.5, category: "normal-text" },
  { label: "Primary text on surface", fg: "--color-text", bg: "--color-surface", minRatio: 4.5, category: "normal-text" },
  { label: "Primary text on surface-alt", fg: "--color-text", bg: "--color-surface-alt", minRatio: 4.5, category: "normal-text" },

  // Muted ink across all 3 surfaces
  { label: "Muted text on page", fg: "--color-muted", bg: "--color-page", minRatio: 4.5, category: "normal-text" },
  { label: "Muted text on surface", fg: "--color-muted", bg: "--color-surface", minRatio: 4.5, category: "normal-text" },
  { label: "Muted text on surface-alt", fg: "--color-muted", bg: "--color-surface-alt", minRatio: 4.5, category: "normal-text" },

  // Primary forest fills & soft tints
  { label: "On-primary text on primary button", fg: "--color-on-primary", bg: "--color-primary", minRatio: 4.5, category: "normal-text" },
  { label: "On-primary text on primary-hover", fg: "--color-on-primary", bg: "--color-primary-hover", minRatio: 4.5, category: "normal-text" },
  { label: "On-primary text on primary-pressed", fg: "--color-on-primary", bg: "--color-primary-pressed", minRatio: 4.5, category: "normal-text" },
  { label: "Primary forest ink on surface", fg: "--color-primary", bg: "--color-surface", minRatio: 4.5, category: "normal-text" },
  { label: "Primary forest ink on page", fg: "--color-primary", bg: "--color-page", minRatio: 4.5, category: "normal-text" },
  { label: "Primary-text on primary-soft", fg: "--color-primary-text", bg: "--color-primary-soft", minRatio: 4.5, category: "normal-text" },

  // Accent terracotta (normal text uses --color-accent-text >= 4.5:1; large >=24px figure uses --color-accent >= 3.0:1)
  { label: "Accent normal text on surface", fg: "--color-accent-text", bg: "--color-surface", minRatio: 4.5, category: "normal-text" },
  { label: "Accent normal text on page", fg: "--color-accent-text", bg: "--color-page", minRatio: 4.5, category: "normal-text" },
  { label: "Accent normal text on accent-soft", fg: "--color-accent-text", bg: "--color-accent-soft", minRatio: 4.5, category: "normal-text" },
  { label: "Accent large headline figure on surface", fg: "--color-accent", bg: "--color-surface", minRatio: 3.0, category: "large-text" },
  { label: "Accent large headline figure on page", fg: "--color-accent", bg: "--color-page", minRatio: 3.0, category: "large-text" },

  // Amber (synthetic / seeded badges)
  { label: "Amber text on amber-soft badge", fg: "--color-amber", bg: "--color-amber-soft", minRatio: 4.5, category: "normal-text" },
  { label: "Amber text on surface", fg: "--color-amber", bg: "--color-surface", minRatio: 4.5, category: "normal-text" },
  { label: "Amber border on amber-soft (UI boundary)", fg: "--color-amber-border", bg: "--color-amber-soft", minRatio: 3.0, category: "ui-component" },

  // Semantic status families (success, danger, info)
  { label: "Success text on success-soft", fg: "--color-success-text", bg: "--color-success-soft", minRatio: 4.5, category: "normal-text" },
  { label: "Danger text on danger-soft", fg: "--color-danger-text", bg: "--color-danger-soft", minRatio: 4.5, category: "normal-text" },
  { label: "Danger text on surface", fg: "--color-danger-text", bg: "--color-surface", minRatio: 4.5, category: "normal-text" },
  { label: "On-danger text on danger button", fg: "--color-on-danger", bg: "--color-danger", minRatio: 4.5, category: "normal-text" },
  { label: "On-danger text on danger-hover", fg: "--color-on-danger", bg: "--color-danger-hover", minRatio: 4.5, category: "normal-text" },
  { label: "Info text on info-soft", fg: "--color-info-text", bg: "--color-info-soft", minRatio: 4.5, category: "normal-text" },

  // Interactive UI boundaries & focus ring (>= 3.0:1 per WCAG 1.4.11)
  { label: "Strong control border on surface", fg: "--color-border-strong", bg: "--color-surface", minRatio: 3.0, category: "ui-component" },
  { label: "Strong control border on page", fg: "--color-border-strong", bg: "--color-page", minRatio: 3.0, category: "ui-component" },
  { label: "Strong control border on surface-alt", fg: "--color-border-strong", bg: "--color-surface-alt", minRatio: 3.0, category: "ui-component" },
  { label: "Focus ring on page", fg: "--color-focus-ring", bg: "--color-page", minRatio: 3.0, category: "ui-component" },
  { label: "Focus ring on surface", fg: "--color-focus-ring", bg: "--color-surface", minRatio: 3.0, category: "ui-component" },
  { label: "Focus ring on surface-alt", fg: "--color-focus-ring", bg: "--color-surface-alt", minRatio: 3.0, category: "ui-component" },
]);
