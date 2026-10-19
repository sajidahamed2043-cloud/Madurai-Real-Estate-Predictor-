"""Health check endpoint verifying API liveness and database connectivity."""

import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db

logger = logging.getLogger("madurai_land_intelligence.health")

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Return service status and live database connectivity flag."""
    db_connected = False
    try:
        db.execute(text("SELECT 1"))
        db_connected = True
    except SQLAlchemyError as exc:
        logger.error("Database health check failed: %s", exc)

    return {
        "status": "ok" if db_connected else "degraded",
        "db_connected": db_connected,
        "db_backend": "sqlite" if settings.is_sqlite else "postgresql",
        "environment": settings.APP_ENV,
    }
