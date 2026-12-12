"""Offline paste-assisted ingestion for real infrastructure notices (no scraping, no network).

Sanitizes hand-copied notice blocks (stripping officer/signature/contact lines, phones, emails,
and body URLs), applies the existing relevance filter and project-type extractor, resolves
stage from configured keywords (routing zero or conflicting matches to review), links locality
via the shared RapidFuzz matcher + short-name guard (centroid-level only, no geocoding),
validates ``https://`` source URLs against blocked/placeholder hosts, flags non-official domains,
deduplicates in-batch and against existing ``infrastructure_notices``, writes CSV previews,
and stages PENDING ``NoticeRecord`` rows (``is_sample=False``) only when explicitly committed.
"""

from __future__ import annotations

import csv
import datetime
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Sequence

import yaml
from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
for _p in (PROJECT_ROOT, BACKEND_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app.models.locality import Locality  # noqa: E402
from backend.documents.pipeline import match_locality_fuzzy  # noqa: E402
from backend.infrastructure.config import (  # noqa: E402
    InfrastructureIntelligenceConfig,
    LiveScraperConfig,
    load_bridge_config,
    load_config,
    load_live_scraper_config,
)
from backend.infrastructure.extractor import (  # noqa: E402
    NoticeExtractor,
    compile_keyword_patterns,
    evaluate_notice_relevance,
    parse_notice_date,
)
from backend.infrastructure.models import NoticeRecord, VALID_STAGES  # noqa: E402
from backend.infrastructure.review_service import (  # noqa: E402
    NoticeValidationError,
    normalize_notice_title,
    parse_url_scheme_and_host,
    stage_pending_notice,
    validate_notice_url,
)

DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"
DEFAULT_OUT_DIR = PROJECT_ROOT / "data" / "external" / "exported"

HEADER_KEYS: frozenset[str] = frozenset(
    {"source_url", "source_name", "published_date", "locality_hint"}
)

READY_CSV_COLUMNS: tuple[str, ...] = (
    "title",
    "project_type",
    "stage",
    "locality",
    "published_date",
    "source_url",
    "source_name",
    "flags",
)

REVIEW_CSV_COLUMNS: tuple[str, ...] = (
    "notice_index",
    "project_type",
    "stage",
    "locality",
    "published_date",
    "source_url",
    "flags",
    "reason",
)

PROVENANCE_TAG = "pasted manually"

# Privacy scrubbing regexes
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_INDIAN_MOBILE_5_5_RE = re.compile(
    r"(?<!\d)(?:\+?91[\s\-]?|0)?[6-9]\d{4}[\s\-]?\d{5}(?!\d)"
)
_INDIAN_MOBILE_RE = re.compile(
    r"(?<!\d)(?:\+?91[\s\-]?|0)?[6-9]\d{2}[\s\-]?\d{3}[\s\-]?\d{4}(?!\d)"
)
_DASHED_PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d{2,5}[\s\-])+\d{4,8}(?!\d)")
_BARE_LONG_DIGITS_RE = re.compile(r"(?<!\d)\d{10,}(?!\d)")


class BlockedHostCommitError(NoticeValidationError):
    """Raised when ``--commit`` is attempted on input containing a blocked or placeholder host."""


@dataclass(frozen=True)
class NoticePasteConfig:
    default_source_name: str
    fuzzy_locality_threshold: float
    short_locality_max_chars: int
    short_locality_fuzzy_threshold: float
    max_summary_chars: int
    max_raw_text_chars: int
    min_summary_chars: int
    min_title_chars: int
    official_host_suffixes: tuple[str, ...]
    blocked_url_hosts: tuple[str, ...]
    placeholder_hosts: tuple[str, ...]
    placeholder_host_suffixes: tuple[str, ...]
    privacy_drop_keywords: tuple[str, ...]
    stage_keywords: dict[str, tuple[str, ...]]
    infra_config: InfrastructureIntelligenceConfig
    live_config: LiveScraperConfig


@dataclass(frozen=True)
class NoticeReadyRow:
    title: str
    summary: str
    project_type: str
    stage: str
    locality: str
    published_date: str
    source_url: str
    source_name: str
    flags: tuple[str, ...] = ()
    sanitized_text: str = ""

    def to_csv_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "project_type": self.project_type,
            "stage": self.stage,
            "locality": self.locality,
            "published_date": self.published_date,
            "source_url": self.source_url,
            "source_name": self.source_name,
            "flags": ",".join(self.flags),
        }


