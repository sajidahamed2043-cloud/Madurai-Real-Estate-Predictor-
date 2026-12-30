# Screen action audit

The layout and offline fixes from `fix/screen-audit` were merged into main before this follow-up. Browser checks below ran on `fix/screen-actions` with a temporary copy of the approved root `dev.db`. The two notices and OCR image used here said **FICTIONAL TEST ONLY**. No live portal was contacted. The portal button used a temporary API wrapper that returned 503 before the scraper; the generic API failure checks used the same wrapper.

| Screen | Action and error checks | Result |
| --- | --- | --- |
| Shell | Tour Next, Back, Skip; evidence drawer and data-mode pill; header navigation and status recheck | Worked. Only Madurai was available in the normal city selector. |
| Explore | Search, price band, sort, clear, locality Summary/Brief, map zoom, 3D columns/reset, project simulation; API 503 | Worked. Empty filter and API error appeared. Manually approved notice now says reviewer-approved and submitted link, including in Brief. |
| Valuate | Empty-form errors, sample estimate, result tabs, sensitivity table, context and overrides, report, back, map-pin link; API 503 | Worked. The browser timed out opening print, but a two-page PDF was produced; both pages were rendered and inspected. The generated test PDF was removed from the repository. |
| Compare | Empty two-plot and Budget Finder forms, sample compare and budget results, Clear, mode switch; API 503 | Worked. Field errors and server error appeared. |
| What-If | Empty locality, sample scenario, hypothetical distance error, exclude-existing toggle, hypothetical run; API 503 | Worked. Scenario assumptions stayed labelled. |
| Plan | Rectangular empty-form and sample envelope; room add/edit/delete, floor selection, typical and manual openings; furnished 3D views/toggles and image download; SVG/JSON export and JSON reload; traced corners, sides, road, room, tree, site edit/delete, undo/reset, JSON save/load and 2D/3D; API 503 | Worked. The 3D Floor 2 toggle was correctly disabled when that floor had no room. Exported traced JSON contained the room and tree, with no image data. |
| Verify | Optional fields, synthetic PNG OCR, reject, confirm all four fields, consistency comparison, Show on map; generic API 503 and Retry | Worked. Generic 503 now shows the server error instead of incorrectly saying OCR support is missing. |
| Data | Source and queue filters, sample-fixture toggle, empty notice-form errors, full text, stage two fictional notices, save locality, reject and approve with confirmation, project filter and simulation; portal 503 | Worked on the temporary copy. The portal POST was intercepted; no external request was made. Reviewer approval no longer displays the submitted URL as independently verified. |

All seven routes were checked at 1366 px and 400 px with the API, and at 400 px during a simulated API failure, with no document-level horizontal overflow. The earlier `fix/screen-audit` pass checked each route with the backend offline; Data disables the portal button in that state. Individual repeated instances of the same project action were not all clicked. Live portal behavior was deliberately not checked.
