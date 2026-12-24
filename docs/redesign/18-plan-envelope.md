# Phase 13a — Preliminary House Plan Envelope (`#plan`)

Branch: `feature/plan-envelope` (branched from `main` @ `64ee7f9` after merging Phase 12 `feature/price-3d`).

## Step 1 — Official TNCDBR 2019 Rule Research Table

Per strict policy, **no numeric value was filled from memory or blogs**. Every rule entry in `config.yaml` (`plan_rules`) is intentionally left `null` with `verified: false` until confirmed directly from official `gov.in` / `nic.in` statutory PDF text.

| Rule Key | Configured Value | Official Portal URL | Rule / Table Ref | As Of | Verified | Notes |
|---|---|---|---|---|---|---|
| `front_setback_ft` | `null` | `https://dtcp.tn.gov.in` | TNCDBR 2019 Rule 35 | `2026-12-24` | `false` | Official non-high-rise PDF table not verified in this session |
| `rear_setback_ft` | `null` | `https://dtcp.tn.gov.in` | TNCDBR 2019 Rule 35 | `2026-12-24` | `false` | Official non-high-rise PDF table not verified in this session |
| `side_setback_ft` | `null` | `https://dtcp.tn.gov.in` | TNCDBR 2019 Rule 35 | `2026-12-24` | `false` | Official non-high-rise PDF table not verified in this session |
| `max_fsi` | `null` | `https://chennaicorporation.gov.in` | TNCDBR 2019 Rule 35 | `2026-12-24` | `false` | Official base FSI table not verified from PDF |
| `max_coverage_pct` | `null` | `https://dtcp.tn.gov.in` | TNCDBR 2019 Rule 35 | `2026-12-24` | `false` | Official coverage cap not verified from PDF |
| `max_height_ft` | `null` | `https://dtcp.tn.gov.in` | TNCDBR 2019 Rule 35 | `2026-12-24` | `false` | Official height cap not verified from PDF |

## Worked Example (Check by Hand)

Plot: **`40 ft × 60 ft`**, road on **south** edge (`30 ft` road), **`2` floors**, user-entered setbacks: **front `10 ft`, rear `5 ft`, left `5 ft`, right `5 ft`**:
- Plot area = `40 × 60` = **`2,400.00 sq ft`**
- Buildable width = `40 - 5 - 5` = **`30.00 ft`**
- Buildable depth = `60 - 10 - 5` = **`45.00 ft`**
- Buildable footprint = `30 × 45` = **`1,350.00 sq ft`** (`entered by you`)
- Projected floor area (`2` floors) = `1,350 × 2` = **`2,700.00 sq ft`**
- Floor area limit (FSI) = **`rule not configured`** (`null` — never assumed zero)

## Manual Verification Steps

1. Open `http://localhost:5173/#plan` (with backend running against a temp copy of `dev.db`).
2. Confirm form starts empty (no silent defaults), disclaimer is visible, and `"Rectangular plots only"` is shown.
3. Click **Fill with a sample plot** → **Compute buildable envelope** → verify `2,400 sq ft` plot area, `1,350 sq ft` (`30 × 45 ft`) buildable footprint (`entered by you`), `"rule not configured"` for FSI, scaled 2D SVG with road on south edge and `"North not assumed"`.
4. Clear one setback and submit → verify `"rule not configured"` message (never assumes zero).
5. Enter setbacks exceeding `40 × 60` → verify plain error message and no buildable rectangle drawn.
