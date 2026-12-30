# Screen audit follow-up

Status: historical partial audit on `fix/screen-audit`. The follow-up action checks are recorded in [screen-actions-audit.md](screen-actions-audit.md).
The API used a temporary copy of the approved `dev.db`. No live portal check or real notice was added.

| Check | Result |
| --- | --- |
| Explore, Valuate, Compare, What-If, Plan, Verify, Data routes at 400 px | Opened each route. A shared header caused page-level horizontal overflow; fixed by wrapping its utility controls. Rechecked Explore: document width matched viewport width. |
| The seven routes at 1366 px | Opened each route; document width matched viewport width. |
| Backend offline | Opened each route with the API stopped; global offline warning appeared. Valuate disabled estimate. Data's portal check stayed enabled; fixed and rechecked as disabled. |
| Data's offline empty state | Changed to say portal checks are unavailable while offline. |
| Data source labels | Existing Metro item displayed **News report (not official)**, distinct from seeded projects. |
| Portal check and Add a Real Notice | Not run: they would collect or add new real data, outside this task's data constraint. |
| Every other button and each screen's error state | Not yet checked individually. The route, layout and offline checks do not establish this requirement. |

Gates on this branch: 826 pytest, 136 frontend unit, smoke 13/13, goldens 15/15, build passed. Main chunk 492.59 kB. Root database SHA-256 unchanged at `124C0F521FF35EA4BAE2E8439937A4A246A24309CF570558630C53805418CB9C`.
