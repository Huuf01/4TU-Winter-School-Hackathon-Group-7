# Data layer

**Start here if you work with the Toronto data.** One area bundle per study area under `data/<area>/`, built by `src/toronto_data/` from Toronto open data (Open Government Licence – Toronto). The engine/viewer contract is in [[api-contract|API contract]].

The study area is not final: the citywide rerun of Kaur et al. (2025) is meant to choose it. `area1` (Downtown West: Liberty Village / King West / Fort York) is the project brief's candidate; a new area is one command (below).

## What is in `data/area1/`

| File | Content |
|---|---|
| `dem_5m.tif` | 5 m terrain, float32, m (CGVD2013). Linear interpolation on the city's 2023 LiDAR TIN; no gaps |
| `impervious_fraction_5m.tif` | share of each 5 m cell that is building, road or other paved (Land Cover 2018, rasterised at 1 m) |
| `buildings.gpkg` | 3D Massing 2025 footprints: `bldg_id`, `height_avg_m`, `height_max_m`, `base_above_ground_m`, `dem_ground_elev_m`, `roof_elev_m`, `storeys_est`, `building_use`, `zone_code`, `existing_green_roof`, `green_roof_permit`, `footprint_area_m2` |
| `green_roof_permits.gpkg` | green-roof building permits located by address, with matched `bldg_id` and distance |
| `streets.gpkg` | street centrelines with name and road class |
| `parks.gpkg` | parks and green spaces |
| `sewers.gpkg` | gravity sewer mains: `flow_type` (Combined, Storm, SAN, CSO …), `diameter_mm`, `us_invert_m`, `ds_invert_m`, `slope`, `length_m`, manholes |
| `storms.json` | storm presets: 8 July 2013 (35 gauge totals), 16 July 2024 (5-min gauges: total, peak 5 min, peak 60 min), synthetic parameter list |
| `citymodel.city.json` | the same area as a **semantic 3D city model** (below) |
| `web/buildings_4326.geojson` | buildings in EPSG:4326 for MapLibre fill-extrusion (`height_avg_m`, `base_above_ground_m`) |
| `manifest.json`, `validation.json` | what was built, counts, and the check results |

All layers: **EPSG:2952** (NAD83(CSRS) / MTM zone 10, the City's own CRS), one bounding box. Only `web/` is EPSG:4326.

## The 3D city model (CityGML)

Toronto publishes no CityGML, so the bundle converts the open data into the **CityGML 3.0 data model, encoded as CityJSON 2.0** (`citymodel.city.json`). CityJSON is one of the three CityGML encodings (GML/XML, CityJSON, 3DCityDB database); it reads directly in Python (`cjio`), in viewers (ninja.cityjson.org, Azul), converts to CityGML XML (`citygml-tools`), and imports into 3DCityDB v5 for the 3DCityDB-Tools QGIS plugin.

| CityGML module | CityJSON type | From |
|---|---|---|
| Building | `Building`, LoD1.2 `Solid` with Ground/Roof/WallSurface | 3D Massing 2025, base and roof from the DEM + massing heights |
| Relief | `TINRelief` | city TIN (2023 LiDAR) |
| Transportation | `Road`, LoD0 lines | street centreline |
| LandUse | `LandUse`, LoD0 surfaces | Green Spaces |
| Generics | `GenericCityObject` (`function: sewer gravity main`) | sewer mains at invert elevation |

CityGML has no utility-network module; the Utility Network ADE was not used (time). Building attributes are the same as in `buildings.gpkg`.

## Known limits (read before using a field)

- `storeys_est` = `height_avg_m / 3.0 m`, an assumption; 3D Massing has no storey count.
- `building_use` comes from **zoning**, not actual use; `unknown` for buildings outside the Zoning By-law 569-2013 area layer (about half of area1).
- `existing_green_roof`: permits located by interpolating the street number along the centreline, then the nearest building within 30 m. Approximate.
- Impervious classes: building, road and "other" (assumed other paved; not checked in the land-cover metadata).
- 3D Massing's own ground elevation (`massing_surf_elev_m`) differs from the DEM by tens of metres for some buildings, so heights are put on the DEM.
- Sewer inverts ≤ 30 m are treated as errors and emptied (`invert_flag`).
- Rain gauge time stamps: time zone not stated by the City. 2013 `Volume` unit not stated (read as mm).

## Rebuild or add an area

```bash
python -m toronto_data.sources ~/toronto/raw        # download (≈1.1 GB) and unzip
cd src && python -m toronto_data.build --raw ~/toronto/raw --area area1 --out ../data/area1
python -m toronto_data.validate ../data/area1
# another area:
python -m toronto_data.build --raw ~/toronto/raw --area myarea --bbox -79.43 43.63 -79.40 43.65 --out ../data/myarea
```

Needs Python 3.12 with geopandas, pyogrio, shapely, pyproj, rasterio, scipy, matplotlib (`requirements-data.txt`). Area1 builds in about 10 s.

## Decisions

- **CityJSON 2.0 as the CityGML encoding**: lightest of the three encodings for Python and web, convertible to GML and 3DCityDB. *Ruled out:* CityGML XML as working format (heavy to parse), 3DCityDB as the only store (needs a database server for every teammate).
- **Building elevations on the DEM**, not on 3D Massing `SURF_ELEV`. *Ruled out:* `SURF_ELEV`, wrong by tens of metres for part of the buildings.
- **Small bundles in plain Git**, area1 is 11 MB. Citywide outputs go through Git LFS only if they are shared.
