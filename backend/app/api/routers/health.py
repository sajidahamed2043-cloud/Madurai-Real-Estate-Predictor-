"""Health and status endpoint verifying API liveness, database connectivity, and loaded model state."""

import datetime
import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.services.provenance import CURRENT_TRAINING_DATA_ORIGIN

logger = logging.getLogger("madurai_land_intelligence.health")

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(request: Request, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Return fast, additive service status, DB reachability, model readiness, and data origin.

    Never exposes file paths, secrets, connection URLs, or row counts.
    """
    db_connected = False
    try:
        db.execute(text("SELECT 1"))
        db_connected = True
    except SQLAlchemyError as exc:
        logger.error("Database health check failed: %s", exc)

    model_obj = getattr(request.app.state, "model", None)
    model_loaded = model_obj is not None
    model_variant = getattr(request.app.state, "model_variant", None)
    lifespan_started = bool(getattr(request.app.state, "lifespan_started", False))

    is_ok = db_connected and (model_loaded or not lifespan_started)
    server_time = (
        datetime.datetime.now(datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )

    return {
        "status": "ok" if is_ok else "degraded",
        "db_connected": db_connected,
        "db_backend": "sqlite" if settings.is_sqlite else "postgresql",
        "environment": settings.APP_ENV,
        "model_loaded": model_loaded,
        "model_variant": str(model_variant) if model_variant is not None else None,
        "training_data_origin": CURRENT_TRAINING_DATA_ORIGIN,
        "server_time": server_time,
    }
