# Contribution tracing (city-wide)

Answers, for the whole city and any rain: **whose water loads the overloaded sewers?** That is, which roofs, roads and paved surfaces upstream send their water to the pipes where buildings are exposed, so that retention can be placed where it relieves them. Built in GRO-9. Code: `src/contribution_tracing/`. Tables and examples: `data/citywide/tracing/`. It complements the [[flood-engine|Flood engine]] (one area box, surface ponding; since GRO-11 it takes the sewer inflow into the box from this tracing) and the [[citywide-screen|City-wide screen]] (which neighbourhoods get hit, per storm).

## In short

- **It is a calculation, not a trained model.** The "who drains to whom" part does not depend on the rain and is computed once (pipes 15 s, surface 32 s). The per-rain part is arithmetic on those tables: **about 0.03 s for the pipe route and 0.04 s for the surface route, for the whole city**, plus 0.2–0.4 s to load the tables and build the rain field. It can run inside the web application on every storm the planner sets.
- **Pipe-network check:** Toronto's `sewer-gravity-mains` file works as a one-way graph. All 166,558 pipes name their upstream and downstream node; where both inverts are given (92 %), they agree with that direction in 99.3 %. Of the 107,399 storm, combined and overflow pipes, 97.4 % continue into another pipe: 93.4 % through a shared maintenance hole and 4,285 through a junction between maintenance holes (see Method). The network ends at 1,826 outfalls, 637 maintenance holes (642 ends lie on a trunk sewer) and 334 other nodes.
- **Check against 311, without any training:** per unit (postal area × ward) and storm, "buildings on overloaded pipes" separates hit from not-hit units with AUC 0.874 over all 14 storms (trained rain-only model of the screen: 0.852; the full screen model: 0.865). Per building, with size taken out, it is no better than the rain alone (rank correlation 0.27 against 0.30). So the pipe model is a plausible, untrained stand-in for "where it backs up", **not a proven one**.
- **Two routes.** Through the pipes (main route: the reports are sewer backups) and over the surface (what does not fit into the pipes runs downhill into low spots). The surface route finds far fewer exposed buildings (about 1,700 against 21,000 for 16 July 2024) and adds nothing to the 311 check.
- **Per area, not city-wide:** the shares of roofs, roads and ground differ strongly between parts of the city. Read them per drainage area in [[drainage-areas|Drainage areas]]; the city-wide rows below are reference lines.
- **What it gives the planner:** a ranked list of contributing roofs (with coordinates), contributions of road, other paved and unpaved ground per pipe, and the exposed buildings per pipe, for all receivers or for a chosen receiving area.

## Method

**Once (`network.py`)**

1. **Graph.** Storm and combined pipes take street water (same rule as the flood engine); CSO/SCSO overflow pipes carry it on. Each pipe points to the main pipe leaving its downstream node. Where several leave (3,161 nodes), flow is not split: a non-overflow pipe is preferred, then the same flow type, then the largest diameter. **Junctions between maintenance holes (added in GRO-12):** 4,406 pipes end at a node of type "CN" where no pipe starts. They were first read as trunk connections. Measured on the file, 4,209 of the 7,081 pipes without a next pipe end within 0.01 m of another street-water pipe, between its two maintenance holes; such a pipe is now linked to the pipe it ends on (tolerance 0.1 m, 4,285 links). 17 loops (data errors) are cut.
2. **Capacity.** Full-bore Manning from diameter and invert slope, as in the flood engine. Slope measured for 95,336 pipes, set to the minimum for 1,962, to the median (0.85 %) for 10,101 without inverts. 828 pipes without diameter have no capacity and never count as overloaded.
3. **Subcatchments.** Every 10 m cell goes to the nearest storm or combined pipe within 150 m; Land Cover 2018 gives its road, other paved and unpaved area. Every building (3D Massing footprint = roof area) goes to the pipe of its cell: 424,959 of 428,181 buildings (99.2 %) are attached.

**Per rain (`trace.py`)**