@dataclass(frozen=True)
class NoticeReviewRow:
    """Structured review-needed record (NEVER contains raw pasted text or personal data)."""

    notice_index: int
    project_type: str
    stage: str
    locality: str
    published_date: str
    source_url: str
    flags: tuple[str, ...]
    reason: str

    def to_csv_dict(self) -> dict[str, Any]:
        return {
            "notice_index": self.notice_index,
            "project_type": self.project_type,
            "stage": self.stage,
            "locality": self.locality,
            "published_date": self.published_date,
            "source_url": self.source_url,
            "flags": ",".join(self.flags),
            "reason": self.reason,
        }


@dataclass
class NoticePasteResult:
    ready_rows: list[NoticeReadyRow] = field(default_factory=list)
    review_rows: list[NoticeReviewRow] = field(default_factory=list)
    dropped_irrelevant: int = 0
    duplicates_dropped: int = 0
    non_official_flagged: int = 0
    blocked_hosts_seen: list[str] = field(default_factory=list)

    @property
    def has_blocked_or_placeholder_host(self) -> bool:
        return bool(self.blocked_hosts_seen)


def _compile_phrase_boundary(phrase: str) -> re.Pattern[str]:
    cleaned = phrase.strip()
    parts = cleaned.split()
    escaped = r"\s+".join(re.escape(p) for p in parts)
    prefix = r"\b" if cleaned and cleaned[0].isalnum() else r"(?<!\w)"
    suffix = r"\b" if cleaned and cleaned[-1].isalnum() else r"(?!\w)"
    return re.compile(f"{prefix}{escaped}{suffix}", re.IGNORECASE)


def format_pasted_source_name(raw_source_name: str, default_name: str) -> str:
    """Attach provenance ``pasted manually`` to ``source_name`` within 160 chars."""
    base = " ".join((raw_source_name or "").strip().split()) or default_name
    if PROVENANCE_TAG in base.lower():
        return base[:160]
    suffix = f" ({PROVENANCE_TAG})"
    max_base = 160 - len(suffix)
    return f"{base[:max_base].rstrip()}{suffix}"


def load_notice_paste_config(
    config_path: str | Path | None = None,
) -> NoticePasteConfig:
    path = Path(config_path).resolve() if config_path is not None else DEFAULT_CONFIG_PATH
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    section = (raw.get("paste_ingest") or {}).get("notices") or {}
    doc_sec = raw.get("doc_screening") or {}
    bridge_cfg = load_bridge_config(path)
    infra_cfg = load_config(path)
    live_cfg = load_live_scraper_config(path)

    raw_stages = section.get("stage_keywords") or {}
    stage_keywords: dict[str, tuple[str, ...]] = {}
    for stage_key, phrases in raw_stages.items():
        norm_stage = str(stage_key).strip().lower()
        if norm_stage not in VALID_STAGES:
            raise ValueError(
                f"Invalid stage {stage_key!r} in paste_ingest.notices.stage_keywords; "
                f"expected one of {VALID_STAGES}."
            )
        stage_keywords[norm_stage] = tuple(
            str(p).strip().lower() for p in (phrases or []) if str(p).strip()
        )

    return NoticePasteConfig(
        default_source_name=str(section.get("default_source_name", "Official Notice Portal")).strip(),
        fuzzy_locality_threshold=float(section.get("fuzzy_locality_threshold", 80.0)),
        short_locality_max_chars=int(doc_sec.get("short_locality_max_chars", 6)),
        short_locality_fuzzy_threshold=float(doc_sec.get("short_locality_fuzzy_threshold", 95.0)),
        max_summary_chars=int(section.get("max_summary_chars", 300)),
        max_raw_text_chars=int(section.get("max_raw_text_chars", 1500)),
        min_summary_chars=int(section.get("min_summary_chars", 20)),
        min_title_chars=int(section.get("min_title_chars", 5)),
        official_host_suffixes=tuple(
            str(s).strip().lower()
            for s in (section.get("official_host_suffixes") or [".gov.in", ".nic.in", ".tn.gov.in"])
            if str(s).strip()
        ),
        blocked_url_hosts=bridge_cfg.blocked_url_hosts,
        placeholder_hosts=tuple(
            str(h).strip().lower().rstrip(".")
            for h in (section.get("placeholder_hosts") or [])
            if str(h).strip()
        ),
        placeholder_host_suffixes=tuple(
            str(s).strip().lower()
            for s in (section.get("placeholder_host_suffixes") or [".invalid", ".example", ".test"])
            if str(s).strip()
        ),
        privacy_drop_keywords=tuple(
            str(k).strip().lower()
            for k in (section.get("privacy_drop_keywords") or [])
            if str(k).strip()
        ),
        stage_keywords=stage_keywords,
        infra_config=infra_cfg,
        live_config=live_cfg,
    )


