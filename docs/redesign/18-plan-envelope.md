# Phase 13a-fix — TNCDBR 2019 Rule 35 Conditional Tables

Source PDF: `https://onlineppa.tn.gov.in/sites/default/files/2023-12/TNCDBR-2019.pdf` (Tamil Nadu Government Gazette Extraordinary No. 43, G.O. Ms. No. 18, **`2019-02-04`**).  
Local PDF (`docs/rules/TNCDBR-2019.pdf`) is **not committed** to git.  
All rows carry `page`, `table`, `document_date: "2019-02-04"`, and `verified: false`.

> Based on the 2019 text. Later amendments are not included.

## Table 35(1)(a) — Non-High-Rise ≤ 16 Dwellings (PDF pp. 32–33)

- **FSI:** `2.0` (Row D, p. 32)
- **Max height:** `cba` `12.0 m`, `ews` `9.0 m`, `other` `12.0 m` (Row B, p. 32)
- **Min road width:** `cba` `1.5 m`, `ews` `1.5 m`, `other` `3.0–6.0 m` (max 8 dwellings) / `>= 6.0 m` (max 16 dwellings) (Rows A & C, p. 32)
- **Front setback (FSB, p. 32 Row E(i)):** `cba` `1.5 m`, `ews` `1.0 m`, `other`: `<= 9.0 m` → `1.5 m`; `> 9–18 m` → `3.0 m`; `> 18–30.5 m` → `4.5 m`; `> 30.5 m` → `6.0 m`
- **Side setback (SSB, p. 33 Row E(ii)):** `cba`/`ews` `Nil`; `other`:
  - `height <= 7.0 m`: width `<= 9.0 m` → `1.0 m` (one side); `> 9.0 m` → `1.0 m` (either side)
  - `7.0 < height <= 12.0 m`: width `<= 6.0 m` → `1.0 m` (one side); `6.0 < width <= 9.0 m` → `1.5 m` (one side); `> 9.0 m` → `1.5 m` (either side)
- **Rear setback (RSB, p. 33 Row E(ii) Rear):** `cba`/`ews` `Nil`; `other`: `<= 7.0 m` → `Nil`; `7.0 < height <= 12.0 m` → `1.5 m`

## Table 35(1)(b) — Non-High-Rise > 16 Dwellings, height ≤ 18.30 m (PDF pp. 33–34)

- **Min road width:** `9.0 m`; **Max height:** `18.30 m`; **FSI:** `2.0` (Rows A–C, p. 33)
- **Front setback (FSB, p. 33 Row D(i)):** `9.0–18.0 m` → `3.0 m`; `> 18.0–30.5 m` → `4.5 m`; `> 30.5 m` → `6.0 m`
- **Side & Rear setback (SSB/RSB, p. 34 Row D(ii)):** `cba` `Nil`; `other`: `<= 7.0 m` → `1.0 m`; `> 7–12 m` → `1.5 m`; `> 12–16.0 m` → `2.5 m`; `> 16–18.30 m` → `3.0 m`

## Worked Examples to Check Against the PDF

1. **Table 35(1)(a) (pp. 32–33):** `40 × 60 ft` (`12.19 × 18.29 m`), `other`, `30 ft` road (`9.14 m`), `6.5 m` height, `1` dwelling → FSB **`3.00 m`** (`9.84 ft`), SSB **`1.00 m` both sides**, RSB **`0.00 m`**, FSI **`2.0`** (`4,800 sq ft`).
2. **Table 35(1)(b) (pp. 33–34):** `60 × 80 ft`, `other`, `39.37 ft` road (`12.00 m`), `14.0 m` height, `20` dwellings → FSB **`3.00 m`**, SSB/RSB **`2.50 m`** both sides & rear, FSI **`2.0`**.


## Browser Sign-Off (on `e82fa4c`)

- **Passed (user-verified):** `#plan` `40 × 60 ft` example matched (`1,677.18 sq ft` buildable footprint).

## Hardening Backlog

- Header tabs scroll and hide **Verify** at about `950 px` viewport width.