1. **Runoff** per subcatchment from the event total, SCS curve number (98 roofs and paved, 74 unpaved: the flood engine's values).
2. **Peak flow** arriving at each pipe: the runoff share of the wettest 60 minutes, summed over everything upstream. No travel time.
3. **Overloaded pipes:** arriving peak flow above capacity. *Severity* = share of the flow that does not fit (0–1).
4. **Receivers:** buildings attached to an overloaded pipe, weighted by its severity ("exposed buildings").
5. **Contributors:** each exposed building is shared out among all roofs and surfaces upstream of its pipe, in proportion to their peak flow. The contributions add up exactly to the exposed buildings, so a contributor's number reads as "exposed buildings attributed to this roof".

**Surface route (`surface.py` once, `trace.run_surface` per rain)**

1. **Low spots.** The 10 m terrain is filled (priority flood, as in the flood engine); connected cells with at least 0.10 m of fill are a low spot with a storage volume: 34,203 low spots, 77 million m³, 3,597 of them with buildings; 17,552 buildings (4.1 %) stand in one.
2. **Where water runs.** Every cell gets the first low spot its water reaches downhill. Areas are summed per pair (pipe subcatchment, low spot): 219,439 pairs.
3. **Per rain.** The share of a subcatchment's runoff that does not fit into its pipe (the pipe's severity; everything where no pipe is within reach) goes to its low spot. A low spot fills up to its storage. Receivers = buildings standing in it × how full it gets; they are shared out among the contributing roofs and surfaces in proportion to volume.

Rain input: a past storm from the gauges (inverse distance, as in the screen; can be shifted and scaled) or a synthetic block rain, city-wide or as a cell with a track.

## Run it

```bash
cd src/contribution_tracing
T=../../data/citywide/tracing ; S=../../data/citywide
python trace.py $T $S --name test --block 80 120 --no-files                       # numbers only, runs from the shipped tables
python trace.py $T $S --name s2024 --replay 2024-07-16                            # past storm, with map and lists
python trace.py $T $S --name cell --block 80 120 --cell 311700 4833300 5000 --azimuth 60 --track-km 15
python trace.py $T $S --name area1 --replay 2013-07-07 --receivers-bbox 310605 4832560 312870 4834015   # who loads Area 1
python trace.py $T $S --name downsview --replay 2024-07-16 --receivers-fsa M3M M3K M3L
python validate.py $T $S                                                           # check against 311 (pipes and surface)
```

Coordinates are EPSG:2952. Output goes to `data/citywide/tracing/runs/<name>/`. From Python: `net = trace.Net(path)` once, then `trace.run(net, total_mm, peak60_mm, receivers_mask)` per storm; all inputs and outputs are arrays per pipe or per building. `trace.boundary_inflows(net, total_mm, peak60_mm, area_pipe_ids, storm_s, time_factor)` gives the inflow into an area box per receiving pipe, for the flood engine (GRO-11).

## Files

| File | Content |
|---|---|
| `tracing/network.npz` | the tables. Per pipe: `asset`, `ft`, `ds` (downstream node), `nxt` (index of the next pipe, −1 at an end), `level`, `intake`, `cap_m3s`, `d_mm`, `slope`, `len_m`, `px`, `py` (centre), `sx`, `sy`, `ex`, `ey` (upstream and downstream end), areas `a_roof`, `a_road`, `a_paved`, `a_perv` (m²), `n_bld`. Per building: `bx`, `by`, `bfp` (roof m²), `batom` (unit piece of the screen), `bpipe` (index of its pipe, −1 if none) |
| `tracing/surface.npz` | surface tables. Per low spot: `dep_vol` (m³), `dep_ncell`, `dep_nbld`, `dep_x`, `dep_y`. Per pair: `pair_pipe` (−1 = no pipe), `pair_dep`, `pair_road`, `pair_paved`, `pair_perv` (m²). Per building: `b_dep` (low spot it stands in, −1 if none), `b_reach` (low spot its roof water reaches), `b_depth` (fill at the building, m) |
| `tracing/validation_311.json` | the check against 311 |
| `tracing/runs/<name>/summary.json` | rain, runoff by surface type, overloaded pipes, exposed buildings, contribution shares, top source and receiver postal areas, run times, assumptions |
| `tracing/runs/<name>/contributors_buildings_top.csv` | the 1,000 roofs with the largest contribution: lon/lat, roof area, runoff, peak flow, exposed buildings attributed via pipes, via the surface and in total, pipe |
| `tracing/runs/<name>/map.png`, `map_surface.png` | rain, overloaded pipes, contributing roofs; low spots that fill and the roofs that feed them |
| `tracing/runs/receivers_area1_storm2013/pipes.gpkg` | pipes with load ratio, severity and contributions by surface type, for the Area 1 example |

