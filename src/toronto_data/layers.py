"""Build the layers of one area bundle from the raw Toronto files (GRO-1).

Every function takes the raw folder and the area box (EPSG:2952) and returns a
GeoDataFrame or a numpy grid in EPSG:2952. Choices that are assumptions, not
source facts, are named ASSUMPTION and carried into the output attributes.
"""

from __future__ import annotations

import re
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer
from shapely.geometry import Point, box

from .areas import CELL, CRS
from .sources import FILES

STOREY_HEIGHT_M = 3.0  # ASSUMPTION: storeys = AVG_HEIGHT / 3.0 m; 3D Massing has no storey count
IMPERVIOUS_CLASSES = {5: "building", 6: "road", 7: "other"}  # ASSUMPTION: "other" = other paved surface, not checked in the land cover metadata


def _clip(gdf: gpd.GeoDataFrame, bx: tuple) -> gpd.GeoDataFrame:
    g = box(*bx)
    gdf = gdf[gdf.intersects(g)].copy()
    gdf["clipped_at_edge"] = ~gdf.within(g)
    gdf["geometry"] = gdf.geometry.intersection(g)
    return gdf[~gdf.geometry.is_empty]


# ---------------------------------------------------------------- terrain
def tin_triangles(raw: Path, bx: tuple, buffer: float = 50.0):
    """Triangles of the city TIN (2023 LiDAR, CGVD2013) around the box: (n,3,3) xyz."""
    x0, y0, x1, y1 = bx
    tin = gpd.read_file(raw / FILES["tin"], bbox=(x0 - buffer, y0 - buffer, x1 + buffer, y1 + buffer),
                        columns=["Avg_Elev"])
    c = shapely.get_coordinates(tin.geometry.values, include_z=True)
    n = len(tin)
    if len(c) != 4 * n:
        raise ValueError("TIN polygons are not all triangles")
    return c.reshape(n, 4, 3)[:, :3, :]


def dem_5m(tri: np.ndarray, bx: tuple):
    """5 m DEM: linear interpolation on the city TIN at cell centres; gaps filled with the nearest cell."""
    from matplotlib.tri import LinearTriInterpolator, Triangulation
    from scipy import ndimage

    xy = np.round(tri[:, :, :2].reshape(-1, 2), 3)
    pts, first, inv = np.unique(xy, axis=0, return_index=True, return_inverse=True)
    z = tri[:, :, 2].reshape(-1)[first]
    t = Triangulation(pts[:, 0], pts[:, 1], inv.reshape(-1, 3))
    x0, y0, x1, y1 = bx
    nx, ny = int(round((x1 - x0) / CELL)), int(round((y1 - y0) / CELL))
    xc = x0 + CELL * (np.arange(nx) + 0.5)
    yc = y1 - CELL * (np.arange(ny) + 0.5)  # north-up rows
    X, Y = np.meshgrid(xc, yc)
    dem = LinearTriInterpolator(t, z)(X, Y).filled(np.nan).astype("float32")
    gaps = np.isnan(dem)
    if gaps.any():
        idx = ndimage.distance_transform_edt(gaps, return_distances=False, return_indices=True)
        dem = dem[tuple(idx)]
    return dem, int(gaps.sum())


def sample(grid: np.ndarray, bx: tuple, x, y):
    x0, _, _, y1 = bx
    c = np.clip(((np.asarray(x) - x0) / CELL).astype(int), 0, grid.shape[1] - 1)
    r = np.clip(((y1 - np.asarray(y)) / CELL).astype(int), 0, grid.shape[0] - 1)
    return grid[r, c]


# ---------------------------------------------------------------- buildings
USE_BY_ZONE = [  # ASSUMPTION: zone symbol prefix -> use class (Toronto Zoning By-law 569-2013 symbols, not checked against the by-law text)
    (r"^(CR|CRE)$", "mixed_residential_commercial"),
    (r"^R", "residential"),
    (r"^(C|CL)$", "commercial"),
    (r"^E", "employment_industrial"),
    (r"^I", "institutional_civic"),
    (r"^O", "open_space"),
    (r"^U", "utility_transportation"),
]


def use_class(zone: str | None) -> str:
    for pat, cls in USE_BY_ZONE:
        if isinstance(zone, str) and re.match(pat, zone):
            return cls
    return "unknown"


