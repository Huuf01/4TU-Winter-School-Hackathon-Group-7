# Drainage areas and source profiles

Answers, **per area and not for the whole city**: whose water loads the overloaded sewers here: roofs, roads, other paved ground or unpaved ground? The answer depends on how densely an area is built and on its risk, so one city-wide figure hides it (Philipp, 9 Dec 2026). Built in GRO-XX. Code: `src/drainage_areas/`. Results: `data/citywide/areas/`. It builds on the [[contribution-tracing|Contribution tracing]] and the [[citywide-screen|City-wide screen]]; the viewer reads it through `POST /trace` and `GET /drainage-areas/profiles` ([[api-contract|API contract]]).

## In short

- **282 fixed drainage areas** cover the sewered city (573 km²): median 1.9 km², 80 % between 1.1 and 3.3 km², largest 3.9 km². They are pieces of the sewer network, so they do not move with the rain. Each carries the name of the Toronto neighbourhood most of it lies in (`Briar Hill-Belgravia`, `Downsview 1`, …) and an id (`DA001`–`DA282`).
- **The source of the load differs strongly between areas.** In the design storm (80 mm in 2 h) the share of roofs ranges from 3 % to 68 % (median 28 %), of roads from 2 % to 55 %, of other paved ground from 11 % to 68 %, of unpaved ground from 2 % to 70 %.
- **Type of an area = the surface kind that contributes most.** Design storm: roofs lead in 86 areas (roof-dominated); the other 193 are street/ground-dominated (other paved ground leads in 105, unpaved ground in 78, roads in 10); 3 have no overloaded pipe. In 233 of 282 areas the leading kind is the same for the 14 historic storms and for the design storm.
- **Area 1 (Downtown West)** is roof-dominated (roofs 42 %, other paved 37 %, roads 12 %, unpaved 10 %) and mid-field in risk: its main drainage area, Fort York-Liberty Village 1, ranks 148 of 277.
- **Study areas are not chosen yet.** A shortlist by type is in `shortlist.csv`; the choice is Philipp's.
- A correction to the tracing came out of this work: most "network ends" were junctions between maintenance holes. See [[contribution-tracing|Contribution tracing]].

## How the areas are made (`build.py`)

One idea: **an area is a piece of the sewer tree whose water leaves through one pipe.**

1. **Cut the sewer trees by size.** Going downstream from the top pipes, the drained ground is added up. Where the sum reaches the target of 2 km², the tree is cut: everything above that pipe is one block. 35 cuts.
2. **Leftovers.** What remains below the last cut, and every tree that never reaches the target, is a leftover block. A block below 1 km² joins a block it touches: first one of the same sewer tree (10 joins), then one whose tree ends at the same trunk sewer (536), then the one with the longest common border (1,938). A join may not make a block larger than 4 km².
3. **Name.** The neighbourhood (158 neighbourhoods of the City) that holds most of the area's ground; areas that share a neighbourhood are numbered by size.

What the data forced:

- **Toronto's street-water network is made of many small trees.** After the junction fix it has 2,797 ends: 1,826 outfalls, 637 maintenance holes (642 ends lie within 1 m of a trunk sewer), 334 other. The median tree drains 0.07 km²; only 28 trees reach 2 km², and they hold 17 % of the ground. So most areas are **groups of neighbouring small catchments**, held together by a common border or a common trunk sewer, not single large catchments. They still have the property that matters: an area is a union of whole catchments (except at the 35 cuts), so its overloaded pipes are loaded by its own ground. Only 21 areas receive water from an area upstream, and in 7 of them that share is above 5 % of the load.
- **The trunk network** comes from the City's separate trunk sewer file (3,211 pipes, 90 named trunk sewers), because the field "Trunk Sewer" in `sewer-gravity-mains` says "No" for every pipe. A tree belongs to a trunk sewer when its end lies within 5 m of it. Storm sewers mostly end at outfalls into creeks (the file has only 30 km of storm trunk sewers), so for them the common border decides.
- **Ground with no storm or combined sewer within 150 m** (ravines, large parks, the islands) belongs to no area.
- **In the old city, areas interlock.** Storm and combined sewers run in the same streets there, and each roof and yard is given to the nearest pipe. 36 areas have less than 90 % of their ground in one piece (`n_parts`, `largest_part_share`). Read such an area together with its neighbour.