Not in the repo: the pipe geometry `pipes.gpkg` (30 MB), `subcatchment_10m.tif` and `depressions_10m.tif`. `network.py <raw> <screen_out> <out>` and then `surface.py <screen_out> <out>` rebuild everything in under a minute; they need the screen's `buildings.pkl`, `landcover_2m.tif` and `dem.tif`. Without the geometry, `trace.py` skips the per-run `pipes.gpkg` and still writes the map and lists.

## Examples (`data/citywide/tracing/runs/`)

| Run | Overloaded pipes | Buildings on them | Exposed (severity-weighted) | Contribution by roofs / roads / other paved / unpaved |
|---|---|---|---|---|
| 16 July 2024, from gauges | 15,423 (14.5 %) | 68,473 | 20,721 | 30 / 14 / 29 / 27 % |
| 8 July 2013, from gauges | 17,536 (16.5 %) | 78,977 | 26,552 | 31 / 14 / 30 / 24 % |
| Block rain 80 mm in 120 min, city-wide | 19,317 (18.1 %) | 87,997 | 27,107 | 30 / 14 / 30 / 25 % |
| Cell over Downtown West, 80 mm in 120 min | 1,846 (1.7 %) | 5,304 | 1,973 | 42 / 14 / 33 / 12 % |
| Receivers = Area 1 only, storm of 8 July 2013 | – | 573 | 239 | 42 / 12 / 37 / 9 % |
| Receivers = M3M, M3K, M3L (Downsview), storm of 16 July 2024 | – | 1,328 | 357 | 28 / 18 / 29 / 25 % |

Surface route in the same runs (exposed = buildings in low spots × how full the low spot gets):

| Run | Water left on the surface | Low spots full | Exposed buildings | Contribution by roofs / roads / other paved / unpaved |
|---|---|---|---|---|
| 16 July 2024 | 5.2 million m³ | 5,709 | 1,663 | 34 / 14 / 33 / 19 % |
| 8 July 2013 | 4.0 million m³ | 4,174 | 1,448 | 35 / 14 / 34 / 17 % |
| Block rain 80 mm in 120 min | 5.2 million m³ | 6,096 | 1,726 | 34 / 14 / 34 / 18 % |
| Cell over Downtown West | 0.34 million m³ | 336 | 166 | 44 / 14 / 34 / 8 % |
| Receivers = Area 1 only, 8 July 2013 | – | – | 21 (of 117 buildings in low spots) | 35 / 21 / 28 / 15 % |
| Receivers = Downsview, 16 July 2024 | – | – | 79 (of 330) | 19 / 9 / 50 / 22 % |

For Area 1 the contributing roofs lie mostly inside M5V, M6K and M6J, with a tail several kilometres to the north along the combined sewers (map in the run folder).

## Check against 311 (`validation_311.json`)

2,082 unit–storm pairs, 355 hits (at least 3 extra sewer-backup reports), the 14 storms of the screen.

| Score per unit | AUC, all pairs | AUC, mean per storm | AUC, worst storm |
|---|---|---|---|
| **Exposed buildings (this model, no training)** | 0.874 | 0.856 | 0.61 |
| Surface route: buildings in low spots that fill (no training) | 0.848 | 0.812 | 0.62 |
| Pipes plus surface | 0.874 | 0.855 | 0.64 |
| Screen model, storm held out | 0.865 | 0.884 | 0.76 |
| Rain-only model, storm held out | 0.852 | 0.872 | 0.75 |
| Wettest 60 min × buildings (no training) | 0.847 | 0.859 | 0.75 |
| Buildings only | 0.721 | 0.763 | 0.56 |