def sanitize_notice_text(
    raw_text: str,
    *,
    config: Optional[NoticePasteConfig] = None,
) -> list[str]:
    """Sanitize pasted notice text: drop contact/officer/signature lines, strip phones, emails, URLs."""
    cfg = config if config is not None else load_notice_paste_config()
    drop_patterns = [_compile_phrase_boundary(kw) for kw in cfg.privacy_drop_keywords]

    kept_lines: list[str] = []
    for line in raw_text.splitlines():
        if any(pat.search(line) for pat in drop_patterns):
            continue
        cleaned = _URL_RE.sub(" ", line)
        cleaned = _EMAIL_RE.sub(" ", cleaned)
        cleaned = _INDIAN_MOBILE_5_5_RE.sub(" ", cleaned)
        cleaned = _INDIAN_MOBILE_RE.sub(" ", cleaned)
        cleaned = _DASHED_PHONE_RE.sub(" ", cleaned)
        cleaned = _BARE_LONG_DIGITS_RE.sub(" ", cleaned)
        cleaned = " ".join(cleaned.split()).strip()
        if cleaned:
            kept_lines.append(cleaned)
    return kept_lines


def _is_official_host(host: str, official_suffixes: Sequence[str]) -> bool:
    norm_host = host.strip().lower().rstrip(".")
    for suf in official_suffixes:
        norm_suf = suf.strip().lower()
        if not norm_suf:
            continue
        if not norm_suf.startswith("."):
            norm_suf = f".{norm_suf}"
        bare = norm_suf.lstrip(".")
        if norm_host == bare or norm_host.endswith(norm_suf):
            return True
    return False


def _is_bad_host(host: str, cfg: NoticePasteConfig) -> bool:
    """Return True if ``host`` is a blocked, placeholder, localhost, or private-IP host."""
    if not host:
        return False
    try:
        validate_notice_url(
            f"https://{host}/",
            require_https=True,
            blocked_hosts=cfg.blocked_url_hosts,
            placeholder_hosts=cfg.placeholder_hosts,
            placeholder_suffixes=cfg.placeholder_host_suffixes,
        )
        return False
    except NoticeValidationError:
        return True


def _extract_stage_from_keywords(
    text: str,
    cfg: NoticePasteConfig,
) -> tuple[Optional[str], Optional[str]]:
    """Derive canonical stage from config keyword map; 0 or >=2 matching stages go to review."""
    matched_stages: list[str] = []
    for stage, phrases in cfg.stage_keywords.items():
        for phrase in phrases:
            if _compile_phrase_boundary(phrase).search(text):
                matched_stages.append(stage)
                break

    if len(matched_stages) == 1:
        return matched_stages[0], None
    if len(matched_stages) > 1:
        return (
            None,
            f"Stage unclear (conflicting stage keywords: {', '.join(sorted(matched_stages))})",
        )
    return None, "Stage unclear (no stage keywords matched)"


def _match_locality_guarded(
    text: str,
    cfg: NoticePasteConfig,
) -> Optional[str]:
    """Match against Madurai's 18 localities using shared RapidFuzz matcher + short-name guard."""
    res = match_locality_fuzzy(
        text,
        threshold=cfg.fuzzy_locality_threshold,
        aliases_path=cfg.infra_config.locality_aliases_path,
    )
    if res.locality_name is None:
        return None
    is_short = len(res.locality_name.strip()) <= cfg.short_locality_max_chars
    if is_short and res.method != "exact" and res.score < cfg.short_locality_fuzzy_threshold:
        return None
    return res.locality_name


