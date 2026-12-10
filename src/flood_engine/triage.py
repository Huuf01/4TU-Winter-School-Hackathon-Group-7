"""Four-factor building triage (project brief): depth, use, people displacement, damage.

Every factor is normalised to 0-1 (contract `factors`). The tier rule:

    score = depth_f * (W_FLOOR + (1 - W_FLOOR) * max(use_f, displacement_f, damage_f))

so no water means Low whatever the building, and at the same depth a civic building or
a building where many people would have to leave ranks higher. Tier cut-offs on the score
are in config.TIER_CUTS. All of this is a team rule for the prototype, not a standard;
docs/flood-engine.md lists it under Decisions.
"""

from __future__ import annotations

import numpy as np

from . import config as C


def depth_factor(d):
    return np.interp(d, C.DEPTH_FACTOR_M, C.DEPTH_FACTOR_F)


def damage_fraction(d, use):
    curve = C.DAMAGE_CURVES[C.DAMAGE_CLASS_BY_USE.get(use, "residential")]
    return float(np.interp(d, C.DAMAGE_DEPTH_M, curve))


def damage_band(frac: float) -> str:
    for cut, band in C.DAMAGE_BANDS:
        if frac < cut:
            return band
    return "severe"


def residents(row) -> float:
    share = C.RESIDENTIAL_SHARE_BY_USE.get(row["building_use"], 0.0)
    gfa = float(row["footprint_area_m2"] or 0) * max(float(row["storeys_est"] or 1), 1.0)
    return gfa * share / C.FLOOR_AREA_PER_PERSON_M2


def tier(score: float) -> str:
    for cut, name in C.TIER_CUTS:
        if score >= cut:
            return name
    return "Low"


def assess(row, depth_max: float) -> dict:
    """Triage of one building row (from buildings.gpkg) at a given perimeter depth."""
    use = row["building_use"]
    d_f = float(depth_factor(depth_max))
    u_f = C.USE_FACTOR.get(use, C.USE_FACTOR["unknown"])
    people = residents(row)
    displaced = people if depth_max >= C.ACCESS_LOSS_DEPTH_M else 0.0
    disp_f = min(displaced / C.DISPLACEMENT_REF_PEOPLE, 1.0)
    frac = damage_fraction(depth_max, use) if depth_max >= C.MIN_TRIAGE_DEPTH_M else 0.0
    score = 0.0 if depth_max < C.MIN_TRIAGE_DEPTH_M else d_f * (C.W_FLOOR + (1 - C.W_FLOOR) * max(u_f, disp_f, frac))
    return {
        "people_displaced_est": round(displaced, 1),
        "damage_fraction": frac,
        "damage_index_m2": frac * float(row["footprint_area_m2"] or 0),
        "damage_band": damage_band(frac),
        "triage_tier": tier(score),
        "score": score,
        "factors": {"depth": round(d_f, 3), "use": round(u_f, 3), "displacement": round(disp_f, 3), "damage": round(frac, 3)},
    }


def eligible_measures(row, size_rule: bool | None = None) -> list[str]:
    """Which roof measures a building can take.

    Default (config.ROOF_SIZE_RULE False, team decision of 10 Dec 2026, GRO-21): every roof can take every
    measure; a roof that already has a green roof is not offered a green or blue-green roof again. This is an
    upper bound: 3D Massing is LoD1 (flat blocks), so roof shape and spare load are unknown.
    size_rule True: the earlier rule, roof size as a stand-in for 'flat roof that can carry storage'
    (assumption): blue and blue-green from 200 m2, green from 50 m2, a cistern below 200 m2."""
    has_green = bool(row["existing_green_roof"])
    if not (C.ROOF_SIZE_RULE if size_rule is None else size_rule):
        return [m for m in ("extensive_green_roof", "blue_roof", "blue_green_roof", "cistern_disconnection")
                if not (has_green and m in ("extensive_green_roof", "blue_green_roof"))]
    area = float(row["footprint_area_m2"] or 0)
    out = []
    if area >= C.MIN_ROOF_AREA_GREEN_M2 and not has_green:
        out.append("extensive_green_roof")
    if area >= C.MIN_ROOF_AREA_BLUE_M2:
        out.append("blue_roof")
        if not has_green:
            out.append("blue_green_roof")
    if area < C.MIN_ROOF_AREA_BLUE_M2:
        out.append("cistern_disconnection")
    return out
