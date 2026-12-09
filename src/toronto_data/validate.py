"""Check an area bundle (GRO-1 acceptance criteria 1-3).

    python -m toronto_data.validate data/area1 [--schema path/to/cityjson.min.schema.json]

Exit code 0 when every check passes; the report is printed and written to <bundle>/validation.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio

TOL = 0.01  # m


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("bundle", type=Path)
    ap.add_argument("--schema", type=Path)
    a = ap.parse_args(argv)
    b = a.bundle
    man = json.loads((b / "manifest.json").read_text())
    x0, y0, x1, y1 = man["bbox"]
    checks = []

    def check(name, ok, detail=""):
        checks.append({"check": name, "pass": bool(ok), "detail": detail})

    for f in ["dem_5m.tif", "impervious_fraction_5m.tif"]:
        with rasterio.open(b / f) as r:
            arr = r.read(1)
            check(f"{f}: CRS", r.crs.to_epsg() == 2952, str(r.crs))
            check(f"{f}: bbox", np.allclose(tuple(r.bounds), (x0, y0, x1, y1), atol=TOL), str(tuple(r.bounds)))
            check(f"{f}: no NaN", not np.isnan(arr).any(), f"{int(np.isnan(arr).sum())} NaN cells")
            check(f"{f}: non-empty", arr.size > 0 and np.nanmax(arr) > 0, f"shape {arr.shape}")

    for f in ["buildings.gpkg", "streets.gpkg", "parks.gpkg", "sewers.gpkg"]:
        g = gpd.read_file(b / f)
        bb = g.total_bounds
        inside = bb[0] >= x0 - TOL and bb[1] >= y0 - TOL and bb[2] <= x1 + TOL and bb[3] <= y1 + TOL
        check(f"{f}: CRS", g.crs.to_epsg() == 2952, str(g.crs))
        check(f"{f}: inside bbox", inside, str(bb.round(2).tolist()))
        check(f"{f}: non-empty", len(g) > 0, f"{len(g)} features")
        check(f"{f}: valid geometries", g.is_valid.all(), f"{int((~g.is_valid).sum())} invalid")

    bld = gpd.read_file(b / "buildings.gpkg")
    for col in ["height_avg_m", "storeys_est", "building_use", "existing_green_roof"]:
        check(f"buildings: attribute {col}", col in bld and bld[col].notna().all(),
              f"{int(bld[col].isna().sum()) if col in bld else 'missing'} empty")
    pm = gpd.read_file(b / "green_roof_permits.gpkg")
    matched = pm["bldg_id"].notna().sum() if len(pm) else 0
    check("green roofs: permits located in area are matched to a building", len(pm) > 0 and matched > 0,
          f"{matched}/{len(pm)} matched, {int(bld['existing_green_roof'].sum())} buildings flagged")

    st = json.loads((b / "storms.json").read_text())
    hist = [p for p in st["presets"] if p["type"] == "historical" and p.get("gauges")]
    check("storms: historical presets with gauges", len(hist) >= 1, f"{[p['id'] for p in hist]}")

    cj = json.loads((b / "citymodel.city.json").read_text())
    check("CityJSON: version 2.0", cj.get("version") == "2.0", cj.get("version"))
    v = np.asarray(cj["vertices"], dtype=float) * cj["transform"]["scale"] + cj["transform"]["translate"]
    check("CityJSON: vertices inside bbox", v[:, 0].min() >= x0 - TOL and v[:, 0].max() <= x1 + TOL
          and v[:, 1].min() >= y0 - TOL and v[:, 1].max() <= y1 + TOL, "")
    types = Counter(o["type"] for o in cj["CityObjects"].values())
    check("CityJSON: object types", {"Building", "TINRelief"} <= set(types), dict(types))
    open_shells = 0
    for o in cj["CityObjects"].values():
        if o["type"] != "Building":
            continue
        g = o["geometry"][0]
        solids = [g["boundaries"]] if g["type"] == "Solid" else g["boundaries"]
        for s in solids:
            e = Counter()
            for surf in s[0]:
                for ring in surf:
                    for i, j in zip(ring, ring[1:] + ring[:1]):
                        e[(i, j)] += 1
            if any(e[(j, i)] != c for (i, j), c in e.items()):
                open_shells += 1
    check("CityJSON: building shells closed and consistently oriented", open_shells == 0, f"{open_shells} solids fail")
    if a.schema:
        import jsonschema
        errs = list(jsonschema.Draft202012Validator(json.loads(a.schema.read_text())).iter_errors(cj))
        check("CityJSON: schema (cityjson.min.schema.json)", not errs, f"{len(errs)} errors; first: {errs[0].message[:200] if errs else ''}")

    ok = all(c["pass"] for c in checks)
    rep = {"bundle": str(b), "pass": ok, "checks": checks}
    (b / "validation.json").write_text(json.dumps(rep, indent=1))
    for c in checks:
        print(("PASS " if c["pass"] else "FAIL ") + c["check"] + (f"  ({c['detail']})" if c["detail"] else ""))
    print("ALL PASS" if ok else "SOME CHECKS FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
