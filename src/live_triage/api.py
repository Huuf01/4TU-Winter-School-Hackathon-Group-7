"""Routes for the replay (stage 2, GRO-18). Included by flood_engine/api.py.

    POST /replay           one scenario of a recorded storm in 5-minute steps for one study area
    GET  /replay/options   storms, scenarios and the areas that have stored replays
    GET  /replay/impact    the before/after table of the scenarios for one area and storm
    GET  /replay/sensors   SYNTHETIC sewer sensor sites and readings for one area and storm (live_triage.sensors)
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .service import Replayer

router = APIRouter()
replayer = Replayer()


@router.post("/replay")
def replay(req: dict):
    try:
        return replayer.replay(req)
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, f"bad request: {e}")
    except FileNotFoundError as e:
        raise HTTPException(503, f"replay data missing: {e}")


@router.get("/replay/options")
def options():
    try:
        return replayer.options()
    except FileNotFoundError as e:
        raise HTTPException(503, f"replay data missing: {e}")


@router.get("/replay/impact")
def impact(area: str, storm: str = "2024-07-16"):
    out = replayer.impact(area, storm)
    if out is None:
        raise HTTPException(404, f"no stored impact table for {area} and {storm}; run python -m live_triage.precompute")
    return out


@router.get("/replay/sensors")
def sensors(area: str, storm: str = "2024-07-16"):
    out = replayer.sensors(area, storm)
    if out is None:
        raise HTTPException(404, f"no stored synthetic sensor readings for {area} and {storm}; run python -m live_triage.sensors --area {area}")
    return out
