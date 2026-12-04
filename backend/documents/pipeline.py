"""HTTP-API pipeline helpers for patta/chitta document OCR, fuzzy locality matching, and PDF rendering.

Reuses ``backend.documents.ocr``, ``backend.documents.fields``, and ``backend.documents.compare``
without altering the existing CLI workflow.
"""

from __future__ import annotations

import re
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping, Optional

from rapidfuzz import fuzz

from .compare import compare_fields
from .fields import (
    extract_all_fields,
    extract_locality,
    load_locality_aliases,
    parse_area_string,
)
from .ocr import SUPPORTED_IMAGE_EXTENSIONS, extract_text, redact_owner_lines

SUPPORTED_UPLOAD_EXTENSIONS: frozenset[str] = SUPPORTED_IMAGE_EXTENSIONS | {".pdf"}
DEFAULT_FUZZY_LOCALITY_THRESHOLD: float = 80.0

_LABELED_LOCALITY_PATTERN = re.compile(
    r"(?:village|locality|area|ward|town|place)\s*[:\-]\s*([A-Za-z0-9.\s]{3,48})",
    re.IGNORECASE,
)
_TOKEN_CLEAN_RE = re.compile(r"[^A-Za-z0-9.\s]")


@dataclass(frozen=True)
class LocalityMatchResult:
    """Outcome of exact-alias or fuzzy locality matching against Madurai's 18 localities."""

    locality_name: Optional[str]
    score: float  # 0.0 to 100.0
    method: str  # "exact" | "fuzzy" | "none"


def _normalize_for_fuzzy(text: str) -> str:
    cleaned = _TOKEN_CLEAN_RE.sub(" ", text).lower()
    return " ".join(cleaned.split())


def _extract_candidate_phrases(text: str) -> list[str]:
    """Generate candidate phrases from labeled locality lines and word n-grams."""
    candidates: list[str] = []
    seen: set[str] = set()

    def _add(phrase: str) -> None:
        norm = _normalize_for_fuzzy(phrase)
        if len(norm) >= 4 and norm not in seen:
            seen.add(norm)
            candidates.append(norm)

    # 1. Explicit Village/Locality/Area labeled spans (split on comma/newline)
    for match in _LABELED_LOCALITY_PATTERN.finditer(text):
        raw_span = match.group(1).splitlines()[0]
        for chunk in re.split(r"[,;/]", raw_span):
            _add(chunk)
            words = _normalize_for_fuzzy(chunk).split()
            for n in (1, 2, 3):
                for i in range(max(0, len(words) - n + 1)):
                    _add(" ".join(words[i : i + n]))

    # 2. General 1-, 2-, and 3-word n-grams across each line
    for line in text.splitlines():
        words = _normalize_for_fuzzy(line).split()
        for n in (1, 2, 3):
            for i in range(max(0, len(words) - n + 1)):
                _add(" ".join(words[i : i + n]))

    return candidates


def match_locality_fuzzy(
    text: str,
    *,
    threshold: float = DEFAULT_FUZZY_LOCALITY_THRESHOLD,
    aliases_path: str | Path | None = None,
) -> LocalityMatchResult:
    """Match a Madurai locality using exact alias lookup first, then RapidFuzz fallback.

    Does not modify ``fields.extract_locality()``. Returns ``locality_name=None``
    when the best fuzzy score is strictly below ``threshold``.
    """
    if not text or not text.strip():
        return LocalityMatchResult(locality_name=None, score=0.0, method="none")

    aliases_map = load_locality_aliases(aliases_path)

    # 1. Exact alias match (reusing existing fields.extract_locality)
    exact = extract_locality(text, aliases=aliases_map)
    if exact is not None:
        return LocalityMatchResult(locality_name=exact, score=100.0, method="exact")

    # 2. Fuzzy fallback against canonical names and aliases
    targets: list[tuple[str, str]] = []
    for canonical, alias_list in aliases_map.items():
        targets.append((canonical, _normalize_for_fuzzy(canonical)))
        for alias in alias_list:
            norm_alias = _normalize_for_fuzzy(alias)
            if len(norm_alias) >= 4:
                targets.append((canonical, norm_alias))

    candidates = _extract_candidate_phrases(text)
    best_canonical: Optional[str] = None
    best_score: float = 0.0

    for candidate in candidates:
        for canonical, target_norm in targets:
            score = float(fuzz.ratio(candidate, target_norm))
            if score > best_score:
                best_score = score
                best_canonical = canonical

    if best_canonical is not None and best_score >= threshold:
        return LocalityMatchResult(
            locality_name=best_canonical,
            score=round(best_score, 2),
            method="fuzzy",
        )

    return LocalityMatchResult(
        locality_name=None,
        score=round(best_score, 2),
        method="none",
    )


@lru_cache(maxsize=1)
def pdf_support_available() -> bool:
    """Return True if ``pymupdf`` can be imported and loaded on this machine."""
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return False
    return True