**Cross-check with the City's 67 basement-flooding study areas** (they cover the whole city, median 7.7 km²): the median drainage area lies to 82 % inside one study area; 98 of 282 lie to at least 90 % inside one, 261 to at least 50 %. A study area holds 3.5 drainage areas in the median, at most 16. The drainage areas are therefore a finer cut of the same landscape, not a contradiction of it; `study_area` in the table names the City's area for each.

## The source profile (`profiles.py`)

Two rain columns per area (decision W-E14): **`hist`** = the 14 historic storms of the screen (sums and means over the storms, rain from the gauges) and **`design`** = block rain of 80 mm in 2 h, the same everywhere (inside the range the screen was trained on).

| Group | Fields (`profiles.csv`, `profiles.json`) | Meaning |
|---|---|---|
| Area | `area_id`, `name`, `neighbourhood`, `area_km2`, `n_buildings`, `buildings_per_ha`, `roof_share`, `impervious_share`, `combined_share`, `sewer_system`, `drains_to`, `upstream`, `downstream`, `study_area`, `lon`, `lat`, `xmin`…`ymax` (EPSG:2952) | Does not depend on the rain. `roof_share` = roof area / ground of the area; `combined_share` = combined sewers / all street-water sewers, by length; `sewer_system` = `combined` from 0.5 |
| Load | `load_share_roofs_*`, `load_share_roads_*`, `load_share_other_paved_*`, `load_share_unpaved_*` | Whose water loads the area's overloaded pipes. The four add up to 1 |
| | `load_share_from_upstream_areas_*` | Part of that load that comes from other areas upstream |
| | `leading_source_*`, `type_*`, `lead_points_*` | Largest of the four; `roof-dominated` or `street/ground-dominated`; lead over the second kind in percentage points |
| Tracing risk | `exposed_*`, `exposed_per_100_buildings_*`, `buildings_on_overloaded_*`, `pipes_overloaded_share_*`, `storms_with_overload_hist` | Exposed buildings = buildings on overloaded pipes, weighted by the share of the flow that does not fit. `hist` values are means per storm |
| Source role | `source_exposed_*`, `source_share_roofs_*` | Exposed buildings anywhere downstream that are attributed to this area's surfaces |
| Screen risk | `screen_expected_reports_hist` (mean per storm), `screen_expected_reports_design`, `observed_extra_reports_hist`, `observed_extra_reports_wo2013`, `storms_hit_observed` | Expected and observed extra 311 sewer-backup reports. The screen works on postal area × ward; values are spread over the areas by buildings, so **nothing here is observed at area level** |
| Rank | `risk_score`, `risk_rank`, `observed_wo2013_per_km2`, `screen_design_per_km2`, `exposed_design_per_km2` | Mean percentile of the three values per km². Areas below 1 km² are not ranked (277 ranked) |

Reference lines, **not general statements** (`reference.json`): city-wide the load splits into roofs 30 %, roads 14 %, other paved 30 %, unpaved 25 % in the design storm, and 32 / 15 / 32 / 21 % over the 14 storms. The Area 1 box (2,106 buildings) has 193 exposed buildings in the design storm and 94 per storm in the mean of the 14.

### What the profiles show

| | Roofs | Roads | Other paved | Unpaved |
|---|---|---|---|---|
| Share of the load, design storm: lowest area | 3 % | 2 % | 11 % | 2 % |
| 10 % of the areas are below | 20 % | 9 % | 22 % | 13 % |
| Median area | 28 % | 13 % | 29 % | 25 % |
| 10 % of the areas are above | 38 % | 22 % | 40 % | 38 % |
| Highest area | 68 % | 55 % | 68 % | 70 % |
| Areas where this kind leads (combined / separated sewers) | 86 (19 / 67) | 10 (0 / 10) | 105 (10 / 95) | 78 (4 / 74) |

