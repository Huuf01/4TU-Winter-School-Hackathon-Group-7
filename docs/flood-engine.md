# Flood engine

The Python cloudburst engine behind `POST /simulate` ([[api-contract|API contract]]), built in GRO-2. Code: `src/flood_engine/`. Parameters and their sources: `src/flood_engine/config.py`. It reads an area bundle ([[data-layer|Data layer]]).

## Run it

```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements-data.txt -r requirements-engine.txt
.venv/Scripts/python -m pytest                                   # tests
.venv/Scripts/uvicorn --app-dir src flood_engine.api:app --port 8000
```

Loading `area1` takes a few seconds (the drainage structure is built once); after that, one `/simulate` call takes well under 2 s, including the baseline run used for the before/after comparison. Depth grids are written to `runs/<run_id>/` (gitignored) and served at `/runs/...`.

## Method

A **static volume model** on the 5 m grid: it answers "where does the storm's water end up", not "how fast does it get there".

1. **Terrain**: the bundle's DEM with every building footprint raised to its roof level. Water runs around buildings; rain on a roof drains onto the ground next to it.
2. **Drainage tree**: a priority flood (Barnes, Lehman & Mulla 2014, *Computers & Geosciences* 62:117–127, [doi:10.1016/j.cageo.2013.04.024](https://doi.org/10.1016/j.cageo.2013.04.024)) from the area edge gives each cell a receiver and a spill level. Connected cells below their spill level form a **depression**, with a storage volume.
3. **Rain**: synthetic storms are uniform or a Gaussian storm cell (`radius_m` = 2σ), optionally moving along a track (the footprint averaged over the event). Historical presets interpolate the gauge totals in `storms.json` (inverse distance, 6 nearest gauges).
4. **Losses and roofs**: SCS curve-number runoff (USDA-SCS 1986, TR-55, Table 2-2a): CN 98 on the paved share of each cell and on roofs, CN 74 on the pervious share (open space, good condition, soil group C: an assumption, the bundle has no soil data). On roofs, the storage of existing green roofs and of the requested measures holds runoff back.
5. **Routing**: runoff is passed down the tree, upstream first. Sewer inlets on the way take water up to their pipe's capacity over the storm. A depression keeps what fits (its water level found by bisection); the rest spills on. Water reaching the edge leaves the area.
6. **Sewer capacity**: full-bore Manning capacity per pipe from diameter and slope (from the inverts). Only `Storm` and `Combined` pipes take street water; a pipe's **intake** is its capacity minus that of the pipes feeding its upstream manhole, spread over the 5 m cells it runs under. Intake volume = intake × duration × a hyetograph factor (with a peaked storm, a pipe cannot take the peak). A pipe is **overloaded** when its inlets ran full. `options.sewer_capacity: false` spreads the same network total evenly over the area instead.
7. **Triage**: per building, the deepest and mean water in the ring of cells around it, then the four factors and the tier (below).

## Street and sewer interventions (GRO-5 / GRO-6)

Request `interventions` ([[api-contract|API contract]]). Each becomes a per-cell/per-pipe sink in the solver, applied in this order to water passing a cell: **storage** (green infiltration corridor, underground tank), then the existing **sewer inlets**, then **relief sewers**.

- **Green infiltration corridor** (`green_infiltration_corridor`, `$$` Medium Cost) on a street (`street_id`): storage = street length in the area × width × ponding depth, plus infiltration over the storm, spread over the street's cells. Defaults 2 m, 0.3 m, 15 mm/h (City of Toronto, Design Criteria for Green Infrastructure in the Right-of-Way, 2021).
- **Underground retention tank** (`underground_tank`, `$$$` High Infrastructure) linked to a sewer pipe (`pipe_id`): storage `volume_m3`, default 2,000 m³ (Enghaveparken's underground basin), capturing runoff along the pipe's cells and shaving conveyed load downstream.
- **Sewer relief pipe** (`sewer_relief`, `$$$` High Infrastructure) on a pipe (`pipe_id`): extra capacity from `diameter_mm` (Manning, at the pipe's slope; default 900 mm, an assumption) or `added_capacity_m3s`. It takes what the pipe's own inlets cannot, credits capacity to that pipe segment on the overlay, and discharges to the trunk or outfall without adding downstream load.

**Per-pipe load**: a pipe *conveys* its own intake plus what its upstream pipes carry in (linked by manhole), minus any pipe-linked underground tank volume. `load_ratio` = conveyed ÷ effective capacity over the storm; `inlet_ratio` = water offered to its street inlets ÷ effective inlet + relief capacity. The response's `pipes` gives a status per pipe for the viewer's sewer overlay.

**Cost tiers (CAD planning estimates)**: `MEASURE_COSTS` in `src/flood_engine/config.py` groups all roof, street, and sewer measures into `$` Low Cost (`cistern_disconnection`, `blue_roof`), `$$` Medium Cost (`extensive_green_roof`, `blue_green_roof`, `green_infiltration_corridor`), and `$$$` High Infrastructure (`underground_tank`, `sewer_relief`).

**Limits**: storage only catches water that drains through its cells on the drainage tree. Storage upstream of inlets that still had room only frees sewer capacity; it lowers the flooding only where the water would otherwise have reached a flooded corridor.

## Triage

Factors, each 0–1 (contract `factors`):

- **depth**: piecewise linear in the deepest water around the building (`DEPTH_FACTOR_*`).
- **use**: from the bundle's `building_use` (zoning proxy): civic 1.0 > residential 0.75 > mixed 0.7 > unknown 0.5 > commercial 0.4 > industrial 0.35 > open space 0.1.
- **displacement**: residents = floor area (footprint × estimated storeys) × residential share ÷ floor area per person; displaced once the water reaches `ACCESS_LOSS_DEPTH_M`; the factor reaches 1 at 100 people.
- **damage**: depth–damage curve by building class, as a fraction of the building's value; `damage_index_m2` = fraction × footprint area.

Tier: `score = depth × (0.4 + 0.6 × max(use, displacement, damage))`; Critical ≥ 0.60, High ≥ 0.35, Moderate ≥ 0.15, else Low; below 5 cm of water always Low.

## Response fields beyond the contract

Per building: `existing_green_roof`, `roof_retained_m3`, `damage_index_m2`. KPIs: `ponded_volume_m3`, `damage_index_m2`, `sewer_drained_m3`, `outflow_m3`, `rain_m3`; `delta_vs_baseline` adds `buildings_deescalated`, `buildings_escalated`, `people_displaced_avoided`, `damage_index_reduced_m2`, `stormwater_retained_added_m3`. Top level: `storm` (what was run), `water_balance_m3`, `warnings`, `elapsed_s`.

## GPU data centre mode (GRO-4)

An Easter egg, off by default. With `options.gpu_datacenter: true` in the request, building `TO3DM2025-101157` in Liberty Village (about 10,200 m², flat-roofed) plays a local AI / GPU data centre. The response gains a `gpu_datacenter` block ([[api-contract|API contract]]):

- **Vaporization sink**: water at the building meets hot equipment. At most IT load × storm duration ÷ latent heat of water can boil off (20 MW, an assumption; 2.257 MJ/kg). This is about 96 m³ over 3 h, small next to the ponding, so the block reports it and does not route it.
- **Steam intensity** 0–1 for the viewer's plume: 0 below 5 cm at the building (the triage floor), rising linearly to 1 at 0.5 m (an assumption).
- **Alert** "GPU Cluster at risk — involuntary liquid cooling detected" and the **Blue Roof + Rack Elevation** recommendation, when the building is wet. The recommendation lists the best eligible roof measure on every roof that drains to the building's depression (traced on the drainage tree), and a rack height of flood depth + 0.3 m freeboard (FEMA's 1 ft).

In both historical presets the building floods to about 0.46 m (steam 0.92). The recommended 76 roofs bring it to 0.01 m: no steam, no alert.

The viewer's in-browser surrogate engine applies the same thresholds to its own building depth (it has no ponded volume, so it approximates the boiled-off water as limit × intensity, and it recommends the roofs within 250 m instead of tracing drainage), but its roofs lower the depth only to about 0.24 m, so the alert clears only with the live engine (`VITE_API_BASE_URL`).

## Flood power: "Don't waste a good flood!" (GRO-8)

Each building in the response carries `flood_power_kwh` and `hub_hours`. These are the energy that micro-hydro turbines in the roof downspouts would make over the storm: E = η · ρ · g · V · H, where:
- V is the roof runoff (rain on the roof cells after the curve-number-98 losses, before roof storage, since a blue roof only delays the water);
- H is the building height;
- η = 0.6 (an assumption: small hydro turbines run at 50–70%).

Hub hours = E ÷ 150 W, for a local triage hub of a laptop, mesh radio, router and light (an assumption). The July 2024 storm gives about 2,900 kWh over Area 1. The viewer shows this on the building card. Its in-browser engine estimates it from the storm total over the whole footprint. Pitch talking points: [[pitch-blackout|Pitch: when the Internet goes down]].

## Inflow from upstream of the box (GRO-11)

The area box is cut out of a larger sewer network. Water from outside reaches it through the pipes; the surface edge stays open. `options.upstream_inflow: true` adds the sewer inflow, computed from the run's storm with the [[contribution-tracing|Contribution tracing]] network; a request can also send its own list as `boundary_inflows` (fields in [[api-contract|API contract]]).

**How the inflow is found** (`flood_engine/upstream.py`, `contribution_tracing/trace.boundary_inflows`):

1. The tracing network and `sewers.gpkg` use the same Toronto asset id, so the box is the set of area pipe ids. Area 1 has 67 outside pipes draining into 46 pipes inside (29 combined, 11 storm, 6 SCSO); 4,761 city pipes lie upstream of the box. Before the junction fix in the tracing network (GRO-12, [[contribution-tracing|Contribution tracing]] step 1) it was 57 into 44, with 1,962 pipes upstream.
2. The engine's own rain rule (same gauges, synthetic cell or total) is evaluated at every city pipe upstream of the box, and the tracing gives the wettest-hour peak (m³/s) and the runoff volume (m³) arriving at each entering pipe.
3. Both are capped at what the entering pipe can carry (full-bore capacity; the volume over duration × hyetograph factor, as for every pipe here). The tracing adds the peaks of everything upstream without travel time, so uncapped peaks are often several times a pipe's capacity (SL1455941: 85 m³/s arriving, 4.4 m³/s through the entering pipe in July 2013). What does not fit stays upstream, outside the box.

**How the engine routes it** (`engine.apply_boundary_inflows`):

- The inflow enters the receiving pipe. What exceeds that pipe's full-bore capacity over the storm **comes up at its street inlets** (surcharge) and is routed over the surface like rain.
- The rest **takes room in the sewers**: first the receiving pipe's own street intake, and where that is used up, the intake of the pipes downstream. Those inlets then take less street water. This assumes the box's own pipes upstream of the receiving pipe run full (a worst case).
- It is added to what the pipes convey (`load_ratio`), so pipes downstream can show as surcharged.
- The water balance carries `boundary_inflow_m3` and `boundary_surcharge_m3`; the surcharge is routed with the street runoff. Without `sewer_capacity` the inflow is ignored (warning, and the response's `boundary_inflows` is empty).

**Area 1, with against without inflow** (`verify/GRO-11/compare.py`):

| Storm | Inflow (m³) | Comes up at inlets (m³) | Flooded area (ha) | Critical + High | Overloaded pipes |
|---|---|---|---|---|---|
| 8 July 2013 | 197,000 | 18,650 | 13.8 → 14.5 | 288 → 295 | 65 → 116 |
| 16 July 2024 | 301,000 | 30,300 | 15.7 → 16.3 | 320 → 327 | 58 → 106 |

Numbers recomputed in GRO-12 with the junction-fixed network. With the network before the fix the inflow was 109,000 and 171,000 m³, the water coming up 18,300 and 29,700 m³, the overloaded pipes 113 and 102; flooded area and Critical + High did not change.

A run with inflow takes about 0.3–1 s on a warm engine (under 2 s in every test); the first one in a process adds about 2 s to load the city network.

No cell gets drier. The extra water sits along the two combined sewers that bring the most (SL1455941 and SL1453016), up to 0.8 m deeper. Street intake (`sewer_m3`) rises a little, because surcharged water flows on to inlets that still had room, including inlet room of other pipes in the same cells; this softens the effect.

## Known limits

- **No flow depth or timing**: water on slopes is not shown, only where it ponds; no velocities, no hazard to people from flow.
- **Depressions fill as one bathtub**: within a connected depression the water level is flat, even if at low volumes the water would sit in separate sub-pools.
- **Inflow from outside comes only through the pipes** (GRO-11, when `upstream_inflow` is on): surface water running in across the box edge is still ignored. The inflow is a volume over the storm from a peak-flow tracing with no travel time, capped at pipe capacity; it is not a hydrograph.
- **Pipes are treated as round and full-bore**; non-round shapes use their listed diameter. Network surcharging and backwater are not modelled; the intake rule is a capacity budget, not hydraulics.
- **Roof shape and spare load are unknown** (3D Massing is LoD1), so by default every roof can take every roof measure, including an 83 mm blue-green roof (team decision of 10 Dec 2026). "All roofs at 83 mm" is an **upper bound**: small, often pitched house roofs may not carry it. The earlier footprint rule (≥ 200 m² for blue and blue-green) is kept as an option, `config.ROOF_SIZE_RULE`.
- **Roof storage is a single bucket per storm**: blue and blue-green roofs detain and release water over 24–72 h, but the engine counts their storage as held for the whole storm, and starts with it empty unless `roof_storage_available` is below 1.
- **Building use is a zoning proxy**, `unknown` for about half of area1.

## Parameters and sources

All in `src/flood_engine/config.py`, each with its source or marked ASSUMPTION.

| Parameter | Value | Source |
|---|---|---|
| Extensive green roof | 20 mm / event | Stovin, Vesuviano & Kasmin 2012 (original measurement, 80 mm substrate); confirmed in Berretta, Poë & Stovin 2014 (ICUD), pp. 2, 5 |
| Blue roof | 102 mm | Upper bound: maximum depth at the drain (NYC Stormwater Manual App. G; Philadelphia Water Dept. SMGM v3.4 §4.6.3, 4–6 in, lower bound). Detention, drained within 24–72 h, not retention |
| Blue-green roof | 83 mm | Busker et al. 2022: 12 mm green layer + 71 mm crates, measured in Amsterdam. Lower scenario 60 mm; 30 mm where the roof load limits it |
| Roof eligibility | every roof (upper bound) | Team decision of 10 Dec 2026 (GRO-21): roof shape and spare load unknown (LoD1). Optional `ROOF_SIZE_RULE`: blue / blue-green from 200 m², green from 50 m² (ASSUMPTION: footprint stands in for a flat roof that can carry storage) |
| Roof storage at storm start | 1 (dry start) | `options.roof_storage_available`, 0–1: share of roof storage that is empty when the storm starts. No sourced wet-start value; Stovin et al. 2015 report 0–20 mm on a green roof depending on dry days. Sources and reasoning: [[roof-storage]] |
| Cistern / downspout disconnection | 5 mm | City of Toronto: retain the first 5 mm of each rainfall (WWFM Guidelines 2006; TGS v4 WQ 1.1) |
| Manning's n | 0.013 | City of Toronto Design Criteria for Sewers and Watermains (2026), Tables 7 and 22 |
| Curve numbers | 98 paved/roof, 74 pervious | TR-55 Table 2-2a; soil group C assumed |
| 8 July 2013 duration | 1.8 h | Sills et al. 2016 (AMS SLS): heaviest rain 2020–2210 UTC |
| 16 July 2024 duration | 3.0 h | CP24 16 Jul 2024 quoting ECCC: three storms in three hours (news source) |
| Depth factor breakpoints | 0.3 / 0.5 / 1.2 m | AIDR 2017 Guideline 7-3, hazard classes H1–H3 depth limits; factor values assumed |
| Access lost, residents displaced | ≥ 0.3 m | AIDR H1 limit used as a proxy; no loss-of-access source found |
| Floor area per person | 30.9 m² | City of Toronto, Housing Occupancy Trends 2001–2021: 61.8 m² condo unit ÷ 2 persons |
| Depth–damage curves | JRC North America | Huizinga, de Moel & Szewczyk 2017 (EUR 28552 EN), read from the os-climate/physrisk transcription: check against the report |
| GPU data centre IT load | 20 MW | ASSUMPTION (GRO-4 Easter egg) |
| Latent heat of vaporization | 2.257 MJ/kg | physical constant |
| Full steam plume depth | 0.5 m | ASSUMPTION |
| Rack freeboard | 0.3 m | FEMA freeboard of 1 ft |
| Downspout turbine efficiency | 0.6 | ASSUMPTION (GRO-8) |
| Local triage hub power | 150 W | ASSUMPTION: laptop + mesh radio + router + light |
| Upstream inflow, peak window | wettest 60 min | as the [[contribution-tracing|Contribution tracing]] (PROPOSAL there); share taken from the run's hyetograph |
| Upstream inflow cap | full-bore capacity of the entering pipe | GRO-11; what does not fit stays upstream |
| Box pipes upstream of the receiving pipe | running full | ASSUMPTION (worst case): the inflow competes with the receiving pipe's own street intake first |

## Decisions

- **Static volume model, not a 2D shallow-water model**: the ticket asks for runs under 2 s so planners can re-run live; a priority-flood drainage tree with depression filling runs in about 0.15 s on area1. *Ruled out:* time-stepped 2D flow (minutes per run).
- **Sewer intake = pipe capacity minus upstream capacity**: summing every pipe's full capacity would count the same trunk capacity many times. *Ruled out:* uniform drainage everywhere as the default (kept as `sewer_capacity: false` for comparison).
- **Only Storm and Combined pipes take street water**; sanitary pipes and CSO/SCSO overflow outlets do not.
- **Triage tier rule and its weights are a team rule for the prototype** (score formula, tier cut-offs, use factors, 100-person reference, 5 cm floor). They are set in one place to be argued with, not taken from a standard.
- **Roof eligibility: every roof by default** (GRO-21), an upper bound because 3D Massing has no roof shape or load data. With `config.ROOF_SIZE_RULE = True` the earlier footprint rule applies instead: ≥ 200 m² for blue and blue-green roofs, ≥ 50 m² for green roofs, a cistern below 200 m². Existing green roofs are never offered a green or blue-green roof again, and count as 20 mm storage in every run.
- **Measures stack on an existing green roof**: a blue roof added to a building with a green roof adds its storage.
