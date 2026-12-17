import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import {
  DECLARED_CONTRAST_PAIRS,
  contrastRatio,
  parseTokensCss,
} from "../contrastMath.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const TOKENS_CSS_PATH = path.resolve(__dirname, "..", "tokens.css");
const cssText = fs.readFileSync(TOKENS_CSS_PATH, "utf-8");
const tokens = parseTokensCss(cssText);

test("tokens.css declares all core forest-and-sand palette, scale, radius, and motion tokens", () => {
  const required = [
    "--color-page",
    "--color-surface",
    "--color-surface-alt",
    "--color-border",
    "--color-border-strong",
    "--color-text",
    "--color-muted",
    "--color-primary",
    "--color-primary-hover",
    "--color-primary-soft",
    "--color-accent",
    "--color-accent-soft",
    "--color-accent-text",
    "--color-amber",
    "--color-amber-soft",
    "--color-success",
    "--color-danger",
    "--color-info",
    "--color-focus-ring",
    "--space-1",
    "--space-4",
    "--radius-xs",
    "--radius-sm",
    "--radius-md",
    "--font-sans",
    "--font-serif",
    "--text-xs",
    "--text-2xl",
    "--shadow-drawer",
    "--duration-fast",
    "--duration-normal",
  ];
  for (const name of required) {
    assert.ok(tokens[name], `Missing required token ${name} in tokens.css`);
  }
});

test("every declared text-on-surface (4.5:1) and large-text / UI-boundary (3.0:1) pair passes WCAG AA", () => {
  assert.ok(DECLARED_CONTRAST_PAIRS.length >= 25);
  for (const pair of DECLARED_CONTRAST_PAIRS) {
    const fgHex = tokens[pair.fg];
    const bgHex = tokens[pair.bg];
    assert.ok(fgHex, `Foreground token ${pair.fg} missing in tokens.css`);
    assert.ok(bgHex, `Background token ${pair.bg} missing in tokens.css`);

    const ratio = contrastRatio(fgHex, bgHex);
    assert.ok(
      ratio >= pair.minRatio,
      `Contrast failure on "${pair.label}" (${pair.fg}=${fgHex} on ${pair.bg}=${bgHex}): ` +
        `measured ${ratio.toFixed(2)}:1, required >= ${pair.minRatio}:1`
    );
  }
});

test("tokens.css contains zero gradients, zero backdrop-filter, and radii <= 6px", () => {
  assert.ok(!/gradient\s*\(/i.test(cssText), "tokens.css must not contain gradients");
  assert.ok(!/backdrop-filter/i.test(cssText), "tokens.css must not contain backdrop-filter");
  for (const key of ["--radius-xs", "--radius-sm", "--radius-md"]) {
    const px = Number.parseFloat(tokens[key]);
    assert.ok(px >= 2 && px <= 6, `${key} (${tokens[key]}) must stay within 2px–6px`);
  }
});
