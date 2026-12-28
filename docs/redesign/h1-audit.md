# H1 audit in progress

Branch `feature/hardening`, based on merged main `fef2b1d`.

The API used a copied database at `city_data/h1-c67583cda1454a86a6a7c23046c7fc46/dev.db`. Servers started inside sandbox networking listened but timed out. Restarting both outside the sandbox allowed the in-app browser to load `http://localhost:5173` and report the API online.

Captured seven screens at widths 1366, 950 and 400, height 900, online and with the API stopped. Captures are viewport images, not full-page reviews. Full-page capture stalled after three files, so viewport captures replaced them. Navigation used Enter on tabs and the Data link. This does not establish full keyboard accessibility of every form or interaction.

## Findings

| Severity | Finding | Evidence and status |
| --- | --- | --- |
| High | Verify confirmation permits missing survey, locality and land classification | Server handler inspected. Endpoint regression tests and correction remain pending. |
| Medium | Narrow header clips tabs | Visually reproduced at 400 px. Wrap correction added, verification pending. |
| Medium | Data uses older rounded controls and error handling | Visually reproduced online and offline. Migration pending. |
| Medium | Data offline state says no portal URLs configured | Visually reproduced while the backend was stopped. |
| Medium | Large chunks | Last passing build reports main 521.47 kB and three 554.45 kB. Splitting work pending. |
| Unassessed | Culled 3D labels | Reported by owner. 3D scene and failure path have not been checked during H1. |
| Low | Comparison warning doubled backslash | Reported by owner. Reproduction and correction pending. |
| Low | Five expected fields versus four | Reported by owner. Reproduction and correction pending. |
| Low | Unused files and legacy client | References require a full import graph review before deletion. No files deleted. |
| Low | Zero-byte backend/dev.db | Confirmed file length is zero. References require review before removal. |

The online screenshots show suitable initial forms at all three widths, with the narrow navigation issue above. Offline screenshots show the global offline banner, paused valuation actions and a model information error. Form completion, result states, full tab order, 3D unavailable and all lower page content remain unverified.

No H1 all-gates run has been completed. Screenshots prefixed `audit-` and `offline-` are evidence from before the header correction. The correction was visually verified at 400 px in `header-fixed-400.png`; frontend unit tests passed 129/129 and the build passed with main chunk 521.47 kB. Full keyboard interaction and 3D failure verification remain pending.
