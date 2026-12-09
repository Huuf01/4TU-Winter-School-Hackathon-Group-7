# City-wide screen (Milestone 0)

A rerun of the flood-susceptibility approach of Kaur et al. (2025, *J Flood Risk Management* 18(2):e70051, [doi:10.1111/jfr3.70051](https://doi.org/10.1111/jfr3.70051)) on the whole City of Toronto with open data, built in GRO-7. It answers: **given a rain field, where do basement-flooding reports rise, and does the pilot area stand out?** Code: `src/citywide_screen/`. Results: `data/citywide/`. The area bundles and the flood engine are in [[data-layer|Data layer]] and [[flood-engine|Flood engine]].

## Result in short

- The model beats "past hits only" when a storm is held out (AUC 0.87 against 0.72), but **barely beats "rain only"** (0.85). About 82 % of its gain comes from the seven rain features. In plain words: the screen mostly says *where it rains hard*, not *which neighbourhood is weak*.
- **Trust the ranking of areas, not the totals.** For 8 July 2013 the final model gives about 2,200 extra reports against 4,213 observed.
- **Area 1 (Downtown West) is mid-field**: rank 76 of 139 candidate windows; hit in 2 of 14 storms (July 2013, August 2018).
- Strongest candidates: Downsview/Wilson (York Centre), Oakwood/St. Clair West (Davenport), York South-Weston, Eglinton-Lawrence. Table below.
- The study area is **not decided**: the team is considering a city-wide service instead of one pilot box (Philipp, 9 Dec 2026).

## Method

| Step | What | Script |
|---|---|---|
| Units | Postal area (FSA, Statistics Canada 2021) × ward. 311 reports carry the 44 wards until 2017 and the 25 wards from 2018, so there are two unit sets: 158 and 132 units with at least 200 buildings (median about 2,300–2,800 buildings, 3–4 km²) | `units.py` |
| Storms | The 14 summer storms (May–October, 2010–2026) with a clear spike of sewer-backup reports in 311 | `rain.py` |
| Target | 311 reports "Sewer Service Line-Blocked" + "Sewer main-Backup" in the storm window minus the unit's normal summer rate, floored at 0. "Hit" = at least 3 extra reports | `m1lib.py` |
| Rain | Per storm and gauge from the 5-minute data: peak 5/15/60/120 min, highest 24 h, rain in the 7 and 30 days before. Inverse-distance interpolation to the buildings of each unit (Kaur p. 7 uses IDW) | `rain.py` |
| Static features | Terrain (10 m, from the city TIN: elevation, slope, curvature, sink depth, TWI, SPI), Land Cover 2018, buildings (3D Massing), sewers (density, combined/storm/sanitary share, diameter, year) | `terrain.py`, `landcover.py`, `units.py` |
| Model | XGBoost with Kaur's settings (Table 4, p. 12: 100 trees, depth 6, learning rate 0.05, gamma 0, colsample 0.75, subsample 0.5), Poisson count with the number of buildings as offset | `m1lib.py`, `model.py` |
| Outputs | Expected extra reports and hit probability per unit piece, for the 14 storms and for any synthetic rain | `outputs.py`, `synthetic.py` |

## Tests

AUC for "hit" (0.5 = chance). Source: `data/citywide/metrics.json`, `extra_checks.json`.

| Test | Model | Rain only | Past hits only (same unit) | Size only (buildings) |
|---|---|---|---|---|
| One storm held out, all pairs (n = 2,082, 355 hits) | **0.865** | 0.852 | 0.724 | 0.721 |
| One storm held out, mean per storm | **0.884** | 0.872 | 0.788 | 0.763 |
| Hindcast 2024 (trained without both 2024 storms), all pairs | **0.881** | 0.849 | 0.816 | 0.720 |
| Hindcast 2024, mean of the two storms | 0.900 | 0.845 | **0.922** | 0.745 |
| Strict hindcast 2024 (trained on storms before 2024 only), all pairs | **0.911** | 0.907 | 0.689 ¹ | – |
| One ward held out, all pairs | 0.902 | **0.908** | not defined | 0.721 |

¹ Past hits from the 2018 and 2019 storms only (same ward system), so weaker than in the rows above.

- Per storm, the model is better than "past hits only" in 12 of 14, equal in 1, worse in 1 (16 July 2024).
- "Size only" reaches 0.72: larger units pass the 3-report threshold more easily. Part of every AUC here is size.
- Amounts when the storm is held out (observed | model): July 2013 4,213 | 470; June 2010 330 | 1,160; July 2024 808 | 777. Strict hindcast: July 2024 808 | 1,389; August 2024 114 | 519.
- Kaur et al. report a test AUC of 0.96 on a random 70/30 split of the same 2013 storm (Table 5, p. 12) and 0.84–0.85 on the 2005 storm (Table 6, p. 15). Only the second is comparable to "one storm held out".

## Candidate study areas

Windows of 2,250 × 1,450 m (the size of Area 1), moved in 250 m steps; values are sums over the buildings in the window. Within a unit, reports are spread evenly over its buildings: **there is no observation finer than the unit**. Three criteria, ranked together by the mean of their percentile ranks: (1) model with the same rain everywhere, (2) observed extra reports in the 13 storms without July 2013, (3) number of storms with at least 3 observed extra reports. Source: `candidates_top_pct_mean.csv`, `area1.json`.

| Rank | Centre | Ward | FSA | Buildings | Model, same rain | Observed without 2013 | Storms hit (of 14) | Combined-sewer share |
|---|---|---|---|---|---|---|---|---|
| 1 | 43.73 N, 79.49 W | York Centre | M3M/M3K/M3L | 3,095 | 10.5 | 100.1 | 7 | 0.00 |
| 2 | 43.69 N, 79.45 W | Davenport | M6E/M6C/M6M | 6,280 | 9.7 | 74.3 | 8 | 0.72 |
| 3 | 43.72 N, 79.49 W | York South-Weston | M6L/M3M | 2,450 | 9.1 | 68.0 | 7 | 0.00 |
| 4 | 43.75 N, 79.45 W | York Centre | M3H/M3K/M3J | 3,025 | 9.7 | 82.7 | 6 | 0.00 |
| 5 | 43.74 N, 79.44 W | York Centre | M3H/M5M/M6A | 3,199 | 9.9 | 79.7 | 6 | 0.02 |
| 6 | 43.71 N, 79.30 W | Beaches-East York | M4B/M1L | 4,033 | 9.7 | 53.1 | 8 | 0.17 |
| 7 | 43.73 N, 79.41 W | Eglinton-Lawrence | M5M/M4N/M4R | 5,316 | 12.5 | 52.5 | 6 | 0.18 |
| **76 of 139** | **Area 1 Downtown West** | Spadina-Fort York, Davenport, Parkdale-High Park | M6J/M5V/M6K | 2,106 | 3.3 | 26.8 | 2 | – |

A window just north of Area 1 (43.65 N, 79.42 W, overlapping it) ranks 8th by observed reports without 2013. Because the static features carry little in the tests, criterion (1) is the weakest of the three.

Maps: `data/citywide/m1_map_candidates.png`, `m1_map_storms.png`.

## What this means for the project brief

- "Area 1 falls inside Kaur's High / Very High zone": true by eye for the **2013 storm map** (Fig. 8, p. 14). Kaur et al. state that their maps depend on the storm and its track (p. 17); for the 2005 storm their high zone is in the north (p. 13). Our 14 storms show Area 1 hit in 2.
- "Kaur et al.'s >78 mm / 2 h high-risk threshold": in the paper this is an observation about the 2013 storm (p. 13), not a general threshold.
- "100-year 3 h = 79 mm": given in Kaur (p. 12–13) without a source for the value.
- Cross-check with Kaur's zones: for the 2013 storm, 91 % of the model's extra reports lie west of the city's building centroid (observed 96 %, buildings 54 %); Kaur's high zone is in the west (p. 12).

## Run it

```bash
pip install -r requirements-data.txt -r requirements-screen.txt
cd src/citywide_screen
# synthetic rain on the shipped model (no raw data needed), output in data/citywide/synthetic/
python synthetic.py ../../data/citywide --name block80 --block 80 120
python synthetic.py ../../data/citywide --name cell --block 80 120 --cell 311700 4833300 5000 --azimuth 60 --track-km 15
python synthetic.py ../../data/citywide --name replay13_east --replay 2013-07-07 --shift 8000 0
```

A synthetic run takes a few seconds and writes a GeoPackage (`expected_extra_reports`, `p_hit`, `per_1000_bld`, `beyond_observed`), a map and a JSON note with the assumptions. Rain above the range seen in training (peak 60 min 72.6 mm, 120 min 96.2 mm, 24 h 117.3 mm) is flagged: tree models do not extrapolate.

Rebuilding from raw data (`terrain.py`, `landcover.py`, `units.py`, `rain.py`, `model.py`, `outputs.py`, each `<raw> <out>`) takes about 8 minutes and needs, beyond `toronto_data.sources`: rain-gauge CSVs 2017, 2018, 2019, 2026 and `RAINDATA_Historical.zip` (Open Data Toronto), the 25-ward and 44-ward boundaries (Open Data Toronto), FSA boundaries 2021 (Statistics Canada, digital boundary file), and the 311 extracts `water311.csv` and `events_sewerbackup.csv` (derived from Open Data Toronto 311 service requests 2010–2026; not in the repo).

## Files in `data/citywide/`

| File | Content |
|---|---|
| `m1_atoms.gpkg` | 236 unit pieces (FSA × ward 2010 × ward 2018) with buildings, EPSG:2952. Per storm `mu_<yyyymmdd>` (expected extra reports), `p_<yyyymmdd>` (hit probability), `obs_<yyyymmdd>` (observed, spread from the unit); `mu_U24`, `mu_U13` (same rain everywhere); static features |
| `candidates.gpkg`, `candidates_top_*.csv`, `area1.json` | candidate windows, Area 1 |
| `metrics.json`, `extra_checks.json`, `test_a_je_sturm.csv`, `test_b_2024.csv`, `importance.csv` | test results (column names partly German) |
| `samples.csv`, `atoms.gpkg`, `atoms_stats.csv`, `atoms_observed_excess.csv`, `storms.csv`, `rain_gauge_features.csv`, `rain_training_range.csv`, `hit_calibration.csv`, `m1_model.json` | what `synthetic.py` and a retraining need |
| `synthetic/` | five examples (JSON note + map) |

Data: contains information licensed under the Open Government Licence – Toronto; FSA boundaries adapted from Statistics Canada, 2021 Census boundary files (Statistics Canada Open Licence).

## Known limits

- **Reports are not floods.** 311 counts calls; willingness to call, high-rises (one building, many households) and building age distort it.
- **Coarse units** of a few km². The screen names a neighbourhood, not a street or a building.
- **Few storms (14).** The model can recognise storms instead of understanding rain: the same rain "as in 2013" everywhere gives 1,892 extra reports, "as in 2024" gives 902, although the peaks are similar.
- **Rain:** time zone of the gauge stamps is not stated by the City; 22–49 gauges smooth thunderstorm cells; 8 gauges without coordinates are dropped for 2010, 2 for 2011; the 2011 storm has no 30-day record before it.
- **Hit probability** is calibrated on the same out-of-fold predictions it is checked on.
- **Not rebuilt from Kaur:** groundwater level, lithology, NDVI, distance to rivers and ponds, drainage density. Different from Kaur: areas instead of 30 m cells, report counts instead of 1,535 point locations, 14 storms instead of one, rain intensities instead of one total, the real sewer network instead of roads as a proxy.
- Land-cover class "other" is taken as paved, as in the data layer.
- Code comments and log messages are in German.

## Parameters without a source (proposals)

DEM cell 10 m; floor tan β = 0.001 in the TWI; land-cover raster 2 m; unit needs at least 200 buildings; IDW power 2 (Kaur names none); storm window padded ± 12 h; 7-day antecedent rain; gauge rejected above 10 % missing values, above 30 mm in 5 min, or when its 24 h total is below 20 % of the median of its 5 nearest gauges (if that median exceeds 10 mm); normal rate from May–October without event days; candidate grid 50 m, step 250 m, equal weights of the three percentile ranks; "same rain everywhere" = median of the units on 16 July 2024; block rain and linearly tapering storm cell in `synthetic.py`.

## Decisions

- **Kaur's XGBoost settings kept.** Tried 300 and 600 trees and higher learning rates: AUC with a storm held out rises from 0.865 to at most 0.879, but the amounts for held-out storms get worse (mean absolute log error of the storm totals 0.63 → 0.75–0.83). *Ruled out:* tuning beyond the paper for a gain inside the noise of 14 storms.
- **Extra reports as target, not raw counts:** storm windows are 1–10 days long; the normal rate grows with the days, the storm does not.
- **No "past flooding" feature in the model:** adding each unit's history from the other storms changes the AUC from 0.865 to 0.868. *Ruled out.*
- **Not used as features:** the City's basement-flooding study areas and backflow-valve subsidies per ward (both are consequences of past flooding); green-roof permits (FSA only).
- **Request for point-level flood locations** (City, or Kaur et al.) not sent: no answer could arrive before the pitch. Only such data would allow a test finer than FSA × ward.
