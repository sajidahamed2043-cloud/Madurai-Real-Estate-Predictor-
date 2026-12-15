"""CLI for document-assisted patta/chitta validation (submit, confirm, show).

Usage:
    python -m backend.documents.cli submit <image_path> --locality "Tallakulam" --survey "123/4A" --area "2400 sqft" --class "residential"
    python -m backend.documents.cli confirm <id> --accept-all
    python -m backend.documents.cli confirm <id> --set locality="Tallakulam" --set area="2400 sqft"
    python -m backend.documents.cli show <id>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Optional

from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from .compare import compare_fields
from .fields import extract_all_fields, parse_area_string
from .models import DocumentSubmission
from .ocr import extract_text, redact_owner_lines
from .review import REQUIRED_FIELDS, apply_user_corrections, build_review_payload

_FIELD_ALIASES: dict[str, str] = {
    "locality": "locality",
    "survey": "survey_number",
    "survey_number": "survey_number",
    "area": "area",
    "class": "classification",
    "classification": "classification",
}


def ensure_tables(session: Session) -> None:
    """Create the ``document_submissions`` table if it does not exist."""
    DocumentSubmission.__table__.create(bind=session.get_bind(), checkfirst=True)


def _json_dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)


def _format_value(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return f"{value[0]:g} {value[1]}"
    return str(value)


def submit_document(
    session: Session,
    image_path: str | Path,
    user_entries: Mapping[str, Any],
    *,
    lang: str = "eng",
    ocr_text_override: Optional[str] = None,
) -> tuple[DocumentSubmission, list[dict[str, Any]]]:
    """Run OCR (or use override), extract fields, compare with user entries, and persist."""
    ensure_tables(session)
    path = Path(image_path)
    ocr_text = (
        ocr_text_override
        if ocr_text_override is not None
        else extract_text(path, lang=lang)
    )

    extracted = extract_all_fields(ocr_text)
    normalized_user = dict(user_entries)
    if isinstance(normalized_user.get("area"), str):
        parsed = parse_area_string(normalized_user["area"])
        if parsed is not None:
            normalized_user["area"] = list(parsed)

    # JSON-friendly copy of extracted (tuples -> lists)
    extracted_serializable = {
        k: (list(v) if isinstance(v, tuple) else v) for k, v in extracted.items()
    }
    checks = [chk.to_dict() for chk in compare_fields(extracted_serializable, normalized_user)]
    review_payload = build_review_payload(extracted_serializable)

    submission = DocumentSubmission(
        source_filename=path.name,
        redacted_ocr_text=redact_owner_lines(ocr_text),
        extracted_json=_json_dumps(extracted_serializable),
        user_entries_json=_json_dumps(normalized_user),
        final_fields_json=_json_dumps(review_payload),
        checks_json=_json_dumps(checks),
        document_verified=False,
    )
    session.add(submission)
    session.commit()
    session.refresh(submission)
    return submission, checks


def confirm_submission(
    session: Session,
    submission_id: int,
    *,
    accept_all: bool = False,
    corrections: Optional[Mapping[str, Any]] = None,
) -> DocumentSubmission:
    """Apply user confirmations/corrections and update ``document_verified``."""
    ensure_tables(session)
    submission = session.get(DocumentSubmission, submission_id)
    if submission is None:
        raise LookupError(f"DocumentSubmission #{submission_id} not found.")

    payload = json.loads(submission.final_fields_json)
    if "fields" not in payload:
        payload = build_review_payload(json.loads(submission.extracted_json))

    normalized_corrections: dict[str, Any] = {}
    for raw_key, raw_val in (corrections or {}).items():
        canonical_key = _FIELD_ALIASES.get(raw_key.strip().lower())
        if canonical_key is None:
            raise ValueError(
                f"Unknown field {raw_key!r}. Allowed: {', '.join(REQUIRED_FIELDS)}."
            )
        if canonical_key == "area" and isinstance(raw_val, str):
            parsed = parse_area_string(raw_val)
            if parsed is None:
                raise ValueError(f"Invalid area value {raw_val!r}; expected e.g. '2400 sqft'.")
            normalized_corrections[canonical_key] = list(parsed)
        else:
            normalized_corrections[canonical_key] = raw_val

    updated = apply_user_corrections(
        payload,
        corrections=normalized_corrections,
        accept_all=accept_all,
    )
    submission.final_fields_json = _json_dumps(updated)
    submission.document_verified = bool(updated["document_verified"])
    session.commit()
    session.refresh(submission)
    return submission


def _print_checks_table(checks: list[dict[str, Any]]) -> None:
    header = f"{'FIELD':<16} {'EXTRACTED':<20} {'ENTERED':<20} STATUS"
    print(header)
    print("-" * len(header))
    for chk in checks:
        print(
            f"{chk['field']:<16} {_format_value(chk['extracted']):<20} "
            f"{_format_value(chk['entered']):<20} {chk['status']}"
        )


def _parse_set_args(items: list[str]) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"Invalid --set argument {item!r}; expected field=value.")
        key, val = item.split("=", 1)
        parsed[key.strip()] = val.strip()
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="backend.documents.cli",
        description=(
            "Document-assisted patta/chitta validation CLI "
            "(input consistency check only; does NOT verify authenticity)."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    submit_p = subparsers.add_parser("submit", help="Run OCR, extract, compare, and save submission.")
    submit_p.add_argument("image_path", help="Path to scanned patta/chitta image.")
    submit_p.add_argument("--locality", default=None, help="User-entered locality name.")
    submit_p.add_argument("--survey", default=None, help="User-entered survey number (e.g. 123/4A).")
    submit_p.add_argument("--area", default=None, help="User-entered area with unit (e.g. '2400 sqft').")
    submit_p.add_argument("--class", dest="classification", default=None, help="User-entered land classification.")

    confirm_p = subparsers.add_parser("confirm", help="Confirm/correct extracted fields for a submission.")
    confirm_p.add_argument("id", type=int, help="DocumentSubmission ID.")
    confirm_p.add_argument(
        "--accept-all",
        action="store_true",
        help="Confirm all non-empty extracted fields as-is.",
    )
    confirm_p.add_argument(
        "--set",
        dest="set_items",
        action="append",
        default=[],
        metavar="FIELD=VALUE",
        help="Set and confirm a specific field (repeatable).",
    )

    show_p = subparsers.add_parser("show", help="Show OCR text, extracted fields, entries, and checks.")
    show_p.add_argument("id", type=int, help="DocumentSubmission ID.")

    return parser


def run_cli(argv: Optional[list[str]] = None, session: Optional[Session] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    def _dispatch(db: Session) -> int:
        if args.command == "submit":
            user_entries = {
                "locality": args.locality,
                "survey_number": args.survey,
                "area": args.area,
                "classification": args.classification,
            }
            submission, checks = submit_document(db, args.image_path, user_entries)
            _print_checks_table(checks)
            print(
                f"\nSubmission saved: id={submission.id} "
                f"(document_verified={submission.document_verified})"
            )
            return 0

        if args.command == "confirm":
            if not args.accept_all and not args.set_items:
                print("Provide --accept-all and/or at least one --set field=value.", file=sys.stderr)
                return 1
            try:
                corrections = _parse_set_args(args.set_items)
                submission = confirm_submission(
                    db,
                    args.id,
                    accept_all=args.accept_all,
                    corrections=corrections,
                )
            except (LookupError, ValueError) as exc:
                print(str(exc), file=sys.stderr)
                return 1

            payload = json.loads(submission.final_fields_json)
            print(f"Submission #{submission.id} updated (document_verified={submission.document_verified}):")
            for field in REQUIRED_FIELDS:
                val = payload.get("final_fields", {}).get(field)
                f_verified = payload.get("fields", {}).get(field, {}).get("document_verified", False)
                print(f"  {field:<16}: {_format_value(val):<20} (verified={f_verified})")
            return 0

        if args.command == "show":
            ensure_tables(db)
            submission = db.get(DocumentSubmission, args.id)
            if submission is None:
                print(f"DocumentSubmission #{args.id} not found.", file=sys.stderr)
                return 1
            print(f"ID:                {submission.id}")
            print(f"Source Filename:   {submission.source_filename}")
            print(f"Document Verified: {submission.document_verified}")
            print(f"Created At (UTC):  {submission.created_at}")
            print("\n--- Redacted OCR Text ---")
            print(submission.redacted_ocr_text)
            print("\n--- Extracted Fields ---")
            print(json.dumps(json.loads(submission.extracted_json), indent=2))
            print("\n--- User Entries ---")
            print(json.dumps(json.loads(submission.user_entries_json), indent=2))
            print("\n--- Checks ---")
            _print_checks_table(json.loads(submission.checks_json))
            return 0

        parser.error(f"Unknown command: {args.command}")
        return 2

    if session is not None:
        return _dispatch(session)

    from app.db.session import SessionLocal

    with SessionLocal() as db:
        return _dispatch(db)


def main() -> int:
    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
