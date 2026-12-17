# Design System & Survey-Sheet Visual Foundation (`05-design-system.md`)

**Date:** 2026-12-17
**Branch:** `feature/design-system`
**Scope:** Audit of `frontend/src/styles.css` & JSX visual patterns, new `frontend/src/styles/tokens.css`, `ui-*` primitives in `frontend/src/ui/`, restyled `EvidenceBadge` and `RequestStates`, dev-only `#styleguide` page (tree-shaken from production builds), and `node --test` WCAG 2.1 contrast enforcement. Zero backend or database changes.

---

## 1. Read-Only Audit of `frontend/src/styles.css` & JSX (`STEP 0`)

### 1a. Existing Stylesheet Baseline
- **Size:** `2,836` lines in `frontend/src/styles.css` (`29` `:root` custom properties; `0` hardcoded hex/rgb values outside `:root`).
- **Fonts:** Only `2` `font-family` declarations (`inherit` at L495, `ui-monospace` at L2835) — relied on Tailwind's base stack without a formal type scale or serif display role.
- **Border Radii (`79` declarations across 8 inconsistent sizes):** `6px` (`37`), `8px` (`16`), `999px` pill (`14`), `4px` (`5`), `10px` (`3`), `3px` (`2`), `12px` (`1`), `50%` (`1`).
- **Shadows (`10` usages across 4 tokens):** `--shadow-sm` on 6 card/badge selectors, `--shadow-map`, `--shadow-overlay`, and `--pin-shadow`.

### 1b. Forbidden & Flagged Pattern Inventory

| Forbidden / Flagged Pattern | Count | Locations (`file:line`) | Disposition |
|---|---|---|---|
| Gradients (`linear-gradient`, `radial-gradient`, `bg-gradient`) | **0** | None | Clean; guarded in `tokensContrast.test.js`. |
| Glass / Blur (`backdrop-filter`, `filter: blur`, `backdrop-blur`) | **0** | None | Clean; guarded in `tokensContrast.test.js`. |
| Coloured Glows (`glow`) | **0** | None | Clean. |
| Pill-everything styling (`border-radius: 999px` / `rounded-full`) | **16** | `HealthBadge.jsx:57,60`; `styles.css:228,448,917,944,1023,1125,1262,1348,1565,1639,1906,2120,2264,2778` | New `tokens.css` caps radii at `2px`–`6px`; `EvidenceBadge` & `RequestStates` moved off `999px` to `2px`–`4px`. Remaining legacy screen pills retire in Phases 4–7. |
| Unicode glyph / OS-emoji-prone symbols (`↗`, `▼`, `▲`, `↻`, `✓`, `←`, `→`) | **17** | `EvidenceKey.jsx:20` (×2); `HealthBadge.jsx:101`; `NoticesPanel.jsx:651,889,1127,1138,1160(×2),1472,1483`; `ScreeningChecklist.jsx:12,217`; `SidePanelLocality.jsx:166,176`; `ValuationReport.jsx:30`; `useParcelLocationForm.js:113` | `NoticesPanel.jsx:651` (`↗`) renders as a blue emoji square on Windows 11. New `<Icon />` provides 15 stroke SVGs so Phases 3–7 replace all glyph arrows/checks cleanly. |
| Multiple card drop-shadows | **6** | `styles.css:100,425,820,2237,2357,2545` | Mapped `--shadow-sm: none`; new `ui-*` system uses `--shadow-drawer` strictly on `<Drawer />`. |

### 1c. Most-Repeated UI Patterns Across Components

| Pattern Family | Distinct Legacy Classes in `styles.css` | Covered By New `src/ui/` Primitive |
|---|---|---|
| Buttons & icon actions | **16** (`.btn-primary`, `.btn-secondary`, `.btn-confirm`, `.btn-reject`, `.btn-reset-sm`, `.tab-button`, etc.) | `Button` (`primary`, `secondary`, `quiet`, `danger`, `sm`/`md`/`lg`, `loading`) + `IconButton` |
| Cards, boxes & sections | **18** (`.panel-card`, `.metric-card`, `.notices-card`, `.project-card`, `.three-way-box`, etc.) | `Card` / `Section` + `Stat` (with `headline` serif variant) + `KeyValueList` + `Divider` |
| Badges & provenance chips | **13** (`.evidence-badge`, `.verdict-badge`, `.reliability-chip`, `.review-status-badge`, `.zone-chip`, etc.) | `Badge` (`neutral`, `success`, `warning`, `danger`, `info`) + restyled `EvidenceBadge` (14 kinds with shape markers) |
| Form fields & toggles | **3+** (`.form-field`, `.form-grid`, raw `<input>`, `<select>`, checkboxes, pill filters) | `Field`, `TextInput`, `NumberInput` (with unit suffix), `Select`, `Checkbox`, `Switch`, `SegmentedControl` |
| Navigation & sub-tabs | **2+** (`.tab-bar` wrapping to 2 rows at 1366px, scenario cards) | `Tabs` (keyboard-accessible roving tabindex, never wraps, horizontal scroll) |
| Data tables | **4** (`.data-table`, `.comparables-table` overflowing 2-col cards at 1366px) | `DataTable` (sticky header, right-aligned tabular numeric columns, dedicated scroll container, empty slot) |
| Overlays & panels | **2** (`SidePanelLocality`, inline 24-field override expansion) | `Drawer` (right slide-over, focus trap, `Escape` to close, restores focus) |