- The lead is clear (at least 5 percentage points) in 180 areas; in 52 of them roofs lead.
- Areas with combined sewers are roof-led more often (19 of 33) than areas with separated sewers (67 of 246).
- A stricter rule, roofs at least as large as roads and other paved ground together, leaves 22 roof-dominated areas.

### Shortlist (`shortlist.csv`)

The two best-ranked areas of every class (leading source × sewer system) with a clear lead, plus the two areas that hold most of Area 1. Design storm.

| Area | Risk rank | km², buildings | Sewers | Roofs / roads / other paved / unpaved | Exposed buildings | Observed extra reports without July 2013; storms hit |
|---|---|---|---|---|---|---|
| Birchcliffe-Cliffside 2 (DA034) | 1 | 1.8, 2,218 | 60 % combined | 25 / 15 / 35 / 25 % | 351 | 64; 2 |
| Rockcliffe-Smythe 2 (DA208) | 2 | 1.3, 1,442 | 39 % combined | 22 / 12 / 29 / 37 % | 216 | 25; 4 |
| Briar Hill-Belgravia (DA036) | 3 | 2.3, 3,907 | 91 % combined | 33 / 15 / 39 / 14 % | 312 | 46; 7 |
| Birchcliffe-Cliffside 1 (DA033) | 5 | 3.1, 3,252 | 68 % combined | 25 / 14 / 26 / 35 % | 408 | 93; 3 |
| Wychwood (DA272) | 13 | 2.1, 3,989 | 87 % combined | 39 / 16 / 31 / 15 % | 157 | 29; 3 |
| Bathurst Manor 1 (DA019) | 13 | 2.4, 1,935 | separated | 33 / 18 / 26 / 23 % | 158 | 53; 4 |
| Trinity-Bellwoods (DA238), holds 22 % of Area 1's buildings | 29 | 3.9, 5,838 | 88 % combined | 47 / 13 / 29 / 12 % | 194 | 72; 5 |
| Fort York-Liberty Village 1 (DA098), holds 42 % of Area 1's buildings | 148 | 2.6, 1,598 | 46 % combined | 45 / 11 / 36 / 8 % | 150 | 14; 2 |

The file holds 16 areas; the table shows those discussed for the choice. Downsview 1 (DA067, rank 12, separated sewers, 308 exposed buildings, hit in 6 storms) is the screen's top candidate; other paved ground leads there by only 2.6 points, so it is not in the file.

## Run it

```bash
cd src/drainage_areas
T=../../data/citywide/tracing ; S=../../data/citywide ; A=../../data/citywide/areas
python build.py $T <raw_areas> <trunk-sewer-2952.gpkg> $A     # once; needs subcatchment_10m.tif from contribution_tracing/network.py
python profiles.py $T $S $A                                    # 7 s; needs numpy and pandas only
python maps.py $A <basement-flooding-study-areas-2952.gpkg>    # areas_map.png
```

`<raw_areas>` holds `neighbourhoods-2952.gpkg` and `basement-flooding-study-areas-2952.gpkg` (Open Data Toronto, Open Government Licence – Toronto). The trunk sewer file is the "Trunk Sewer" resource of `sewer-gravity-mains`. From Python, for a new rain or other receivers: `drainage_areas.service.Tracer().trace(request)`, the same call as `POST /trace`.

## Files (`data/citywide/areas/`)

| File | Content |
|---|---|
| `areas.gpkg`, `areas_4326.geojson` | outlines (EPSG:2952; EPSG:4326 simplified by 10 m for the viewer) with id, name and the static fields |
| `areas.npz` | `pipe_area`: for every pipe of `tracing/network.npz` the row of its area; `area_id`; `outlet_cut`: the 35 pipes where a tree was cut |
| `areas_10m.tif` | area row + 1 per 10 m cell (0 = no area) |
| `areas.csv` | the static table |
| `profiles.csv`, `profiles.json` | static fields plus the profile for both rain columns; the JSON also holds the reference lines |
| `profiles_per_storm.csv` | exposed buildings and load by surface kind per area and historic storm |
| `reference.json` | city-wide reference lines, the Area 1 box, and which drainage areas hold Area 1's buildings |
| `shortlist.csv`, `areas_map.png` | the shortlist and the overview map |
| `screen_design_80mm_2h_atoms.csv` | the screen's expected reports per unit piece for the design storm |
| `build_log.json` | every count quoted on this page |