def render_pdf_first_page_to_png(
    pdf_bytes: bytes,
    output_path: Path,
    *,
    dpi: int = 200,
) -> Path:
    """Render page 0 of a PDF byte payload to a PNG file using PyMuPDF."""
    if not pdf_bytes:
        raise ValueError("Uploaded PDF file is empty.")
    try:
        import pymupdf
    except ImportError as exc:
        raise RuntimeError(
            "PDF support is unavailable on this machine, please upload a PNG or JPG."
        ) from exc

    try:
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise ValueError(f"Uploaded file is not a valid PDF: {exc}") from exc

    try:
        if len(doc) == 0:
            raise ValueError("Uploaded PDF has no pages.")
        page = doc[0]
        pixmap = page.get_pixmap(dpi=dpi)
        pixmap.save(str(output_path))
    finally:
        doc.close()

    return output_path


def extract_text_from_upload(
    file_bytes: bytes,
    filename: str,
    *,
    lang: str = "eng",
    config_path: str | Path | None = None,
) -> str:
    """Run OCR on uploaded image or PDF bytes via the existing ``extract_text()`` helper.

    For PDFs, renders the first page to a temporary PNG with PyMuPDF before calling
    ``extract_text()``.
    """
    if not file_bytes:
        raise ValueError("Uploaded file is empty.")

    suffix = Path(filename or "").suffix.lower()
    if suffix not in SUPPORTED_UPLOAD_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{suffix or filename}'. "
            f"Allowed extensions: {', '.join(sorted(SUPPORTED_UPLOAD_EXTENSIONS))}."
        )

    with tempfile.TemporaryDirectory(prefix="patta_ocr_") as tmpdir:
        tmp_path = Path(tmpdir)
        if suffix == ".pdf":
            png_path = render_pdf_first_page_to_png(file_bytes, tmp_path / "page1.png")
            return extract_text(png_path, lang=lang, config_path=config_path)

        img_path = tmp_path / f"upload{suffix}"
        img_path.write_bytes(file_bytes)
        return extract_text(img_path, lang=lang, config_path=config_path)


def compute_extraction_confidence(
    *,
    survey_number: Optional[str],
    area: Optional[tuple[float, str]],
    land_classification: Optional[str],
    locality_match: LocalityMatchResult,
) -> float:
    """Compute a 0.0-1.0 confidence score across the four extracted patta/chitta fields."""
    points = 0.0
    if survey_number:
        points += 1.0
    if area is not None:
        points += 1.0
    if land_classification and land_classification != "unknown":
        points += 1.0
    if locality_match.locality_name is not None:
        points += max(0.0, min(1.0, locality_match.score / 100.0))
    return round(points / 4.0, 2)


def run_document_extraction(
    raw_ocr_text: str,
    *,
    fuzzy_threshold: float = DEFAULT_FUZZY_LOCALITY_THRESHOLD,
    user_entries: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """Extract fields from unredacted OCR text, then redact owner lines for storage.

    Returns extracted values, fuzzy locality match details, confidence score,
    redacted OCR text, and optional non-blocking comparison warnings.
    """
    # Extract on UNREDACTED text so field extraction is never disrupted.
    extracted = extract_all_fields(raw_ocr_text)
    locality_match = match_locality_fuzzy(raw_ocr_text, threshold=fuzzy_threshold)

    area_tuple = extracted.get("area")
    area_value = float(area_tuple[0]) if area_tuple is not None else None
    area_unit = str(area_tuple[1]) if area_tuple is not None else None
    survey_number = extracted.get("survey_number")
    land_classification = extracted.get("classification")

    confidence = compute_extraction_confidence(
        survey_number=survey_number,
        area=area_tuple,
        land_classification=land_classification,
        locality_match=locality_match,
    )

    # Redact owner/pattadar/name lines BEFORE any persistence or API response.
    redacted_text = redact_owner_lines(raw_ocr_text)

    # Optional non-blocking comparison against user-entered valuation fields.
    warnings: list[str] = []
    if user_entries:
        normalized_user: dict[str, Any] = {}
        for key, val in user_entries.items():
            if val is None or (isinstance(val, str) and not val.strip()):
                continue
            if key == "area" and isinstance(val, str):
                parsed = parse_area_string(val)
                normalized_user[key] = parsed if parsed is not None else val
            else:
                normalized_user[key] = val

        if normalized_user:
            extracted_for_compare = {
                "locality": locality_match.locality_name,
                "survey_number": survey_number,
                "area": area_tuple,
                "classification": land_classification,
            }
            for chk in compare_fields(extracted_for_compare, normalized_user):
                if chk.status in ("mismatch", "unit_mismatch"):
                    warnings.append(
                        f"{chk.field} {chk.status}: document has {chk.extracted!r}, "
                        f"user entered {chk.entered!r}"
                    )

    return {
        "locality_name": locality_match.locality_name,
        "locality_match_score": locality_match.score,
        "locality_match_method": locality_match.method,
        "survey_number": survey_number,
        "extracted_area_value": area_value,
        "extracted_area_unit": area_unit,
        "land_classification": land_classification,
        "extraction_confidence": confidence,
        "redacted_ocr_text": redacted_text,
        "validation_warnings": warnings,
    }