---

## 2. Token Architecture & Palette Adjustments (`frontend/src/styles/tokens.css`)

All six starting Forest & Sand hex values were **preserved verbatim**:
- `--color-page: #F6F1E7`
- `--color-surface: #FFFFFF`
- `--color-border: #E2D9C8` *(decorative hairline dividers)*
- `--color-text: #26221C`
- `--color-muted: #6B6358` *(passes ≥ 4.85:1 across `#FFFFFF`, `#F6F1E7`, and `#EFE8D9` — required zero alteration)*
- `--color-primary: #1F6F54`
- `--color-accent: #C4622D`

**Two contrast-driven companion tokens added (without altering the starting hexes):**
1. **`--color-accent-text: #9E471B`** — Because `#C4622D` measures `4.09:1` on `#FFFFFF` and `3.63:1` on `#F6F1E7` (passing `3.0:1` for ≥ 24px large figures and graphical accents, but below `4.5:1` for normal body text), `--color-accent` is restricted to ≥ 24px figures while `--color-accent-text` (`#9E471B`, ≥ `5.03:1` on all surfaces) is used for normal-size terracotta text and rule-based badges.
2. **`--color-border-strong: #7E7568`** — Because decorative `--color-border` (`#E2D9C8`) is `1.38:1` on white, interactive form controls, buttons, and dashed unverified badges use `--color-border-strong` (`#7E7568`, `3.72:1`–`4.53:1` across all surfaces) to satisfy WCAG 1.4.11 (`≥ 3.0:1`).

---

## 3. Measured WCAG 2.1 Contrast Table (`32` Enforced Pairs)

Verified automatically by `frontend/src/styles/__tests__/tokensContrast.test.js` (`npm run test:unit`):

