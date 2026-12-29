# H1 audit in progress

Branch `feature/hardening`, based on merged main `fef2b1d`.

The project owner reports that Data, Verify keyboard use, and both 3D views passed their browser checks on `feature/hardening`. This is the owner's reported verification. The agent's detailed keyboard coverage limits remain recorded below.

The API used a copied database at `city_data/h1-c67583cda1454a86a6a7c23046c7fc46/dev.db`. Servers started inside sandbox networking listened but timed out. Restarting both outside the sandbox allowed the in-app browser to load `http://localhost:5173` and report the API online.

Captured seven screens at widths 1366, 950 and 400, height 900, online and with the API stopped. Captures are viewport images, not full-page reviews. Full-page capture stalled after three files, so viewport captures replaced them. Navigation used Enter on tabs and the Data link. This does not establish full keyboard accessibility of every form or interaction.

## Findings

| Severity | Finding | Evidence and status |
| --- | --- | --- |
| High | Verify confirmation permits missing survey, locality and land classification | Fixed in 754df00 and ca5e1ec. Document/privacy tests passed 102; final all-gates verification pending. |
| Medium | Narrow header clips tabs | Fixed in 8297c84 and visually verified at 400 px. |
| Medium | Data uses older rounded controls and error handling | Shared HTTP client, shared buttons and token-based styling landed in 6a39239. Data opened at 400 px with the manual notice form visible. |
| Medium | Data offline state says no portal URLs configured | Fixed in 6a39239. After stopping the backend and reloading, Data displayed “Portal configuration unavailable.” |
| Medium | Large chunks | Fixed in c8e992a. Main fell from 521.47 to 489.84 kB. The old 554.45 kB Three.js chunk became a 366.68 kB renderer and 190.81 kB core. Data loads separately at 30.37 kB. |
| Medium | Culled 3D labels | 492ab98 bounds labels to the viewport and excludes offscreen anchors. Both 3D views rendered normally. With WebGL explicitly blocked, Explore selected Map and Plan selected 2D plan, each with feedback. |
| Low | Comparison warning doubled backslash | Fixed in b7e5ee1 by formatting field values directly. |
| Low | Five expected fields versus four | Fixed in b7e5ee1 by identifying the area unit in the completeness message. All checks remain active. |
| Low | Unused files and legacy client | Removed in 6a39239. ComparePlotsPanel, SimulatorPanel and MaduraiMap had no importers. Only MaduraiMap imported PinValuationPanel. The request regression test now exercises noticesApi.js. |
| Low | Zero-byte backend/dev.db | Open. The file is ignored and empty. Current default configuration points to the repository root and Alembic substitutes that absolute path. The historical creator is unverified. |
| Unassessed | Keyboard access through every form | Partial. At 400 px, focus was traced across all seven screens, primary sample actions and Budget Finder were submitted, Verify comparison fields accepted keystrokes, and the Data form showed its required-field errors after keyboard submission. Plan saved a room and door by keyboard. Verify upload, review and screening, imported-city valuation, and Data admin actions remain unverified by keyboard. |

The online screenshots show suitable initial forms at all three widths, with the narrow navigation issue above. Offline screenshots show the global offline banner, paused valuation actions and a model information error. Form completion, result states, full tab order, 3D unavailable and all lower page content remain unverified.

Screenshots prefixed `audit-` and `offline-` are evidence from before the header correction. `header-fixed-400.png` shows the corrected tabs and `data-migrated-400.png` shows the migrated Data view.

The final gates reported 826 pytest passes, 129 frontend unit passes, a successful production build, 13/13 smoke checks and 15/15 exact golden matches. Existing privacy assertions were kept. Area-only confirmation now has a 422 assertion, successful requests include every required field, and invalid-value requests include the other fields so they still exercise the intended validators. The smoke and golden scripts required no confirmation changes. The root database matched its recorded SHA-256 before and after.
