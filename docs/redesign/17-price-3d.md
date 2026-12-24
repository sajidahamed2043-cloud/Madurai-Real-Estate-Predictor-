# Phase 12 — Explore 3D Price Columns

Branch: `feature/price-3d` (branched from `main` @ `f50e744` after merging `feature/verify-screen`).

## Step 1 — Audit Findings

- **State & filters in `ExploreView.jsx`:** `query`, `sortBy`, `bandId` live locally in `ExploreView`; `selectedLocality`, `matchedLocalityId`, and `focusRequest` are lifted in `App.jsx` so switching between **Map** and **3D columns** shares selection, filters, and the `LocalityDetailPanel`.
- **Fields from `/api/v1/localities`:** `locality_id`, `locality_name`, `zone_type`, `urban_rural`, `latitude`, `longitude`, `avg_price_per_sqft`, `parcel_count`, `provenance`.
- **Spatial span & closest centroid pair (18 localities in `dev.db`):**
  - Latitude range: `9.879° – 9.9635° N`
  - Longitude range: `78.067° – 78.1875° E`
  - Closest pair: **`Goripalayam <-> Tallakulam` = `676.1 m`** apart (with `cos(meanLat)` longitude scaling).
- **Lazy loading:** `PriceColumns3D` is loaded via `React.lazy(() => import("./PriceColumns3D"))` inside `<Price3DErrorBoundary>` + `<Suspense>` so `three` is emitted in its own chunk and never slows initial page load.

## Step 2 — Design & Overlap Handling

- **Switch:** `Map | 3D columns` segmented tab bar above the Explore frame (`Map` is the default).
- **Projection (`price3dLogic.js`):** Mean-centered local plane in kilometres (`+X` East scaled by `cos(meanLat)`, `-Z` North, `+Y` Up = price height).
- **Height:** Strictly proportional to `avg_price_per_sqft` starting from **zero** (`0 -> 0`, max height `5.5` units). No truncated axis.
- **Colour:** Reuses `getPriceBand(price, bands)` from `exploreLogic.js` (forest-to-terracotta tokens).
- **Ground & orientation:** Flat `#FFFFFF` plane with `#E2D9C8` hairline grid, `N ↑` marker at `-Z`, and rounded km scale bar (`computeScaleBarKm`).
- **Overlap prevention:** Column footprint half-width defaults to `0.22 km` (`0.44 km` width < `0.676 km` closest pair) and is further clamped to `minDistanceKm * 0.42`, leaving a guaranteed gap even between `Goripalayam` and `Tallakulam`. No floating permanent text labels clutter the canvas — hover/click shows a crisp tooltip with name and ₹/sq ft.
- **Performance & disposal:** Render-on-change only (no idle `requestAnimationFrame` loop), pixel ratio capped at `1.5`, full disposal of geometries, materials, textures, renderer, and listeners on unmount.
- **Keyboard route:** The shared locality list on the left is the keyboard route; selecting a row draws a dark `#26221C` `EdgesGeometry` highlight around its column.
- **Legend:** *"Height = average price per sq ft of synthetic training parcels, all land types. Positions are approximate centres."* paired with the amber synthetic badge.
- **Fallback:** Missing WebGL, failed chunk load (`Price3DErrorBoundary`), or `webglcontextlost` switches cleanly back to the 2D map with a plain message.

## Build Budget & Verification

| Metric | Post-merge `main` (`f50e744`) | `feature/price-3d` |
|---|---|---|
| Main JS chunk | `527.81 kB` | **`533.41 kB`** (`+5.60 kB`, budget `+6.00 kB`) |
| Lazy `three` chunk (`PriceColumns3D-*.js`) | — | **`551.89 kB`** (`137.98 kB` gzip) |
| CSS | `114.47 kB` | **`114.52 kB`** (`+0.05 kB`) |
| `npm run test:unit` | 95 passed | **99 passed** (`+4` in `price3dLogic.test.js`) |
| `scripts/smoke_test.py` | 13/13 | **13/13 passed** |

## Manual Screenshot Steps (3D / WebGL)

Start the backend (on a temp copy of `dev.db`) and Vite frontend, then open `http://localhost:5173/#explore` and capture:
1. Default `Map | 3D columns` switch on **Map**
2. Click **3D columns** and select a row (e.g. Simmakkal) to verify dark highlight outline + shared detail panel
3. Apply a price-band filter or search query in **3D columns**
4. Disable WebGL (or block `PriceColumns3D-*.js` in DevTools) to verify fallback message & automatic switch back to 2D map
5. Resize to `400 px` width to verify clean layout

Frame rate & load time: measure in DevTools Performance panel while dragging to orbit on the Dell 15 laptop (renders only on pointer/wheel/state change, so idle CPU is 0%).

## Browser Sign-Off (on `e7165f0`)

- **Passed (user-verified):** labels, selection, and exact legend token colours.
- **Not measured:** rotation frame rate, fallback state, and `400 px` viewport.

## Hardening Backlog

- Central labels are culled due to density, including the most expensive locality when unselected.
