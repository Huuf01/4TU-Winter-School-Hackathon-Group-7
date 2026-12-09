"""Study areas. Every layer of a bundle is clipped to the area's box in EPSG:2952.

The study area is not final: the citywide Kaur-2025 rerun (M1) is meant to pick
it. Area 1 is the project brief's candidate. Add a new area here or pass --bbox.
"""

from __future__ import annotations

import math

from pyproj import Transformer

CRS = "EPSG:2952"  # NAD83(CSRS) / MTM zone 10, the City of Toronto's projected CRS
CELL = 5.0  # m, DEM and raster grid

AREAS = {
    # project brief (docs/project-brief.md): 43.633-43.646 N, 79.428-79.400 W
    "area1": {
        "name": "Area 1 - Downtown West (Liberty Village / King West / Fort York)",
        "lonlat": (-79.428, 43.633, -79.400, 43.646),
    },
}


def box_2952(lon0: float, lat0: float, lon1: float, lat1: float) -> tuple[float, float, float, float]:
    """Envelope of the lon/lat box in EPSG:2952, snapped outward to the 5 m grid."""
    t = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
    xs, ys = zip(*(t.transform(x, y) for x in (lon0, lon1) for y in (lat0, lat1)))
    return (
        math.floor(min(xs) / CELL) * CELL,
        math.floor(min(ys) / CELL) * CELL,
        math.ceil(max(xs) / CELL) * CELL,
        math.ceil(max(ys) / CELL) * CELL,
    )