def load_existing_notice_keys_readonly(
    session: Optional[Session],
) -> set[tuple[str, str]]:
    """Read existing ``(source_url, normalized_title)`` pairs without creating tables or writing."""
    if session is None:
        return set()
    bind = session.get_bind()
    if not inspect(bind).has_table(NoticeRecord.__tablename__):
        return set()
    rows = session.execute(select(NoticeRecord.source_url, NoticeRecord.title)).all()
    keys: set[tuple[str, str]] = set()
    for url, title in rows:
        if url and title:
            keys.add((url.strip(), normalize_notice_title(title)))
    return keys


def parse_notice_paste_text(
    text: str,
    *,
    config: Optional[NoticePasteConfig] = None,
    existing_keys: Optional[set[tuple[str, str]]] = None,
    seen_keys: Optional[set[tuple[str, str]]] = None,
    start_index: int = 1,
) -> NoticePasteResult:
    """Parse pasted infrastructure notice blocks (separated by ``---``) offline."""
    cfg = config if config is not None else load_notice_paste_config()
    result = NoticePasteResult()
    batch_seen = seen_keys if seen_keys is not None else set()
    db_existing = existing_keys if existing_keys is not None else set()

    extractor = NoticeExtractor.from_aliases_file(cfg.infra_config.locality_aliases_path)
    compiled_rel_kw = compile_keyword_patterns(cfg.live_config.relevance_keywords)
    compiled_intent_kw = compile_keyword_patterns(cfg.live_config.project_intent_keywords)

    file_defaults: dict[str, str] = {
        "source_url": "",
        "source_name": cfg.default_source_name,
        "published_date": "",
        "locality_hint": "",
    }

    blocks: list[list[str]] = [[]]
    for raw_line in text.splitlines():
        if raw_line.strip() == "---":
            blocks.append([])
        else:
            blocks[-1].append(raw_line)

    notice_idx = start_index
    for block_lines in blocks:
        block_headers: dict[str, str] = {}
        body_lines: list[str] = []
        for ln in block_lines:
            stripped = ln.strip()
            if stripped.startswith("#"):
                hdr = stripped[1:].strip()
                if "=" in hdr:
                    k, v = hdr.split("=", 1)
                    k_norm = k.strip().lower()
                    if k_norm in HEADER_KEYS:
                        val_clean = v.strip()
                        block_headers[k_norm] = val_clean
                        # Header lines before the first block's body set file-wide defaults
                        if not body_lines and notice_idx == start_index:
                            file_defaults[k_norm] = val_clean
                continue
            body_lines.append(ln)

        raw_body = "\n".join(body_lines).strip()
        if not raw_body:
            # Even if an initial header-only block had a bad file-default source_url, check it on actual blocks
            continue

        eff_url_raw = block_headers.get("source_url", file_defaults["source_url"]).strip()
        eff_source_raw = block_headers.get("source_name", file_defaults["source_name"]).strip()
        eff_date_raw = block_headers.get("published_date", file_defaults["published_date"]).strip()
        eff_loc_hint = block_headers.get("locality_hint", file_defaults["locality_hint"]).strip()

        # 1. Check host safety early so blocked/placeholder hosts are always caught
        _, parsed_host = parse_url_scheme_and_host(eff_url_raw)
        if parsed_host and _is_bad_host(parsed_host, cfg):
            if parsed_host not in result.blocked_hosts_seen:
                result.blocked_hosts_seen.append(parsed_host)

        # 2. PRIVACY FIRST: sanitize body before relevance, extraction, CSV output, or logging
        sanitized_lines = sanitize_notice_text(raw_body, config=cfg)
        if not sanitized_lines:
            result.review_rows.append(
                NoticeReviewRow(
                    notice_index=notice_idx,
                    project_type="",
                    stage="",
                    locality="",
                    published_date="",
                    source_url="",
                    flags=(),
                    reason="Empty notice after privacy sanitization",
                )
            )
            notice_idx += 1
            continue

        title_line = sanitized_lines[0][:255].strip()
        sanitized_full = "\n".join(sanitized_lines)
        summary = sanitized_full[: cfg.max_summary_chars].strip()
        capped_sanitized = sanitized_full[: cfg.max_raw_text_chars].strip()

        # 3. Existing relevance filter (drops non-infrastructure recruitment/supply/admin notices)
        relevance_hit = evaluate_notice_relevance(
            title_line,
            sanitized_full,
            compiled_rel_kw,
            compiled_intent_kw,
        )
        if relevance_hit is None:
            result.dropped_irrelevant += 1
            notice_idx += 1
            continue

        reasons: list[str] = []
        flags: list[str] = []

        # 4. Validate source_url (https required, existing URL guards + placeholder host guards)
        clean_url = ""
        if not eff_url_raw:
            reasons.append("Missing required # source_url")
        else:
            try:
                clean_url, valid_host = validate_notice_url(
                    eff_url_raw,
                    require_https=True,
                    blocked_hosts=cfg.blocked_url_hosts,
                    placeholder_hosts=cfg.placeholder_hosts,
                    placeholder_suffixes=cfg.placeholder_host_suffixes,
                )
                if not _is_official_host(valid_host, cfg.official_host_suffixes):
                    flags.append("non_official_source")
            except NoticeValidationError as exc:
                reasons.append(f"Rejected source_url: {exc}")

        # 5. Validate title & summary lengths
        if len(title_line) < cfg.min_title_chars:
            reasons.append(f"Title too short (< {cfg.min_title_chars} chars)")
        if len(summary) < cfg.min_summary_chars:
            reasons.append(f"Sanitized summary too short (< {cfg.min_summary_chars} chars)")

        # 6. Validate optional published_date
        published_iso = ""
        if eff_date_raw:
            parsed_dt = parse_notice_date(eff_date_raw)
            if parsed_dt is None:
                reasons.append(f"Invalid published_date '{eff_date_raw}' (expected YYYY-MM-DD)")
            else:
                published_iso = parsed_dt.isoformat()

        # 7. Extract project_type using existing NoticeExtractor
        pt_enum = extractor.extract_project_type(sanitized_full)
        project_type = pt_enum.value if pt_enum is not None else ""
        if not project_type:
            reasons.append("Project type could not be determined")

        # 8. Extract stage using configured stage_keywords (0 or >=2 -> review, never guessed)
        stage_val, stage_err = _extract_stage_from_keywords(sanitized_full, cfg)
        stage = stage_val or ""
        if stage_err:
            reasons.append(stage_err)

        # 9. Resolve locality (locality_hint first, else fuzzy match + short-name guard)
        locality = ""
        if eff_loc_hint:
            matched_loc = _match_locality_guarded(eff_loc_hint, cfg)
            if matched_loc is None:
                reasons.append(f"locality_hint '{eff_loc_hint}' did not match Madurai's 18 localities")
            else:
                locality = matched_loc
        else:
            matched_loc = _match_locality_guarded(sanitized_full, cfg)
            if matched_loc is None:
                reasons.append("Locality not matched to Madurai's 18 localities")
            else:
                locality = matched_loc

        if reasons:
            result.review_rows.append(
                NoticeReviewRow(
                    notice_index=notice_idx,
                    project_type=project_type,
                    stage=stage,
                    locality=locality,
                    published_date=published_iso,
                    source_url=clean_url,
                    flags=tuple(flags),
                    reason="; ".join(reasons),
                )
            )
            notice_idx += 1
            continue

        # 10. Deduplicate within batch and against existing DB notices
        dedup_key = (clean_url, normalize_notice_title(title_line))
        if dedup_key in batch_seen or dedup_key in db_existing:
            result.duplicates_dropped += 1
            notice_idx += 1
            continue
        batch_seen.add(dedup_key)

        if "non_official_source" in flags:
            result.non_official_flagged += 1

        provenance_source_name = format_pasted_source_name(eff_source_raw, cfg.default_source_name)
        result.ready_rows.append(
            NoticeReadyRow(
                title=title_line,
                summary=summary,
                project_type=project_type,
                stage=stage,
                locality=locality,
                published_date=published_iso,
                source_url=clean_url,
                source_name=provenance_source_name,
                flags=tuple(flags),
                sanitized_text=capped_sanitized,
            )
        )
        notice_idx += 1

    return result


