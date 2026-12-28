"""Explicit city registry and request-local database scope."""
from contextvars import ContextVar
from functools import lru_cache
import os
from pathlib import Path

from fastapi import HTTPException, Request
from city_packs.loader import ROOT, load_city_pack, madurai_pack

city_context = ContextVar("city_id", default="madurai")


@lru_cache
def available_cities():
    packs = {"madurai": madurai_pack()}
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
        ids = []
        for key in ("locality_id", "confirmed_locality_id"):
            value = request.query_params.get(key)
            if value and value.isdigit():
                ids.append(int(value))
        path_parts = request.url.path.split("/")
        if len(path_parts) > 4 and path_parts[3] == "localities" and path_parts[4].isdigit():
            ids.append(int(path_parts[4]))
        if request.headers.get("content-type", "").split(";")[0] == "application/json":
            try:
                body = await request.json()
            except ValueError:
                body = None
            def collect(value):
                if isinstance(value, dict):
                    for key, item in value.items():
                        if key in ("locality_id", "confirmed_locality_id") and isinstance(item, int):
                            ids.append(item)
                        else:
                            collect(item)
                elif isinstance(value, list):
                    for item in value:
                        collect(item)
            collect(body)
        if any(value in foreign_ids for value in ids):
            from fastapi.responses import JSONResponse
            return JSONResponse(status_code=404, content={"detail": "Locality not found in this city."})
        # These services currently have only Madurai artifacts and rules.
        path = request.url.path.removeprefix("/api/v1")
        if city != "madurai":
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
