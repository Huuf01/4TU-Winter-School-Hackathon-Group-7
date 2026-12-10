"""Roof valve control: the interface to the release model, and a PLACEHOLDER rule.

The release model itself (rules per roof, operating modes, sensors) is GRO-17 and is NOT in this file.
The replay calls ONE function per 5-minute step:

    release_step(t, rain_now_mm, forecast_mm_next_h, roofs) -> roofs

    t                    time of the step (datetime)
    rain_now_mm          rain of this 5-minute step at the area (mm)
    forecast_mm_next_h   rain forecast for the next 60 minutes (mm); in the replay this is the recorded rain
    roofs                list of dicts, one per roof with a store:
                         bldg_id, roof_type ("green" | "blue" | "blue_green" | "cistern"),
                         capacity_mm, stored_mm, valve ("open" | "closed" | "throttled")
    returns              the same list; the function sets `valve` for the coming step.

The function decides the valve only. The replay does the water balance (live_triage/roofs.py): rain goes into the
store, a full store overflows, and the valve position sets how fast the store drains. A roof without a valve
(`controllable` false: green roof, cistern) ignores what is set. Extra keys a model writes into a roof dict are kept
from step to step, so a model can remember things per roof.

To use another model, pass it to replay.run(release_fn=...) or set the environment variable
LIVE_TRIAGE_RELEASE="package.module:function". Nothing else changes.
"""
from __future__ import annotations

import importlib
import os

# ---------------------------------------------------------------- PLACEHOLDER parameters (replace with GRO-17)
# After the rain, wait this long before the valves open again. PROPOSAL: 60 minutes, the window the contribution
# tracing compares pipes with (contribution_tracing/trace.py PEAK_MIN, a proposal there): after 60 dry minutes the
# traced pipe load from rain is zero.
RELEASE_AFTER_DRY_MIN = 60.0


def release_step(t, rain_now_mm, forecast_mm_next_h, roofs):
    """PLACEHOLDER until the release model of GRO-17 exists. One rule for every roof with a valve:

    - rain now, or rain forecast in the next hour: valve closed (hold);
    - otherwise, once it has been dry for RELEASE_AFTER_DRY_MIN: valve open (empty the store, so it is empty before
      the next storm);
    - in between: valve stays closed.

    No staggering between roofs, no sewer levels, no operating modes: those are GRO-17."""
    for r in roofs:
        if rain_now_mm > 0:
            r["_last_rain_t"] = t
        last = r.get("_last_rain_t")
        dry_min = float("inf") if last is None else (t - last).total_seconds() / 60.0
        if rain_now_mm > 0 or forecast_mm_next_h > 0:
            r["valve"] = "closed"
        elif dry_min >= RELEASE_AFTER_DRY_MIN:
            r["valve"] = "open"
        else:
            r["valve"] = "closed"
    return roofs


def passive_step(t, rain_now_mm, forecast_mm_next_h, roofs):
    """No control: the outlet stays in its slow-release position all the time (mode 4 "Passive" of the release
    concept in docs/Toronto-Cloudburst-Triage-System.md)."""
    for r in roofs:
        r["valve"] = "throttled"
    return roofs


def configured():
    """The release function to use: LIVE_TRIAGE_RELEASE="module:function" if set, else the placeholder."""
    spec = os.environ.get("LIVE_TRIAGE_RELEASE")
    if not spec:
        return release_step
    mod, fn = spec.split(":")
    return getattr(importlib.import_module(mod), fn)
