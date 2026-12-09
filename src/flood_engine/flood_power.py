"""'Don't waste a good flood!' (GRO-8): energy from roof downspout micro-hydro, per building.

E = eta * rho * g * V * H, with V the roof runoff over the storm (rain on the roof cells after the roof
curve-number losses, before roof storage: a blue roof only delays the water, it still runs down the
downspout) and H the building height. Hub hours = E / hub power.
"""

from __future__ import annotations

import numpy as np

from . import config as C
from .engine import Area, RunResult, scs_runoff_mm


def roof_runoff_m3(area: Area, run: RunResult) -> np.ndarray:
    """Roof runoff volume per building over the storm (m3)."""
    b = area.bldg_index.ravel()
    roof = b >= 0
    q_mm = scs_runoff_mm(run.storm.rain_mm, C.CN_ROOF).ravel()
    return np.bincount(b[roof], weights=q_mm[roof] * area.cell_area / 1000.0, minlength=len(area.buildings))


def building_height_m(area: Area) -> np.ndarray:
    """Height of the downspout drop: 3D Massing average height, else roof minus ground elevation."""
    b = area.buildings
    if "height_avg_m" in b:
        h = b["height_avg_m"]
    else:
        h = b["roof_elev_m"] - b["dem_ground_elev_m"]
    return h.fillna(0).clip(lower=0).to_numpy(float)


def per_building(area: Area, run: RunResult) -> tuple[np.ndarray, np.ndarray]:
    """(kWh, hub hours) per building."""
    f = C.FLOOD_POWER
    v = roof_runoff_m3(area, run)
    h = building_height_m(area)
    kwh = f["turbine_efficiency"] * f["rho_kg_m3"] * f["g_m_s2"] * v * h / 3.6e6
    return kwh, kwh * 1000.0 / f["hub_power_w"]
