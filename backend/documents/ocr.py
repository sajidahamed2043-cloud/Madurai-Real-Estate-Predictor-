"""Tesseract OCR wrapper for scanned patta/chitta land documents.

IMPORTANT DISCLAIMER:
This module performs OCR to validate INPUT CONSISTENCY between a user-uploaded document
and user-entered valuation fields. It does NOT verify document authenticity, legal title,
or ownership against official Tamil Nadu government registries.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Optional

import pytesseract
import yaml
from PIL import Image, UnidentifiedImageError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"
SUPPORTED_IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp", ".gif"}
)
_WINDOWS_DEFAULT_TESSERACT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")

# Patterns matching owner / pattadar / personal-name lines in patta/chitta OCR text.
# Allows leading OCR punctuation/brackets (e.g. '(', '[', '|', '{', quotes) and common
# OCR misreads of 'owner' / 'name' / 'pattadar'.
_OWNER_LINE_PATTERN = re.compile(
    r"^[\s\(\[\|\{\'\"`\-*•\d\.\):;,/]*"
    r"(?:"
    r"pattadh?ar\b"
    r"|patta\s*holder\b"
    r"|(?:(?:land|registered|joint|co-?)\s+)?[o0]w[nm][e3]r(?:\s+[nm]a[nm][e3c])?\b"
    r"|[nm]a[nm][e3c]\s+of\s+(?:the\s+)?(?:[o0]w[nm][e3]r|pattadh?ar|patta\s*holder|holder|proprietor|land\s*[o0]w[nm][e3]r)\b"
    r"|[nm]a[nm][e3c]\s*[:\-]"
    r"|(?:father'?s?|husband'?s?|guardian'?s?)\s+[nm]a[nm][e3c]\b"
    r"|proprietor\b"
    r"|பெயர்"
    r"|பட்டாதாரர்"
    r"|உரிமையாளர்"
    r")",
    re.IGNORECASE,
)


def redact_owner_lines(text: str) -> str:
    """Strip any line matching owner/pattadar/name-field patterns (plus table/next-line values).

    Defense-in-depth helper; the HTTP API no longer persists or returns OCR text at all.
    """
    if not text:
        return ""
    kept_lines: list[str] = []
    skip_next = False
    for line in text.splitlines():
        if skip_next:
            skip_next = False
            continue
        if _OWNER_LINE_PATTERN.search(line):
            # If the line ends with ':' or '|' (label-only line), also drop the next line.
            if re.search(r"[:|\-]\s*$", line):
                skip_next = True
            continue
        kept_lines.append(line)
    return "\n".join(kept_lines).strip()


def load_tesseract_cmd(config_path: str | Path | None = None) -> Optional[str]:
    """Resolve the Tesseract executable from config.yaml, PATH, or standard Windows install."""
    cfg_path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    if cfg_path.exists():
        raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        if isinstance(raw, dict):
            doc_cfg = raw.get("document_validation")
            if isinstance(doc_cfg, dict):
                configured = str(doc_cfg.get("tesseract_cmd", "") or "").strip()
                if configured:
                    return configured

    on_path = shutil.which("tesseract")
    if on_path:
        return on_path

    if _WINDOWS_DEFAULT_TESSERACT.is_file():
        return str(_WINDOWS_DEFAULT_TESSERACT)

    return None


def extract_text(
    image_path: str | Path,
    lang: str = "eng",
    config_path: str | Path | None = None,
) -> str:
    """Run Tesseract OCR on an image file and return extracted plain text.

    Raises:
        FileNotFoundError: If ``image_path`` does not exist.
        ValueError: If ``image_path`` is not a valid image file.
        RuntimeError: If Tesseract OCR cannot be located or executed.
    """
    path = Path(image_path)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Document image not found: {path}")

    if path.suffix.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
        raise ValueError(
            f"Unsupported document file '{path.name}'. "
            f"Expected an image file ({', '.join(sorted(SUPPORTED_IMAGE_EXTENSIONS))})."
        )

    try:
        with Image.open(path) as img:
            img.load()
            tesseract_cmd = load_tesseract_cmd(config_path)
            if tesseract_cmd:
                pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
            try:
                text = pytesseract.image_to_string(img, lang=lang)
            except pytesseract.TesseractNotFoundError as exc:
                raise RuntimeError(
                    "Tesseract OCR executable not found. Install Tesseract or set "
                    "document_validation.tesseract_cmd in config.yaml."
                ) from exc
    except UnidentifiedImageError as exc:
        raise ValueError(f"File is not a readable image: {path}") from exc

    return text.strip()