def buildings(raw: Path, bx: tuple, dem: np.ndarray) -> gpd.GeoDataFrame:
    t = Transformer.from_crs(CRS, "EPSG:3857", always_xy=True)
    xs, ys = t.transform([bx[0], bx[2], bx[0], bx[2]], [bx[1], bx[1], bx[3], bx[3]])
    m = gpd.read_file(raw / FILES["massing"], bbox=(min(xs), min(ys), max(xs), max(ys)),
                      fid_as_index=True, engine="pyogrio")
    m = m.set_crs("EPSG:3857", allow_override=True).to_crs(CRS)  # file name says WGS84, .prj says 3857
    m["geometry"] = shapely.force_2d(shapely.make_valid(m.geometry.values))
    m = m[m.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
    m["bldg_id"] = ["TO3DM2025-" + str(i) for i in m.index]
    m = _clip(m, bx)
    m["geometry"] = m.geometry.apply(lambda g: g if g.geom_type in ("Polygon", "MultiPolygon")
                                     else shapely.MultiPolygon([p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon"]))
    m = m[~m.geometry.is_empty]
    out = gpd.GeoDataFrame({
        "bldg_id": m["bldg_id"],
        "height_avg_m": m["AVG_HEIGHT"].round(2),
        "height_max_m": m["MAX_HEIGHT"].round(2),
        "base_above_ground_m": m["MIN_HEIGHT"].round(2),
        "massing_surf_elev_m": m["SURF_ELEV"].round(2),
        "massing_roof_elev_m": m["HEIGHT_MSL"].round(2),
        "height_source": m["HEIGHT_SRC"],
        "footprint_area_m2": m.geometry.area.round(1),
        "clipped_at_edge": m["clipped_at_edge"],
    }, geometry=m.geometry, crs=CRS)
    out["storeys_est"] = np.maximum(1, np.round(out["height_avg_m"] / STOREY_HEIGHT_M)).astype(int)
    out["storeys_source"] = f"estimate: height_avg_m / {STOREY_HEIGHT_M} m"
    rp = out.geometry.representative_point()
    out["dem_ground_elev_m"] = sample(dem, bx, rp.x, rp.y).round(2)
    out["roof_elev_m"] = (out["dem_ground_elev_m"] + out["height_avg_m"]).round(2)
    z = gpd.read_file(raw / FILES["zoning"], bbox=bx, columns=["ZN_ZONE", "GEN_ZONE"])
    j = gpd.sjoin(gpd.GeoDataFrame(geometry=rp, crs=CRS), z[["ZN_ZONE", "geometry"]], how="left", predicate="within")
    j = j[~j.index.duplicated()]
    out["zone_code"] = j["ZN_ZONE"].reindex(out.index)
    out["building_use"] = out["zone_code"].map(use_class)  # "unknown" where the Zoning Area layer has no zone (e.g. areas outside By-law 569-2013)
    out["building_use_source"] = "zoning area (proxy, not actual use)"
    return out.reset_index(drop=True)


# ---------------------------------------------------------------- green roofs
def green_roofs(raw: Path, bx: tuple, bld: gpd.GeoDataFrame, streets_all: gpd.GeoDataFrame):
    """Locate green-roof permits by address interpolation on the street centreline and flag the building."""
    p = pd.read_csv(raw / FILES["greenroofs"], dtype=str, encoding="utf-8", encoding_errors="replace")
    p = p[p["STATUS"].str.strip() != "Cancelled"]
    st = streets_all.copy()
    st["NAME_U"] = st["LINEAR_NAME"].str.upper()
    hits = []
    for _, r in p.iterrows():
        m = re.match(r"\d+", str(r["STREET_NUM"]))
        if not m:
            continue
        num, name = int(m.group()), str(r["STREET_NAME"]).strip().upper()
        d = str(r["STREET_DIRECTION"]).strip()[:1]
        cand = st[st["NAME_U"] == name]
        if d:
            cand = cand[cand["LINEAR_NAME_DIR"].fillna("").str[:1] == d]
        for _, s in cand.iterrows():
            for side, sign in (("L", 1), ("R", -1)):
                a, b = s.get(f"BEGIN_ADDR_{side}"), s.get(f"END_ADDR_{side}")
                par = s.get(f"PARITY_{side}")
                if pd.isna(a) or pd.isna(b) or not (min(a, b) <= num <= max(a, b)):
                    continue
                if (par == "E" and num % 2) or (par == "O" and not num % 2):
                    continue
                line = shapely.line_merge(s.geometry) if s.geometry.geom_type == "MultiLineString" else s.geometry
                if line.geom_type != "LineString":
                    continue
                f = 0.5 if a == b else (num - a) / (b - a)
                pt = line.interpolate(f, normalized=True)
                q = line.interpolate(min(1, f + 0.01), normalized=True)
                o = line.interpolate(max(0, f - 0.01), normalized=True)
                vx, vy = q.x - o.x, q.y - o.y
                nrm = np.hypot(vx, vy) or 1
                pt = Point(pt.x - sign * vy / nrm * 12, pt.y + sign * vx / nrm * 12)  # 12 m to the side of the street (ASSUMPTION)
                hits.append({"permit": r["PERMIT_NUM"], "status": r["STATUS"].strip(),
                             "address": f"{num} {r['STREET_NAME']} {r['STREET_TYPE']} {r['STREET_DIRECTION']}".strip(),
                             "green_roof_area_m2": pd.to_numeric(r["GREEN_ROOF_AREA"], errors="coerce"),
                             "geometry": pt})
                break
            else:
                continue
            break
    pts = gpd.GeoDataFrame(hits, geometry="geometry", crs=CRS) if hits else gpd.GeoDataFrame(
        columns=["permit", "status", "address", "green_roof_area_m2", "geometry"], geometry="geometry", crs=CRS)
    pts = pts[pts.within(box(*bx))]
    j = gpd.sjoin_nearest(pts, bld[["bldg_id", "geometry"]], how="left", max_distance=30, distance_col="match_distance_m")
    j = j[~j.index.duplicated()]
    bld = bld.copy()
    flag = j.dropna(subset=["bldg_id"]).groupby("bldg_id").agg(
        green_roof_permit=("permit", lambda s: ";".join(sorted(set(s)))),
        green_roof_area_m2=("green_roof_area_m2", "sum"))
    bld = bld.merge(flag, left_on="bldg_id", right_index=True, how="left")
    bld["existing_green_roof"] = bld["green_roof_permit"].notna()
    return bld, j.drop(columns=["index_right"], errors="ignore").reset_index(drop=True)


# ---------------------------------------------------------------- surface
def impervious_fraction(raw: Path, bx: tuple):
    """Share of each 5 m cell covered by building/road/other paved (Land Cover 2018), rasterised at 1 m."""
    from rasterio import features
    from rasterio.transform import from_origin

    lc = gpd.read_file(raw / FILES["landcover"], bbox=bx, columns=["gridcode", "Desc"])
    x0, y0, x1, y1 = bx
    nx, ny = int(round(x1 - x0)), int(round(y1 - y0))
    cls = features.rasterize(((g, int(c)) for g, c in zip(lc.geometry, lc.gridcode) if g is not None),
                             out_shape=(ny, nx), transform=from_origin(x0, y1, 1, 1), fill=0, dtype="uint8")
    imp = np.isin(cls, list(IMPERVIOUS_CLASSES)).astype("float32")
    k = int(CELL)
    frac = imp.reshape(ny // k, k, nx // k, k).mean(axis=(1, 3))
    return frac.astype("float32"), int((cls == 0).sum())


def streets(raw: Path, bx: tuple):
    c = gpd.read_file(raw / FILES["centreline"], bbox=(bx[0] - 300, bx[1] - 300, bx[2] + 300, bx[3] + 300))
    keep = _clip(c, bx)[["CENTRELINE_ID", "LINEAR_NAME_FULL", "FEATURE_CODE_DESC", "JURISDICTION", "clipped_at_edge", "geometry"]]
    keep = keep.rename(columns={"CENTRELINE_ID": "street_id", "LINEAR_NAME_FULL": "name", "FEATURE_CODE_DESC": "road_class",
                                "JURISDICTION": "jurisdiction"})
    return keep, c


def parks(raw: Path, bx: tuple):
    g = _clip(gpd.read_file(raw / FILES["greenspace"], bbox=bx), bx)
    return g[["AREA_ID", "AREA_CLASS", "AREA_NAME", "clipped_at_edge", "geometry"]].rename(
        columns={"AREA_ID": "park_id", "AREA_CLASS": "area_class", "AREA_NAME": "name"})


def sewers(raw: Path, bx: tuple):
    s = _clip(gpd.read_file(raw / FILES["sewer"], bbox=bx), bx)
    num = lambda c: pd.to_numeric(s[c].replace("None", np.nan), errors="coerce")
    out = gpd.GeoDataFrame({
        "pipe_id": s["Sewer Gravity Asset Identification"],
        "flow_type": s["Sewer Gravity Flow Type"],
        "diameter_mm": num("Sewer Gravity Diameter"),
        "shape": s["Sewer Gravity Main Shape"],
        "material": s["Sewer Gravity Material"],
        "install_year": pd.to_datetime(s["Sewer Gravity Install Date"].replace("None", np.nan), errors="coerce").dt.year,
        "us_invert_m": num("Upstream Elevation"),
        "ds_invert_m": num("Downstream Elevation"),
        "length_m": num("Sewer Gravity Measured Length"),
        "us_manhole": s["Sewer Gravity Upstream Maintenance Hole"],
        "ds_manhole": s["Sewer Gravity Downstream Maintenance Hole"],
        "trunk": s["Sewer Gravity Trunk Sewer"],
        "clipped_at_edge": s["clipped_at_edge"],
    }, geometry=s.geometry, crs=CRS)
    bad = (out[["us_invert_m", "ds_invert_m"]] <= 30).any(axis=1)  # ASSUMPTION: invert <= 30 m is a data error (lake level ~75 m)
    out["invert_flag"] = np.where(bad, "implausible invert set to empty", "")
    out.loc[out["us_invert_m"] <= 30, "us_invert_m"] = np.nan
    out.loc[out["ds_invert_m"] <= 30, "ds_invert_m"] = np.nan
    ok = out["length_m"] > 0
    out["slope"] = ((out["us_invert_m"] - out["ds_invert_m"]) / out["length_m"]).where(ok).round(5)
    return out


# ---------------------------------------------------------------- storms
def storms(raw: Path, bx: tuple) -> dict:
    import zipfile

    cx, cy = (bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2
    presets = []

    shp = raw / FILES["rain2013"]
    if not shp.exists():
        z = next((raw / "rain-gauge-locations-and-water-collected").glob("*.zip"))
        zipfile.ZipFile(z).extractall(z.parent / "x")
    g = gpd.read_file(shp).to_crs(CRS)
    vol = pd.to_numeric(g["Volume"], errors="coerce")
    gauges = [{"gauge_id": str(i), "x": round(p.x, 1), "y": round(p.y, 1), "total_mm": None if pd.isna(v) else float(v),
               "return_period_class": str(rp)} for i, p, v, rp in zip(g.get("COLE_ID", g.index), g.geometry, vol, g.get("Return", ""))]
    presets.append({"id": "hist-2013-07-08", "name": "8 July 2013 storm (gauge totals)", "type": "historical",
                    "source": "Open Data Toronto, rain-gauge-locations-and-water-collected (July 8, 2013)",
                    "fields": "Volume = amount of rain collected (unit not stated in readme; values read as mm); Return = return-period class as given",
                    "gauges": gauges})

    t = pd.read_csv(raw / FILES["rain2024"], usecols=["name", "date", "rainfall", "longitude", "latitude"],
                    parse_dates=["date"])
    w = t[(t.date >= "2024-07-15 12:00") & (t.date < "2024-07-17 12:00")].copy()
    tr = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
    gauges = []
    for name, d in w.groupby("name"):
        d = d.set_index("date").sort_index()
        r = d["rainfall"].fillna(0)
        x, y = tr.transform(d["longitude"].iloc[0], d["latitude"].iloc[0])
        gauges.append({"gauge_id": name, "x": round(x, 1), "y": round(y, 1),
                       "total_mm": round(float(r.sum()), 1),
                       "peak_5min_mm": round(float(r.max()), 2),
                       "peak_60min_mm": round(float(r.rolling("60min").sum().max()), 1),
                       "missing_5min_steps": int(d["rainfall"].isna().sum())})
    presets.append({"id": "hist-2024-07-16", "name": "16 July 2024 storm (5-min gauges)", "type": "historical",
                    "source": "Open Data Toronto, rain-gauge-locations-and-precipitation, precipitation-data-2024.csv",
                    "window": "2024-07-15 12:00 to 2024-07-17 12:00, gauge time stamps (time zone not stated in readme)",
                    "gauges": gauges})
    for p in presets:
        valid = [q for q in p["gauges"] if q.get("total_mm") is not None]
        if valid:
            n = min(valid, key=lambda q: np.hypot(q["x"] - cx, q["y"] - cy))
            p["nearest_gauge_to_area"] = {"gauge_id": n["gauge_id"], "distance_m": round(float(np.hypot(n["x"] - cx, n["y"] - cy))),
                                          "total_mm": n["total_mm"]}
    presets.append({"id": "synthetic", "type": "synthetic",
                    "parameters": ["total_mm", "duration_h", "hyetograph", "cell_centre_xy", "cell_radius_m", "track_azimuth_deg", "track_speed_kmh"],
                    "note": "No design-storm values set here: a return-period preset needs a cited IDF source first."})
    return {"crs": CRS, "presets": presets}
