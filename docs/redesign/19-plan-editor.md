# Phase 13b — Room Editor, Area/Cost Summary & Export (`#plan`)

Branch: `feature/plan-editor` (branched from `main` @ `2c37da0` after merging Phase 13a `feature/plan-envelope`).

## Audit (Step 1)

- `PlanView.jsx` holds `form`, `fieldErrors`, `loading`, `error`, and `result` in local state; `App.jsx` keeps visited views mounted so tab switching preserves state.
- Moving `PlanView` behind `React.lazy(() => import("./plan/PlanView"))` emits the entire Plan view + room editor into its own lazy chunk, so the **main JS chunk shrinks** instead of growing.
- Changing the plot/envelope form updates `result` without clearing `rooms` — rooms stay intact and are re-flagged automatically against the new buildable rectangle.

## What Was Built (Step 2)

- **Room editor (`roomEditorLogic.js` + `RoomEditorSection.jsx`):** add rectangular rooms (`name`, `width`, `depth`, `x`, `y` ft) per floor up to `floors`; drag to move with `0.5 ft` snapping; arrow keys (`0.5 ft` step) move the selected room; edit and delete strictly by form (no mouse required).
- **Flagging (never silent):** rooms overlapping (interior only; touching edges allowed) or leaving the buildable rectangle are flagged in plain words. Rooms are never moved or resized silently.
- **Summary vs FSI:** per-floor room area, footprint used, total built-up area (*"Built-up area is counted here as the sum of room areas (walls and stairs not included)."*), and plain `"Over the limit"` status against `floor_area_limit_sqft`.
- **Cost:** `built-up area × user-entered rate per sq ft` (no default rate), labelled `"rough estimate from your rate"`.
- **Export:** standalone SVG download (keeping `"Preliminary check, not an approval"` and `"Based on the 2019 text. Later amendments are not included."`) and strictly validated JSON save/load.

## Two-Room Browser Verification Example

1. Open `http://localhost:5173/#plan` (with backend running against a temp copy of `dev.db`).
2. Click **Fill with a sample plot** (`40 × 60 ft`, `other`, `30 ft` road, `2` floors, `6.5 m` height) → **Compute buildable envelope**.
   - Expected buildable footprint: **`1,677.18 sq ft`**; FSI limit: **`4,800.00 sq ft`**.
3. On **Floor 1**, add **Room 1**: `Hall`, `12 × 15 ft` at `(0, 0)` → area **`180 sq ft`**.
4. Add **Room 2**: `Bedroom`, `10 × 12 ft` at `(12, 0)` (touching edge) → area **`120 sq ft`**, **no overlap flag**.
   - Total built-up area: **`300 sq ft`** (`Within FSI limit`).
5. Move `Bedroom` left with `ArrowLeft` (or form `x = 11.5`) → **both** rooms flag overlap in plain words.
6. Enter rate **`2500`** → rough estimate **`₹7,50,000`**.
7. Click **Download SVG** (check disclaimer & 2019 note inside file) and **Save JSON** / **Load JSON** (confirm both rooms reload cleanly).