| # | Pair Description | Foreground Token (`Hex`) | Background Token (`Hex`) | Measured Ratio | Required | Result |
|---|---|---|---|---|---|---|
| 1 | Primary text on page | `--color-text` (`#26221C`) | `--color-page` (`#F6F1E7`) | **14.05:1** | 4.5:1 | PASS |
| 2 | Primary text on surface | `--color-text` (`#26221C`) | `--color-surface` (`#FFFFFF`) | **15.81:1** | 4.5:1 | PASS |
| 3 | Primary text on surface-alt | `--color-text` (`#26221C`) | `--color-surface-alt` (`#EFE8D9`) | **12.96:1** | 4.5:1 | PASS |
| 4 | Muted text on page | `--color-muted` (`#6B6358`) | `--color-page` (`#F6F1E7`) | **5.25:1** | 4.5:1 | PASS |
| 5 | Muted text on surface | `--color-muted` (`#6B6358`) | `--color-surface` (`#FFFFFF`) | **5.91:1** | 4.5:1 | PASS |
| 6 | Muted text on surface-alt | `--color-muted` (`#6B6358`) | `--color-surface-alt` (`#EFE8D9`) | **4.85:1** | 4.5:1 | PASS |
| 7 | On-primary text on primary button | `--color-on-primary` (`#FFFFFF`) | `--color-primary` (`#1F6F54`) | **6.07:1** | 4.5:1 | PASS |
| 8 | On-primary text on primary-hover | `--color-on-primary` (`#FFFFFF`) | `--color-primary-hover` (`#185A44`) | **8.12:1** | 4.5:1 | PASS |
| 9 | On-primary text on primary-pressed | `--color-on-primary` (`#FFFFFF`) | `--color-primary-pressed` (`#124634`) | **10.75:1** | 4.5:1 | PASS |
| 10 | Primary forest ink on surface | `--color-primary` (`#1F6F54`) | `--color-surface` (`#FFFFFF`) | **6.07:1** | 4.5:1 | PASS |
| 11 | Primary forest ink on page | `--color-primary` (`#1F6F54`) | `--color-page` (`#F6F1E7`) | **5.39:1** | 4.5:1 | PASS |
| 12 | Primary-text on primary-soft | `--color-primary-text` (`#14503C`) | `--color-primary-soft` (`#E3EFEA`) | **7.94:1** | 4.5:1 | PASS |
| 13 | Accent normal text on surface | `--color-accent-text` (`#9E471B`) | `--color-surface` (`#FFFFFF`) | **6.23:1** | 4.5:1 | PASS |
| 14 | Accent normal text on page | `--color-accent-text` (`#9E471B`) | `--color-page` (`#F6F1E7`) | **5.53:1** | 4.5:1 | PASS |
| 15 | Accent normal text on accent-soft | `--color-accent-text` (`#9E471B`) | `--color-accent-soft` (`#F5E4D8`) | **5.03:1** | 4.5:1 | PASS |
| 16 | Accent large headline figure on surface | `--color-accent` (`#C4622D`) | `--color-surface` (`#FFFFFF`) | **4.09:1** | 3.0:1 | PASS |
| 17 | Accent large headline figure on page | `--color-accent` (`#C4622D`) | `--color-page` (`#F6F1E7`) | **3.63:1** | 3.0:1 | PASS |
| 18 | Amber text on amber-soft badge | `--color-amber` (`#7A4A0B`) | `--color-amber-soft` (`#F6E3C3`) | **5.94:1** | 4.5:1 | PASS |
| 19 | Amber text on surface | `--color-amber` (`#7A4A0B`) | `--color-surface` (`#FFFFFF`) | **7.47:1** | 4.5:1 | PASS |
| 20 | Amber border on amber-soft (UI) | `--color-amber-border` (`#8F5B14`) | `--color-amber-soft` (`#F6E3C3`) | **4.43:1** | 3.0:1 | PASS |
| 21 | Success text on success-soft | `--color-success-text` (`#134B37`) | `--color-success-soft` (`#E1EFE9`) | **8.48:1** | 4.5:1 | PASS |
| 22 | Danger text on danger-soft | `--color-danger-text` (`#85221A`) | `--color-danger-soft` (`#F7E2DF`) | **7.54:1** | 4.5:1 | PASS |
| 23 | Danger text on surface | `--color-danger-text` (`#85221A`) | `--color-surface` (`#FFFFFF`) | **8.76:1** | 4.5:1 | PASS |
| 24 | On-danger text on danger button | `--color-on-danger` (`#FFFFFF`) | `--color-danger` (`#A62E24`) | **6.91:1** | 4.5:1 | PASS |
| 25 | On-danger text on danger-hover | `--color-on-danger` (`#FFFFFF`) | `--color-danger-hover` (`#8C251C`) | **8.77:1** | 4.5:1 | PASS |
| 26 | Info text on info-soft | `--color-info-text` (`#1D4352`) | `--color-info-soft` (`#E3EEF2`) | **8.99:1** | 4.5:1 | PASS |
| 27 | Strong control border on surface | `--color-border-strong` (`#7E7568`) | `--color-surface` (`#FFFFFF`) | **4.53:1** | 3.0:1 | PASS |
| 28 | Strong control border on page | `--color-border-strong` (`#7E7568`) | `--color-page` (`#F6F1E7`) | **4.03:1** | 3.0:1 | PASS |
| 29 | Strong control border on surface-alt | `--color-border-strong` (`#7E7568`) | `--color-surface-alt` (`#EFE8D9`) | **3.72:1** | 3.0:1 | PASS |
| 30 | Focus ring on page | `--color-focus-ring` (`#1F6F54`) | `--color-page` (`#F6F1E7`) | **5.39:1** | 3.0:1 | PASS |
| 31 | Focus ring on surface | `--color-focus-ring` (`#1F6F54`) | `--color-surface` (`#FFFFFF`) | **6.07:1** | 3.0:1 | PASS |
| 32 | Focus ring on surface-alt | `--color-focus-ring` (`#1F6F54`) | `--color-surface-alt` (`#EFE8D9`) | **4.97:1** | 3.0:1 | PASS |

---

## 4. Production Bundle Verification
- **Before this phase:** JS `453.04 kB` (`132.75 kB` gzip), CSS `62.59 kB` (`14.85 kB` gzip).
- **After this phase:** JS `460.47 kB` (`134.56 kB` gzip), CSS `85.35 kB` (`18.41 kB` gzip).
- **Dev-only style guide exclusion:** Confirmed `0` occurrences of `DEV_ONLY_STYLEGUIDE_SENTINEL_DO_NOT_SHIP`, `StyleGuidePage`, or `#styleguide` anywhere in `frontend/dist/`.