## Known limits

- **All limits of the tracing apply** ([[contribution-tracing|Contribution tracing]]): no hydraulics, nearest pipe assumed, trunk sewers and sanitary sewers not modelled. "Exposed buildings" is an indicator, not a count of flooded basements.
- **Joins by common border are geography, not hydraulics.** Two small catchments in one area need not share a pipe. The area is a reporting and planning unit; the tracing itself always follows the pipes.
- **No observation at area level.** 311 reports exist per postal area × ward (3–4 km², larger than an area). Risk ranks of neighbouring areas inside one such unit differ only through the tracing.
- **The rank favours built-up areas**, because all three values count buildings or reports per km².
- **Design storm = the same rain everywhere.** It compares areas under equal rain; a real storm hits a part of the city. `hist` carries the rain history, with 14 storms only.
- **Curve numbers decide the unpaved share.** Unpaved ground is taken with curve number 74 (soil group C, an assumption of the flood engine). In the design storm it sheds 24 mm of 80 mm; with sandier soil the unpaved share falls and all other shares rise.

## Parameters

| Parameter | Value | Source |
|---|---|---|
| Target size of an area | 2 km² | decision (Philipp, 9 Dec 2026, W-E13; kept after the note that the Area 1 box itself is 3.3 km²) |
| Smallest size before a block must join | 1 km² | proposal (half the target) |
| Largest size a join may make | 4 km² | proposal (twice the target) |
| End of a tree lies on a trunk sewer | within 5 m | proposal; measured: 642 ends within 1 m, 705 within 5 m, 791 within 10 m (`build_log.json`) |
| Simplification of the web outlines | 10 m | grid of the subcatchments |
| Design storm | 80 mm in 2 h, block rain | decision (W-E14); inside the screen's training range (`synthetic/block80_120min.json`) |
| Historic storms | the 14 of the screen | `data/citywide/storms.csv` |
| Type of an area | the largest of the four sources | proposal |
| Clear lead (shortlist only) | 5 percentage points | proposal |
| Combined sewer system | from 50 % of the street-water sewer length | proposal |
| Risk rank | mean percentile of three values per km², equal weights | proposal (same form as the screen's candidate ranking) |
| "Hit" | at least 3 extra reports | `citywide_screen/m1lib.py` |
| Curve numbers, peak window, 150 m | as the tracing | [[contribution-tracing|Contribution tracing]] |

## Decisions

- **Fixed sewer catchments, not clusters of overloaded pipes per storm** (W-E13): clusters move with the rain, so they cannot carry a profile or a name. *Fallback and cross-check:* the City's 67 study areas.
- **Cut by size going downstream, then join leftovers**, instead of joining "along the trunk network" only: the trunk file covers the combined sewers, but 1,826 of 2,797 ends are outfalls with no trunk sewer.
- **Type by the largest source, not by a threshold**: one rule, readable for a planner. *Ruled out:* "roofs at least as large as all paved ground" (leaves 22 areas, and hides that roofs are the largest single source in 86).
- **Rank per km²**, because the areas differ in size by a factor of four. *Ruled out:* absolute sums (rank the largest areas first).
- **Two rain columns** (W-E14): the mean of the storms that happened, and one equal design storm, so that an area is not judged by where the 14 storms happened to fall.

## What other work needs from here

- **Roof suitability (GRO-10):** `top_roofs` of `POST /trace` gives the roofs that contribute most to an area's load, with coordinates and roof area; `leading_source_*` says in which areas roof measures address the largest source at all.
- **Inflow into the flood engine (GRO-11):** `upstream`, `downstream` and `load_share_from_upstream_areas_*` say which areas receive water from outside; `POST /trace` with `receivers: {"bundle": …}` returns `share_from_outside_receivers` and the overloaded pipes with their load ratio for a bundle box.
- **Linked storage between buildings (later):** `areas.npz` gives the area of every pipe; buildings on the same pipe chain are the natural group for shared storage.
