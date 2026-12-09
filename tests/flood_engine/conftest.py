import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from flood_engine.service import Engine  # noqa: E402  (first: it clears a foreign PROJ_LIB before rasterio loads)

import geopandas as gpd  # noqa: E402
import numpy as np  # noqa: E402
import pytest  # noqa: E402
import rasterio  # noqa: E402
from rasterio.transform import from_origin  # noqa: E402
from shapely.geometry import LineString, box  # noqa: E402

CRS = "EPSG:2952"


@pytest.fixture(scope="session")
def engine(tmp_path_factory):
    """The real area1 bundle, loaded once."""
    return Engine(runs_dir=tmp_path_factory.mktemp("runs"))


@pytest.fixture(scope="session")
def area1(engine):
    return engine.area("area1")


def write_bundle(root: Path, dem: np.ndarray, buildings=(), pipes=(), imp=1.0, name="toy") -> Path:
    """A tiny area bundle with the same files and fields as data/<area>/."""
    d = root / name
    d.mkdir(parents=True)
    tr = from_origin(0, dem.shape[0] * 5.0, 5.0, 5.0)
    for fn, arr in (("dem_5m.tif", dem), ("impervious_fraction_5m.tif", np.full(dem.shape, imp))):
        with rasterio.open(d / fn, "w", driver="GTiff", height=arr.shape[0], width=arr.shape[1], count=1,
                           dtype="float32", crs=CRS, transform=tr) as dst:
            dst.write(arr.astype("float32"), 1)
    rows = []
    for k, b in enumerate(buildings):
        x0, y0, x1, y1 = b["box"]
        rows.append({"bldg_id": b.get("id", f"B{k}"), "roof_elev_m": b["roof"], "dem_ground_elev_m": 0.0,
                     "storeys_est": b.get("storeys", 1.0), "building_use": b.get("use", "residential"),
                     "existing_green_roof": b.get("green", False), "footprint_area_m2": (x1 - x0) * (y1 - y0),
                     "geometry": box(x0, y0, x1, y1)})
    cols = ["bldg_id", "roof_elev_m", "dem_ground_elev_m", "storeys_est", "building_use", "existing_green_roof",
            "footprint_area_m2", "geometry"]
    gpd.GeoDataFrame(rows, columns=cols, geometry="geometry", crs=CRS).to_file(d / "buildings.gpkg")
    prow = []
    pipes = list(pipes) or [{"flow_type": "SAN", "d_mm": 300, "slope": 0.01, "line": [(0, 0), (5, 5)]}]  # takes no surface water
    for k, p in enumerate(pipes):
        prow.append({"pipe_id": f"P{k}", "flow_type": p.get("flow_type", "Storm"), "diameter_mm": p["d_mm"],
                     "slope": p["slope"], "us_manhole": p.get("us", f"M{k}"), "ds_manhole": p.get("ds", f"M{k}x"), "geometry": LineString(p["line"])})
    pcols = ["pipe_id", "flow_type", "diameter_mm", "slope", "us_manhole", "ds_manhole", "geometry"]
    gpd.GeoDataFrame(prow, columns=pcols, geometry="geometry", crs=CRS).to_file(d / "sewers.gpkg")
    (d / "storms.json").write_text(json.dumps({"crs": CRS, "presets": []}))
    return root