def write_notice_paste_outputs(
    result: NoticePasteResult,
    out_dir: str | Path = DEFAULT_OUT_DIR,
) -> tuple[Path, Path]:
    """Write ``notices_ready.csv`` and ``notices_review_needed.csv`` (no raw text)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    ready_path = out / "notices_ready.csv"
    review_path = out / "notices_review_needed.csv"

    with ready_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(READY_CSV_COLUMNS))
        writer.writeheader()
        for row in result.ready_rows:
            writer.writerow(row.to_csv_dict())

    with review_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(REVIEW_CSV_COLUMNS))
        writer.writeheader()
        for rev in result.review_rows:
            writer.writerow(rev.to_csv_dict())

    return ready_path, review_path


def backup_sqlite_db(db_path: Path) -> Optional[Path]:
    """Create a timestamped ``<db_path>.bak.<YYYYMMDD_HHMMSS>`` copy if ``db_path`` exists."""
    if not db_path.is_file():
        return None
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = db_path.with_name(f"{db_path.name}.bak.{ts}")
    shutil.copy2(db_path, backup_path)
    return backup_path


def commit_ready_notices(
    session: Session,
    result: NoticePasteResult,
    *,
    config: Optional[NoticePasteConfig] = None,
    db_path_for_backup: Optional[Path] = None,
) -> tuple[list[int], Optional[Path]]:
    """Stage ``result.ready_rows`` as PENDING notices (``is_sample=False``) after safety checks.

    Refuses if ``result`` recorded any blocked/placeholder host or if any ready row fails
    strict ``https://`` + host validation. Creates a timestamped backup of ``db_path_for_backup``
    before making any writes. Never auto-approves.
    """
    cfg = config if config is not None else load_notice_paste_config()

    if result.has_blocked_or_placeholder_host:
        hosts_str = ", ".join(result.blocked_hosts_seen)
        raise BlockedHostCommitError(
            f"Refusing --commit: input contains blocked or placeholder host(s): {hosts_str}."
        )

    # Pre-validate every ready row before touching the DB or creating a backup
    for row in result.ready_rows:
        try:
            validate_notice_url(
                row.source_url,
                require_https=True,
                blocked_hosts=cfg.blocked_url_hosts,
                placeholder_hosts=cfg.placeholder_hosts,
                placeholder_suffixes=cfg.placeholder_host_suffixes,
            )
        except NoticeValidationError as exc:
            raise BlockedHostCommitError(
                f"Refusing --commit due to invalid source_url {row.source_url!r}: {exc}"
            ) from exc

    backup_path: Optional[Path] = None
    if db_path_for_backup is not None:
        backup_path = backup_sqlite_db(db_path_for_backup)

    if not result.ready_rows:
        return [], backup_path

    localities_by_lower = {
        loc.name.lower(): loc.id for loc in session.scalars(select(Locality)).all()
    }

    staged_ids: list[int] = []
    for row in result.ready_rows:
        loc_id = localities_by_lower.get(row.locality.lower())
        if loc_id is None:
            loc_obj = session.scalar(
                select(Locality).where(func.lower(Locality.name) == row.locality.lower())
            )
            loc_id = loc_obj.id if loc_obj is not None else None

        extracted_dt: Optional[datetime.datetime] = None
        if row.published_date:
            parsed_d = parse_notice_date(row.published_date)
            if parsed_d is not None:
                extracted_dt = datetime.datetime.combine(parsed_d, datetime.time(0, 0))

        sanitized_raw_text = (row.sanitized_text or row.summary)[: cfg.max_raw_text_chars]
        staged = stage_pending_notice(
            session,
            title=row.title,
            source_url=row.source_url,
            source_name=format_pasted_source_name(row.source_name, cfg.default_source_name),
            raw_text=sanitized_raw_text,
            locality_id=loc_id,
            project_type=row.project_type,
            status=row.stage,
            extracted_at=extracted_dt,
            require_https=True,
            blocked_hosts=cfg.blocked_url_hosts,
            placeholder_hosts=cfg.placeholder_hosts,
            placeholder_suffixes=cfg.placeholder_host_suffixes,
            config=cfg.infra_config,
            commit=False,
        )
        staged_ids.append(int(staged.id))

    session.commit()
    return staged_ids, backup_path
