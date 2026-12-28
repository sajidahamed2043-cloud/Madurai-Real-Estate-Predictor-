"""Explicit city registry and request-local database scope."""
from contextvars import ContextVar
from functools import lru_cache
import os
from pathlib import Path

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool
from city_packs.loader import ROOT, load_city_pack, madurai_pack

city_context = ContextVar("city_id", default="madurai")


@lru_cache
def available_cities():
    packs = {"madurai": madurai_pack()}
    from city_training.pack import imported_cities
    for city, pack in imported_cities().items():
        if pack.manifest.data_origin == "synthetic" and os.environ.get("MLI_DEV_CITIES") != "1":
            continue
        if city in packs or city == "test_city":
            raise ValueError("Duplicate or reserved city ID.")
        packs[city] = pack
    if os.environ.get("MLI_DEV_CITIES") == "1":
        pack = load_city_pack(ROOT / "city_packs/test_city")
        packs[pack.manifest.city_id] = pack
    return packs


def resolve_city(city_id="madurai"):
    pack = available_cities().get(city_id)
    if pack is None:
        raise HTTPException(404, "Unknown city.")
    return pack


def require_model():
    if city_context.get() != "madurai":
        raise HTTPException(503, "Model unavailable for this city.")


def require_jurisdiction():
    if city_context.get() != "madurai":
        raise HTTPException(503, "Tax and building rules unavailable for this city.")


def foreign_locality_exists(ids, names, city, database_engine=None):
    """Check actual database ownership, including localities added after pack creation."""
    from sqlalchemy import func, or_, select
    from app.models.locality import Locality

    if database_engine is None:
        from app.db.session import engine as database_engine

    table = Locality.__table__
    conditions = []
    if ids:
        conditions.append(table.c.id.in_(ids))
    if names:
        conditions.append(func.lower(table.c.name).in_(names))
    if not conditions:
        return False
    with database_engine.connect() as connection:
        rows = connection.execute(select(table.c.id, table.c.name, table.c.city_id).where(or_(*conditions))).all()
    own_names = {name.lower() for _, name, owner in rows if owner == city}
    return any(owner != city and (lid in ids or (name.lower() in names and name.lower() not in own_names))
               for lid, name, owner in rows)


async def scope_request(request: Request, call_next):
    if not request.url.path.startswith("/api/v1/"):
        return await call_next(request)
    city = request.query_params.get("city", "madurai")
    try:
        resolve_city(city)
    except HTTPException:
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=404, content={"detail": "Unknown city."})
    token = city_context.set(city)
    try:
        # Reject known foreign locality IDs before any endpoint accesses cached data.
        packs = available_cities()
        own_ids = {r.locality_id for r in packs[city].localities}
        foreign_ids = {r.locality_id for key, pack in packs.items() if key != city for r in pack.localities} - own_ids
        ids = set()
        names = set()
        def collect_field(key, value):
            if key in ("locality_id", "confirmed_locality_id", "locality"):
                if isinstance(value, int) and not isinstance(value, bool):
                    ids.add(value)
                elif isinstance(value, str) and value.strip().isdigit():
                    ids.add(int(value.strip()))
                elif key == "locality" and isinstance(value, str) and value.strip():
                    names.add(value.strip().lower())
            elif key == "locality_name" and isinstance(value, str) and value.strip():
                names.add(value.strip().lower())
        for key in ("locality_id", "confirmed_locality_id"):
            collect_field(key, request.query_params.get(key))
        for key in ("locality", "locality_name"):
            collect_field(key, request.query_params.get(key))
        path_parts = request.url.path.split("/")
        if len(path_parts) > 4 and path_parts[3] == "localities" and path_parts[4].isdigit():
            ids.add(int(path_parts[4]))
        if request.headers.get("content-type", "").split(";")[0] == "application/json":
            try:
                body = await request.json()
            except ValueError:
                body = None
            def collect(value):
                if isinstance(value, dict):
                    for key, item in value.items():
                        collect_field(key, item)
                        if isinstance(item, (dict, list)):
                            collect(item)
                elif isinstance(value, list):
                    for item in value:
                        collect(item)
            collect(body)
        database_engine = getattr(request.app.state, "schema_engine", None)
        if ids & foreign_ids or ((ids or names) and await run_in_threadpool(
            foreign_locality_exists, ids, names, city, database_engine
        )):
            from fastapi.responses import JSONResponse
            return JSONResponse(status_code=404, content={"detail": "Locality not found in this city."})
        # These services currently have only Madurai artifacts and rules.
        path = request.url.path.removeprefix("/api/v1")
        if city != "madurai":
            if path in ("/city-model", "/city-model/valuation"):
                return await call_next(request)
            if path.startswith("/valuation/acquisition-cost"):
                from fastapi.responses import JSONResponse
                return JSONResponse(status_code=503, content={"detail": "Tax rules unavailable for this city."})
            if path.startswith("/valuation/") or path.startswith("/simulation/"):
                from fastapi.responses import JSONResponse
                return JSONResponse(status_code=503, content={"detail": "Model unavailable for this city."})
            if path.startswith("/plan/"):
                from fastapi.responses import JSONResponse
                return JSONResponse(status_code=503, content={"detail": "Building rules unavailable for this city."})
            if path not in ("/cities", "/localities", "/guideline-values"):
                from fastapi.responses import JSONResponse
                return JSONResponse(status_code=503, content={"detail": "This service is unavailable for this city."})
        return await call_next(request)
    finally:
        city_context.reset(token)
