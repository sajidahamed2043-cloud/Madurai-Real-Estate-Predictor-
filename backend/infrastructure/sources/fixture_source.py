"""Local text-fixture notice source for offline development and testing."""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import Optional

from .base import NoticeSource, RawNotice

SAMPLE_BANNER = "SAMPLE DATA - NOT AN OFFICIAL GOVERNMENT NOTICE"


def _parse_date(raw_value: str) -> Optional[datetime.date]:
    cleaned = raw_value.strip()
    if not cleaned:
        return None
    try:
        return datetime.date.fromisoformat(cleaned)
    except ValueError:
        return None


def _parse_fixture_file(path: Path) -> RawNotice:
    content = path.read_text(encoding="utf-8")
    all_lines = content.splitlines()
    # Check EVERY line (including '#' comment/header lines) BEFORE stripping anything.
    is_sample = any("sample data" in line.lower() for line in all_lines)

    headers: dict[str, str] = {}
    body_lines: list[str] = []
    in_body = False

    for line in all_lines:
        stripped = line.strip()
        if not in_body:
            if not stripped:
                continue
            if stripped.upper() == SAMPLE_BANNER or (
                stripped.startswith("#") and "sample data" in stripped.lower()
            ):
                continue
            if stripped == "---":
                in_body = True
                continue
            if ":" in line:
                key, value = line.split(":", 1)
                norm_key = key.strip().upper()
                if norm_key in {"TITLE", "SOURCE_URL", "SOURCE_NAME", "PUBLISHED_DATE"}:
                    headers[norm_key] = value.strip()
                    continue
            in_body = True
            body_lines.append(line)
        else:
            body_lines.append(line)

    title = headers.get("TITLE") or path.stem.replace("_", " ").title()
    source_url = headers.get("SOURCE_URL") or f"fixture://{path.name}"
    source_name = headers.get("SOURCE_NAME") or "fixture"
    published_date = _parse_date(headers.get("PUBLISHED_DATE", ""))
    raw_text = "\n".join(body_lines).strip() or content.strip()

    return RawNotice(
        title=title,
        source_url=source_url,
        raw_text=raw_text,
        source_name=source_name,
        published_date=published_date,
        is_sample=is_sample,
    )


class FixtureNoticeSource(NoticeSource):
    """Reads ``*.txt`` notice fixtures from a directory on disk."""

    def __init__(self, fixtures_dir: str | Path) -> None:
        self.fixtures_dir = Path(fixtures_dir)

    def fetch(self) -> list[RawNotice]:
        if not self.fixtures_dir.exists():
            raise FileNotFoundError(f"Fixtures directory not found: {self.fixtures_dir}")
        notices: list[RawNotice] = []
        for txt_path in sorted(self.fixtures_dir.glob("*.txt")):
            notices.append(_parse_fixture_file(txt_path))
        return notices
