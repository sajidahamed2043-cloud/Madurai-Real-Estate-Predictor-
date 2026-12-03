"""Generate an offline HTML verification checklist for all 52 Madurai reference landmarks.

Usage (from project root):
    python scripts/landmark_check.py

Reads ``LANDMARK_REGISTRY`` from ``backend/app/services/landmark_names.py`` and writes
``docs/landmark_check.html`` with Google Maps pin and name-search links for manual
spot-checking. Does not modify any model, API, or reference coordinate files.
"""

from __future__ import annotations

import html
import sys
from pathlib import Path
from urllib.parse import quote_plus

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for _path in (ROOT_DIR, BACKEND_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from app.services.landmark_names import LANDMARK_REGISTRY  # noqa: E402

OUTPUT_PATH = ROOT_DIR / "docs" / "landmark_check.html"

CATEGORY_ORDER: tuple[str, ...] = (
    "hospital",
    "school",
    "city_centre",
    "bus_stand",
    "railway",
    "commercial_hub",
    "main_road",
)


def _iter_ordered_landmarks():
    ordered_cats = list(CATEGORY_ORDER) + [
        c for c in LANDMARK_REGISTRY.keys() if c not in CATEGORY_ORDER
    ]
    index = 0
    for category in ordered_cats:
        if category not in LANDMARK_REGISTRY:
            continue
        named_items, _ = LANDMARK_REGISTRY[category]
        for lm in named_items:
            index += 1
            yield index, category, lm


def build_html() -> str:
    rows_html: list[str] = []
    total = 0
    for idx, category, lm in _iter_ordered_landmarks():
        total = idx
        lat_str = f"{lm.latitude:.4f}"
        lon_str = f"{lm.longitude:.4f}"
        pin_url = f"https://www.google.com/maps/search/?api=1&query={lat_str},{lon_str}"
        search_query = quote_plus(f"{lm.name} Madurai")
        search_url = f"https://www.google.com/maps/search/?api=1&query={search_query}"

        rows_html.append(
            "      <tr>\n"
            f"        <td class=\"num\">{idx}</td>\n"
            f"        <td><code>{html.escape(category)}</code></td>\n"
            f"        <td>{html.escape(lm.name)}</td>\n"
            f"        <td class=\"num\">{lat_str}</td>\n"
            f"        <td class=\"num\">{lon_str}</td>\n"
            f"        <td><a href=\"{html.escape(pin_url)}\" target=\"_blank\" rel=\"noopener noreferrer\">Map pin</a></td>\n"
            f"        <td><a href=\"{html.escape(search_url)}\" target=\"_blank\" rel=\"noopener noreferrer\">Search by name</a></td>\n"
            "        <td class=\"notes\"></td>\n"
            "      </tr>"
        )

    rows_block = "\n".join(rows_html)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Madurai Reference Landmarks — Verification Checklist ({total} points)</title>
  <style>
    :root {{
      color-scheme: light dark;
      --bg: #ffffff;
      --fg: #111827;
      --muted: #4b5563;
      --border: #d1d5db;
      --header-bg: #f3f4f6;
      --row-alt: #f9fafb;
      --link: #1d4ed8;
      --code-bg: #f3f4f6;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: #0f172a;
        --fg: #f1f5f9;
        --muted: #94a3b8;
        --border: #334155;
        --header-bg: #1e293b;
        --row-alt: #131c31;
        --link: #60a5fa;
        --code-bg: #1e293b;
      }}
    }}
    body {{
      margin: 0;
      padding: 1.5rem;
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background-color: var(--bg);
      color: var(--fg);
      line-height: 1.45;
    }}
    h1 {{
      margin: 0 0 0.35rem;
      font-size: 1.35rem;
    }}
    p {{
      margin: 0 0 1rem;
      color: var(--muted);
      font-size: 0.9rem;
    }}
    .table-wrap {{
      overflow-x: auto;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.875rem;
    }}
    th, td {{
      border: 1px solid var(--border);
      padding: 0.5rem 0.65rem;
      text-align: left;
      vertical-align: top;
    }}
    thead th {{
      background-color: var(--header-bg);
      position: sticky;
      top: 0;
      font-weight: 600;
    }}
    tbody tr:nth-child(even) {{
      background-color: var(--row-alt);
    }}
    td.num {{
      text-align: right;
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
    }}
    td.notes {{
      min-width: 180px;
    }}
    code {{
      background-color: var(--code-bg);
      padding: 0.1rem 0.35rem;
      border-radius: 4px;
      font-size: 0.82rem;
    }}
    a {{
      color: var(--link);
      white-space: nowrap;
    }}
  </style>
</head>
<body>
  <h1>Madurai Reference Landmarks — Verification Checklist ({total} points)</h1>
  <p>
    Sorted: <code>hospital</code>, <code>school</code>, then remaining categories.
    Compare each coordinate pin against the named landmark in Madurai.
    Regenerate via <code>python scripts/landmark_check.py</code>.
  </p>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>#</th>
          <th>Category</th>
          <th>Name</th>
          <th>Lat</th>
          <th>Lon</th>
          <th>Map pin</th>
          <th>Search by name</th>
          <th>Correct name / notes</th>
        </tr>
      </thead>
      <tbody>
{rows_block}
      </tbody>
    </table>
  </div>
</body>
</html>
"""


def main() -> int:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    html_text = build_html()
    OUTPUT_PATH.write_text(html_text, encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH} ({len(html_text)} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
