"""Routes for the viewer: contribution tracing and the drainage areas. Included by flood_engine/api.py.

    POST /trace                     rain in -> overloaded pipes, exposed buildings, contributions, top roofs
    GET  /drainage-areas            where the area outlines are, and what the fields mean
    GET  /drainage-areas/profiles   the source profile of every area
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .service import Tracer

router = APIRouter()
tracer = Tracer()


@router.post("/trace")
def trace(req: dict):
    try:
        return tracer.trace(req)
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, f"bad request: {e}")
    except FileNotFoundError as e:
        raise HTTPException(503, f"tracing tables missing: {e}")


@router.get("/drainage-areas")
def drainage_areas():
    t = tracer.load()
    return {"count": len(t.area_ids), "geojson_url": "data/citywide/areas/areas_4326.geojson", "profiles_url": "drainage-areas/profiles",
            "id_field": "area_id", "storms": t.storms, "design_storm": t.profiles["reference"]["design_storm"]}


@router.get("/drainage-areas/profiles")
def profiles(area_id: str | None = None):
    t = tracer.load()
    if area_id is None:
        return t.profiles
    hit = [a for a in t.profiles["areas"] if a["area_id"] == area_id]
    if not hit:
        raise HTTPException(404, f"no drainage area {area_id}")
    return {"reference": t.profiles["reference"], "areas": hit}
