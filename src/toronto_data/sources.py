"""Toronto open datasets used by the data pipeline (GRO-1).

All from Open Data Toronto (CKAN), Open Government Licence - Toronto
(https://open.toronto.ca/open-data-license/). Sizes as listed in the CKAN
catalogue on 2026-12-09; the download checks them.
"""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

CKAN = "https://ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action/package_show?id="

# package -> (resource name in CKAN, expected bytes)
SOURCES = {
    "3d-massing": ("3DMassingShapefile_2025_WGS84.zip", 81415175),
    "triangular-irregular-network-tin": ("triangular-irregular-network", 188200285),
    "sewer-gravity-mains": ("Sewer Gravity Main - 2952.gpkg", 59088896),
    "toronto-centreline-tcl": ("Centreline - Version 2 - 2952.gpkg", 29499392),
    "green-spaces": ("Green Spaces - 2952.gpkg", 8916992),
    "zoning-by-law": ("Zoning Area - 2952.gpkg", 20865024),
    "forest-and-land-cover": ("2018 Tree Canopy Study Geodatabase", 436398730),
    "building-permits-green-roofs": ("Building Permits - Green Roofs Data.csv", None),
    "rain-gauge-locations-and-water-collected": (
        "rain-gauge-locations-and-water-collected-july-8-2013-wgs84", None),
    "rain-gauge-locations-and-precipitation": ("precipitation-data-2024", 313455846),
}

# Paths of the files inside raw/<package>/ after download (and unzip).
FILES = {
    "massing": "3d-massing/x/3DMassingShapefile_2025_WGS84.shp",
    "tin": "triangular-irregular-network-tin/x/2023_TIN.shp",
    "sewer": "sewer-gravity-mains/sewer-gravity-main-2952.gpkg",
    "centreline": "toronto-centreline-tcl/centreline-version-2-2952.gpkg",
    "greenspace": "green-spaces/green-spaces-2952.gpkg",
    "zoning": "zoning-by-law/zoning-area-2952.gpkg",
    "landcover": "forest-and-land-cover/x/LandCover2018.gdb",
    "greenroofs": "building-permits-green-roofs/building-permits-green-roofs-data.csv",
    "rain2013": "rain-gauge-locations-and-water-collected/x/July8,2013_RainData_wgs84.shp",
    "rain2024": "rain-gauge-locations-and-precipitation/precipitation-data-2024.csv",
}


def download(raw: Path) -> None:
    """Download every source into raw/<package>/ and unzip archives into x/."""
    import zipfile

    raw.mkdir(parents=True, exist_ok=True)
    for pkg, (name, size) in SOURCES.items():
        meta = json.load(urllib.request.urlopen(CKAN + pkg))["result"]
        res = next(r for r in meta["resources"] if r["name"] == name)
        target = raw / pkg / os.path.basename(res["url"])
        target.parent.mkdir(exist_ok=True)
        if not target.exists() or (size and target.stat().st_size != size):
            print(f"download {pkg}: {res['url']}")
            urllib.request.urlretrieve(res["url"], target)
        if size and target.stat().st_size != size:
            raise RuntimeError(f"{target}: {target.stat().st_size} bytes, expected {size}")
        if target.suffix == ".zip" and not (target.parent / "x").exists():
            zipfile.ZipFile(target).extractall(target.parent / "x")


if __name__ == "__main__":
    import sys

    download(Path(sys.argv[1] if len(sys.argv) > 1 else "raw"))
