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
# Lines matching any of these are stripped completely before persistence so owner
# names are never stored or returned in API responses.
_OWNER_LINE_PATTERN = re.compile(
    r"^\s*(?:(?:\d+[\.\)]\s*)|(?:[-*•]\s*))?"
    r"(?:"
    r"pattadh?ar\b"
    r"|patta\s*holder\b"
    r"|(?:(?:land|registered|joint|co-?)\s+)?owner(?:\s+name)?\b"
    r"|name\s+of\s+(?:the\s+)?(?:owner|pattadh?ar|patta\s*holder|holder|proprietor|land\s*owner)\b"
    r"|name\s*[:\-]"
    r"|(?:father'?s?|husband'?s?|guardian'?s?)\s+name\b"
    r"|proprietor\b"
    r"|பெயர்"
    r"|பட்டாதாரர்"
    r"|உரிமையாளர்"
    r")",
    re.IGNORECASE,
)


def redact_owner_lines(text: str) -> str:
    """Strip any line matching owner/pattadar/name-field patterns before persistence.

    Field extraction (survey number, area, classification, locality) should run on
    the unredacted text in memory; call this function before storing or returning
    any OCR text so owner names are never persisted.
    """
    if not text:
        return ""
    kept_lines = [line for line in text.splitlines() if not _OWNER_LINE_PATTERN.search(line)]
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