- Best storm for the pipe model: 16 July 2024 (0.92 against 0.75 for rain only). Worst: 5 May 2017 (0.61), a long, low-intensity rain in which almost no pipe is overloaded.
- Across storms, the city-wide sum of exposed buildings follows the number of extra reports with a rank correlation of 0.66.
- Per building (extra reports per building against the exposed share), the mean rank correlation per storm is 0.27; for the wettest 60 min alone it is 0.30.

## Known limits

- **No hydraulics.** No surcharge, backwater or timing. It says whose water arrives at an overloaded pipe, not how high the water rises in a basement. Peak flows of everything upstream are added as if they arrived together, which overstates the load on long branches.
- **Tracing ends at the trunk sewers and outfalls.** The local network is traced for up to 89 pipes in a row; the trunk sewers are a separate file without inverts, so their capacity is unknown and they are left out. Backup caused by a full trunk sewer is not represented.
- **Nearest pipe assumed.** There is no open data on which roof or yard connects to which pipe; downspouts that drain onto lawns are treated as connected.
- **Sanitary sewers are not modelled.** In separated areas, basement backup also comes through the sanitary sewer and foundation drains; here only storm and combined pipes are loaded.
- **Surface route is coarse.** 10 m terrain without buildings as obstacles; water goes to the first low spot only and a full low spot does not spill on; the water left on the surface is the local share that does not fit into the local pipe, not the surcharge coming up from further downstream. Low spots include ravines, underpasses and artefacts of the terrain model. For depths and building-level triage inside an area, use the flood engine.
- **Receivers are "buildings on overloaded pipes"**, an indicator. 311 reports exist only per postal area × ward, so no finer check is possible with open data.
- Land-cover class "other" is taken as paved, as in the data layer. Flow is not split where a node has several outgoing pipes.

## Parameters

| Parameter | Value | Source |
|---|---|---|
| Manning's n, minimum slope, inverts ≤ 30 m dropped | 0.013, 0.1 %, – | `flood_engine/config.py` and [[data-layer]] (taken from there, not re-opened) |
| Curve numbers | 98 roofs/paved, 74 unpaved | `flood_engine/config.py` (TR-55 Table 2-2a; soil group C assumed there) |
| Pipes that take street water | Storm, Combined | `flood_engine/config.py` |
| Largest distance from ground to its pipe | 150 m | proposal |
| Pipe end counts as a junction on another pipe | within 0.1 m | measured on the file: 4,209 of 7,081 loose ends within 0.01 m, 4,301 within 0.1 m |
| Low spot from | 0.10 m of fill | `flood_engine/config.py` `FLOODED_DEPTH_M` (an assumption there) |
| Peak window | wettest 60 min | proposal |
| Rain interpolation | inverse distance, power 2 | as in the screen (proposal there) |
| Grid | 10 m | grid of the screen's terrain |

## Decisions

- **Precomputed tables plus per-rain arithmetic, not a hydraulic model:** the planner changes the storm and needs an answer in the same second. *Ruled out:* a dynamic sewer model (run times of minutes to hours city-wide, and no pipe-level calibration data in the open).
- **Attribution in proportion to peak flow,** so that contributions add up to the exposed buildings and can be compared between roofs, streets and yards. *Ruled out:* a plain upstream/not-upstream flag, which cannot rank contributors.
- **Severity-weighted receivers** (share of the flow that does not fit) instead of a yes/no overload flag, so that a pipe 1 % over capacity does not count like one at three times its capacity.
- **Trunk sewers left out:** without inverts their capacity would be a guess, and a pipe without capacity changes no result here.
- **Pipes first, surface second** (Philipp, 9 Dec 2026): the reports are sewer backups. In the 311 check the surface route alone is weaker than the pipe route and adds nothing to it.
- **Local share on the surface, not the downstream surcharge:** every cubic metre of runoff is counted once, either conveyed or left on the surface where it fell. *Ruled out:* letting the excess of every overloaded pipe surface at that pipe, which counts the same water again at each overloaded pipe downstream.
