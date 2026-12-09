"""Read-only builder for GET /api/v1/report/meta (no persistence, no user data)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Optional

from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.location_context import DATASET_AS_OF_DATE
from backend.guideline.models import GuidelineValue
from backend.report.config import ReportConfig, load_report_config


def build_report_meta(
    *,
    model_variant: str,
    model_dir: Path,
    calibration: Optional[Mapping[str, Any]],
    db: Session,
    config: Optional[ReportConfig] = None,
) -> dict[str, Any]:
    """Assemble model, calibration, snapshot, guideline date-range, and disclaimer metadata."""
    cfg = config if config is not None else load_report_config()

    meta_path = Path(model_dir) / "metadata.json"
    model_meta: dict[str, Any] = {}
    if meta_path.is_file():
        model_meta = json.loads(meta_path.read_text(encoding="utf-8"))

    model_spec = model_meta.get("model_spec") or {}
    framework = str(model_spec.get("framework") or "LightGBM")
    fw_version = str(model_spec.get("version") or "unknown")
    dataset_info = model_meta.get("dataset") or {}
    total_parcels = dataset_info.get("total_parcels", 6000)

    conformal_method: Optional[str] = None
    n_calibration: Optional[int] = None
    if calibration is not None:
        conformal_method = str(calibration.get("method")) if calibration.get("method") else None
        if calibration.get("n_calibration") is not None:
            n_calibration = int(calibration["n_calibration"])

    # Real (non-sample) guideline value date range, or None if no real rows exist
    guideline_as_of_range: Optional[dict[str, str]] = None
    try:
        row = db.execute(
            select(
                func.min(GuidelineValue.as_of_date),
                func.max(GuidelineValue.as_of_date),
            ).where(GuidelineValue.is_sample.is_(False))
        ).one()
        min_dt, max_dt = row[0], row[1]
        if min_dt is not None and max_dt is not None:
            guideline_as_of_range = {
                "min": min_dt.isoformat() if hasattr(min_dt, "isoformat") else str(min_dt),
                "max": max_dt.isoformat() if hasattr(max_dt, "isoformat") else str(max_dt),
            }
    except OperationalError:
        guideline_as_of_range = None

    return {
        "app_name": settings.APP_NAME,
        "model_name": f"{framework} ({model_variant})",
        "model_variant": str(model_variant),
        "model_version": f"{framework} {fw_version}",
        "trained_on": f"Synthetic demo data ({total_parcels:,} generated Madurai parcels)",
        "is_synthetic_training_data": True,
        "conformal_method": conformal_method,
        "n_calibration": n_calibration,
        "project_snapshot_as_of_date": DATASET_AS_OF_DATE,
        "guideline_as_of_range": guideline_as_of_range,
        "reliability_thresholds_version": cfg.reliability_thresholds_version,
        "disclaimers": list(cfg.disclaimers),
        "limitations": list(cfg.limitations),
    }
