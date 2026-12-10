# API contract: flood engine ↔ web viewer

Contract between the Python flood engine (GRO-2) and the 3D web viewer (GRO-3), so both can be built in parallel. Machine-readable form: `src/toronto_data/contract.schema.json` (JSON Schema 2020-12). Area data the engine reads: [[data-layer|Data layer]].

All coordinates are EPSG:2952 (metres) unless a field says `_lonlat`. Depths in metres, rain in millimetres, volumes in cubic metres. Building IDs are the `bldg_id` of `data/<area>/buildings.gpkg`.

## `POST /simulate` — request

```json
{
  "area": "area1",
  "storm": {
    "preset_id": "hist-2024-07-16",
    "total_mm": 80,
    "duration_h": 2,
    "hyetograph": "chicago",
    "cell": {"centre_xy": [311700, 4833300], "radius_m": 3000, "track_azimuth_deg": 60, "track_speed_kmh": 20}
  },
  "measures": [
    {"bldg_id": "TO3DM2025-123456", "type": "blue_roof"},
    {"bldg_id": "TO3DM2025-123457", "type": "extensive_green_roof"}
  ],
  "options": {"sewer_capacity": true, "return_grid": true}
}
```

- `storm`: either `preset_id` (from `data/<area>/storms.json`) or the synthetic parameters, or a preset with overrides. `cell` omitted = uniform rain over the area.
- `measures[].type`: one of `extensive_green_roof`, `blue_roof`, `blue_green_roof`, `cistern_disconnection` (project brief, Milestone 1). Retention depth per type belongs to the engine's configuration and must carry a source; the contract does not fix numbers.

### Roof storage at the storm start (GRO-16)

`"options": {"roof_storage_available": 0.5}`: the share (0–1) of every roof's storage that is empty when the storm starts, for existing green roofs and new measures alike. Default 1 is a dry start (full storage). Lower values model a wet start after recent rain; the caller chooses the value, as no source gives a typical one ([[roof-storage]]).

### Street and sewer interventions (GRO-5 / GRO-6)

Optional `interventions` next to `measures`; ids are those of `data/<area>/streets.gpkg` and `sewers.gpkg` (also served as EPSG:4326 GeoJSON at `GET /areas/{area}/layers/{streets|sewers}`). Sizes are optional; defaults and cost tiers are in [[flood-engine|Flood engine]].

```json
"interventions": [
  {"type": "green_infiltration_corridor", "street_id": 1234567, "width_m": 2.0, "depth_m": 0.3},
  {"type": "underground_tank", "pipe_id": "SL1454782", "volume_m3": 2000},
  {"type": "sewer_relief", "pipe_id": "SL1454782", "diameter_mm": 900}
]
```

### Inflow from upstream of the box (GRO-11)

`"options": {"upstream_inflow": true}` computes the sewer inflow into the box from the storm (needs `data/citywide/tracing/network.npz`). Or send a list yourself; it then takes precedence:

```json
"boundary_inflows": [
  {"pipe_id": "SL1455941", "peak_m3s": 4.40, "volume_m3": 21369}
]
```

- `pipe_id`: Toronto sewer asset id of the **area pipe the water enters** (the same id in `sewers.gpkg` and the tracing network, so no coordinates are needed; positions elsewhere are EPSG:2952).
- `volume_m3`: inflow over the storm; if missing, `peak_m3s` (wettest-hour peak, m³/s) × duration × hyetograph factor.
- The computed list also gives `uncapped_peak_m3s` (what arrives before the entering pipe's capacity cap) and `n_entry` (outside pipes joining there). Unknown pipe ids are skipped with a warning. Method: [[flood-engine|Flood engine]].

## `POST /simulate` — response

```json
{
  "run_id": "2026-12-09T18:00:00Z-abc",
  "area": "area1",
  "grid": {"crs": "EPSG:2952", "cell_size_m": 5, "bbox": [310605, 4832560, 312870, 4834015],
           "shape": [291, 453],
           "max_depth_url": "runs/abc/max_depth.tif", "delta_depth_url": "runs/abc/delta_depth.tif",
           "max_depth_bin_url": "runs/abc/max_depth.bin", "delta_depth_bin_url": "runs/abc/delta_depth.bin"},
  "buildings": [
    {"bldg_id": "TO3DM2025-123456",
     "depth_max_m": 0.42, "depth_mean_m": 0.18,
     "building_use": "residential",
     "people_displaced_est": 12,
     "damage_band": "moderate",
     "triage_tier": "High",
     "factors": {"depth": 0.7, "use": 0.5, "displacement": 0.6, "damage": 0.5},
     "eligible_measures": ["blue_roof", "blue_green_roof"]}
  ],
  "kpis": {
    "flooded_area_m2": 120000, "buildings_by_tier": {"Critical": 3, "High": 21, "Moderate": 80, "Low": 2060},
    "people_displaced_est": 140, "runoff_retained_m3": 5400, "sewer_overloaded_pipes": 37,
    "delta_vs_baseline": {"flooded_area_m2": -15000, "buildings_high_or_critical": -6}
  }
}
```

- `pipes` (GRO-5 / GRO-6): one entry per sewer pipe, `{"pipe_id", "flow_type", "combined_sewer", "capacity_m3s", "status", "load_ratio", "inlet_ratio"}`. `status`, worst first: `surcharged` (carries more than its effective capacity), `inlets_full` (its street inlets ran full, water stays on the street), `high` (≥ 80 % of capacity), `ok`, `not_modelled` (sanitary and overflow pipes, which take no street water).
- `boundary_inflows` (GRO-11): the inflow list used in the run (empty without it); `water_balance_m3` then has `boundary_inflow_m3` and `boundary_surcharge_m3`.
- `interventions` (GRO-5 / GRO-6): what was placed, with its storage (m³) or added capacity (m³/s), `cost_tier` (`low` | `medium` | `high`), `estimated_cost_cad`, and the number of cells it covers.
- `kpis.cost_summary` (GRO-6): `{"total_cost_cad", "cost_by_tier": {"low", "medium", "high"}, "count_by_tier", "cost_per_m3_retained_cad"}`.
- `flood_power_kwh`, `hub_hours` (GRO-8): energy from roof downspout micro-hydro over the storm, and the hours it runs a 150 W local triage hub. Method in [[flood-engine|Flood engine]].
- `triage_tier`: `Critical | High | Moderate | Low` (project brief, four factors: depth, building use, people displacement, damage).
- `factors`: each factor normalised to 0–1 so the viewer can explain the tier. How each factor is computed is the engine's decision and is documented there.
- `delta_*`: difference to the same storm without measures; `null` when the request has no measures.

### GPU data centre mode (GRO-4)

Optional, off by default: `"options": {"gpu_datacenter": true}`. The response then carries

```json
"gpu_datacenter": {
  "bldg_id": "TO3DM2025-101157", "label": "Local AI / GPU Data Center (Critical Compute)",
  "depth_max_m": 0.465, "steam_intensity": 0.922, "vaporized_m3": 24.9, "vaporization_limit_m3": 95.7,
  "alert": "GPU Cluster at risk — involuntary liquid cooling detected",
  "recommendation": {"title": "Blue Roof + Rack Elevation", "measures": [{"bldg_id": "…", "type": "blue_roof"}],
                     "rack_elevation_m": 0.8, "text": "…"}
}
```

`alert` and `recommendation` are `null` when the building is dry (below 5 cm). Without the option the key is absent. Method in [[flood-engine|Flood engine]].

## `POST /trace` — whose water loads the overloaded sewers (GRO-12)

City-wide screening arithmetic of the [[contribution-tracing|Contribution tracing]], answered in 0.1–0.3 s. It does not need an area bundle. Code: `src/drainage_areas/service.py`.

Request:

```json
{
  "storm": {"total_mm": 80, "duration_h": 2,
            "cell": {"centre_xy": [311700, 4833300], "radius_m": 5000, "track_azimuth_deg": 60, "track_km": 15}},
  "receivers": {"area_id": "DA036"},
  "top_roofs": 50,
  "max_items": 1000
}
```

- `storm`: either `{"historic": "2024-07-16"}` (one of the 14 storms listed by `GET /drainage-areas`, rain from the gauges; `preset_id: "hist-2024-07-16"` is read the same way; optional `scale`) or a block rain with `total_mm` and `duration_h` (default 2). `cell` omitted = the same rain everywhere. The cell tapers linearly to `radius_m` and moves `track_km` along `track_azimuth_deg`.
- `receivers`: whose exposure is traced. One of `{"area_id": "DA036"}`, `{"area_ids": [...]}` (drainage areas), `{"bundle": "area1"}` (the box of an area bundle), `{"bbox": [xmin, ymin, xmax, ymax]}` (EPSG:2952). Omitted = all buildings of the city.
- `top_roofs` (default 50) and `max_items` (default 1000, for `overloaded_pipes` and `exposed_buildings`): list lengths, at most 5000.

Response:

```json
{
  "storm": {"type": "block", "total_mm": 80.0, "duration_h": 2.0, "cell": null, "rain_mm": {"total_median": 80.0, "peak60_median": 40.0}},
  "receivers": {"kind": "drainage_area", "area_ids": ["DA036"], "names": ["Briar Hill-Belgravia"], "buildings": 3907},
  "kpis": {
    "pipes_overloaded_city": 19317, "pipes_overloaded_with_receivers": 124,
    "buildings_on_overloaded_pipes": 1172, "exposed_buildings": 311.7,
    "contribution_share": {"roofs": 0.33, "roads": 0.146, "other_paved": 0.388, "unpaved": 0.135},
    "contribution_exposed_buildings": {"roofs": 103.0, "roads": 45.5, "other_paved": 121.1, "unpaved": 42.2},
    "leading_source": "other paved", "type": "street/ground-dominated", "lead_points": 5.8,
    "share_from_outside_receivers": 0.0
  },
  "overloaded_pipes": [{"pipe_id": "SL31430", "flow_type": "Combined", "line_lonlat": [[-79.452993, 43.693823], [-79.452603, 43.692895]],
                        "load_ratio": 2.89, "severity": 0.654, "exposed_buildings": 17.0, "area_id": "DA036"}],
  "exposed_buildings": [{"lonlat": [-79.467373, 43.684764], "xy": [307430.7, 4838312.5], "roof_m2": 109, "area_id": "DA036",
                         "severity": 0.956, "pipe_id": "SL53421"}],
  "top_roofs": [{"rank": 1, "lonlat": [-79.442987, 43.692361], "xy": [309396.2, 4839157.5], "roof_m2": 3695, "area_id": "DA036",
                 "runoff_m3": 273.8, "peak_l_s": 38.03, "attributed_exposed_buildings": 2.687, "pipe_id": "SL51307"}],
  "contributing_areas": [{"area_id": "DA036", "name": "Briar Hill-Belgravia", "attributed_exposed_buildings": 311.7, "share": 1.0,
                          "contribution_share": {"roofs": 0.33, "roads": 0.146, "other_paved": 0.388, "unpaved": 0.135}}],
  "limits": "Screening arithmetic without hydraulics …",
  "seconds": 0.1
}
```

- `exposed_buildings` (KPI) = buildings of the receivers on overloaded pipes, each weighted by `severity`, the share of the pipe's peak flow that does not fit (0–1). An indicator, not a count of flooded basements.
- `contribution_share` adds up to 1; `contribution_exposed_buildings` adds up to `exposed_buildings`. `leading_source` and `type` follow the rule in [[drainage-areas|Drainage areas]].
- `share_from_outside_receivers`: part of the load that comes from surfaces outside the receiving area or box.
- `overloaded_pipes`: only pipes with exposed receivers, most exposed first. `line_lonlat` is the straight line between the pipe's two ends (EPSG:4326). `pipe_id` is the asset id of `sewer-gravity-mains`, the same as in a bundle's `sewers.gpkg`.
- `exposed_buildings` (list) and `top_roofs`: `xy` in EPSG:2952, `lonlat` in EPSG:4326, at the building's centre. `bldg_id` is present only with `receivers.bundle`, for buildings inside that bundle; the city-wide building table carries no ids.
- `top_roofs`: roofs anywhere upstream, ranked by the exposed buildings attributed to them. A roof with a high value is where storage relieves the receivers most.
- Errors: 400 with a message for an unknown storm, area or bundle.

## `POST /replay` — a recorded storm in 5-minute steps (GRO-18)

Stage 2: [[live-triage|Live triage during a storm]]. **A replay of recorded rain, not live data; model estimates.** Code: `src/live_triage/`. Stored replays (`data/live_triage/<area>/`) answer in about 0.1 s; anything else is computed on the first call (about half a minute to a few minutes) and then stored.

Request:

```json
{
  "area": "da036",
  "storm": "2024-07-16",
  "scenario": "smart",
  "start": "wet",
  "ids": true
}
```

- `area`: an area bundle under `data/` with a `drainage_area.gpkg` (the numbers count the buildings inside the outline).
- `storm`: an id from `GET /replay/options` (today `2024-07-16`).
- `scenario`: `none` | `passive` | `passive_street` (passive roofs plus street measures: the solution after the [[budget-cuts|budget cuts]]) | `smart` | `smart_street` (smart roofs plus the same street measures; the comparison "before the cuts"). Default `smart`.
- `start`: `wet` (roof stores as the recorded rain of the days before leaves them, default) | `dry`.
- `programme` (optional): which roofs get a store. `all_roofs` (default: every roof of the area gets an 83 mm store, whatever its size; an upper bound) | `large_roofs` (only roofs of 200 m² or more, the flood engine's optional size rule) | `all_eligible` (every roof with the store the size rule allows it) | `by_contribution:50` | `by_contribution:80%` (the roofs that contribute most to the overloaded sewers, [[live-triage|Live triage]]); other than the default is computed, not stored (20 to 50 s). The response then carries `roof_selection`.
- `ids`: `false` leaves out the id lists per step (0.2 MB instead of about 1 MB).
- `window` (optional): `["2024-07-16T09:00", "2024-07-16T10:00"]`, a part of the storm; computed, not stored.
- `recompute` (optional): `true` ignores the stored replay.

Response:

```json
{
  "note": "Replay of recorded rain (…), not live data. …",
  "area": "da036", "buildings_in_area": 3899, "storm": "2024-07-16", "scenario": "smart", "start": "wet",
  "programme": "all_roofs", "roof_selection": null,
  "release_model": "live_triage.release:release_step", "release_model_is_placeholder": true,
  "window": ["2024-07-16T08:00", "2024-07-16T12:55"], "step_min": 5, "rain_total_mm": 73.5,
  "street_measures": [],
  "impact": {"critical_high": 387, "people_displaced": 3963, "exposed_peak": 82.9, "held_m3": 36305,
             "at_risk_now_peak": 704, "at_risk_now_peak_at": "2024-07-16T11:05", "buildings_at_risk_at_any_step": 711},
  "steps": [
    {"t": "2024-07-16T11:00", "rain_mm": 2.19, "rain_so_far_mm": 68.2, "forecast_next_hour_mm": 5.1,
     "at_risk_now": 688, "at_risk_within_hour": 23,
     "roofs": {"with_store": 3902, "stored_m3": 39744, "free_m3": 5016, "held_of_this_storm_m3": 33492, "to_sewer_m3": 8.7,
               "valves": {"closed": 3894, "throttled": 0, "open": 0}},
     "sewers": {"exposed": 79.9, "pipes_over_capacity": 37, "buildings_on_these_pipes": 350,
                "load_shares": {"roof": 0.0, "road": 0.198, "paved": 0.553, "perv": 0.249}},
     "surface": {"critical": 149, "high": 229, "moderate": 381, "people_displaced": 3927, "ponded_m3": 33049,
                 "street_storage_m3": 0, "relief_sewer_m3": 0},
     "contributing_roofs": [{"bldg_id": "…", "x": 308324, "y": 4839031, "roof_m2": 236, "exposed_buildings_caused": 0.02}],
     "actions": {
       "valves": {"hold": 3894, "release_slowly": 0, "empty": 0, "changed_now": [], "changed_now_count": 0},
       "inlets_to_clear_first": [{"pipe_id": "SL12407", "water_left_on_street_m3": 674, "pipe_load_ratio": 0.5}],
       "buildings_to_warn": {"new_at_risk_now": 21, "new_within_hour": 0,
                             "list": [{"bldg_id": "…", "when": "now", "reason": "sewer"}]}},
     "ids": {"at_risk_now": ["…"], "at_risk_within_hour": ["…"], "pipes_over_capacity": ["SL…"]}}
  ]
}
```

- One entry in `steps` per 5 minutes; the example values show the shape, not exact results. A time slider indexes `steps`.
- `at_risk_now`: buildings on a pipe that is over capacity now (runoff of the last 60 minutes) or in tier Critical or High of the surface picture for the rain so far. `at_risk_within_hour`: not at risk now, at risk in one of the next 12 steps (a perfect forecast).
- `ids.at_risk_now` / `ids.at_risk_within_hour`: `bldg_id` as in `web/buildings_4326.geojson`. `ids.pipes_over_capacity`: `pipe_id` as in the bundle's `sewers.gpkg` (pipes outside the box can appear).
- `sewers.exposed`: the weighted indicator of the tracing (see `POST /trace`), for the receivers inside the drainage area.
- `surface`: the engine's triage tiers and people displaced for the buildings inside the drainage area, for the rain so far.
- `actions.valves`: `hold` = closed, `release_slowly` = throttled, `empty` = open; `changed_now` lists up to 20 roofs whose valve changed in this step, largest first. `inlets_to_clear_first`: pipes that still have room while their street inlets are full. `buildings_to_warn.list`: up to 20, new ones first; `reason` is `sewer`, `surface` or `sewer and surface`.
- `contributing_roofs`: up to 20 roofs that load the pipes over capacity most in this step, after the stores (x, y in EPSG:2952).
- `impact`: worst step of the scenario for each number; `held_m3` is the most water of this storm held at one step (roofs and street storage).
- `GET /replay/options` → storms, scenarios, starts, `areas_with_stored_replays`, the release model in use. Stored today: `da036` (Briar Hill-Belgravia) and `da272` (Wychwood).
- `GET /replay/impact?area=da036&storm=2024-07-16` → the before/after table: `scenarios.wet|dry.<scenario>` = the `impact` object of each scenario, plus the placed street measures. 404 when `python -m live_triage.precompute` has not run for the area.
- `GET /replay/sensors?area=da036&storm=2024-07-16` → **synthetic** sewer sensor sites and readings, generated from the replay without measures ([[live-triage|Live triage]], section "Synthetic sewer sensors"): `note` (says synthetic), `assumptions` (all proposals), `sensors[]` = `{id, pipe_id, x, y, lon, lat, diameter_mm, storms_over_capacity, of_storms, buildings_downstream, alert_at, alert_during_internet_outage, model_pipe_over_capacity_at, model_buildings_downstream_at_risk_at_alert, model_buildings_downstream_at_risk_peak, model_buildings_downstream_at_risk_peak_at, …}`, `steps[]` = `{t, rain_mm, internet, readings: {S1: 0.83 | null, …}, buildings_on_sewers_over_capacity}`; a reading is the water level as a share of the pipe diameter, `null` = reading lost. `steps[]` has the same times as the steps of `POST /replay`. 404 when `python -m live_triage.sensors --area <area>` has not run. The lead-time study (sensors upstream of the bottlenecks, travel time in the sewers, rain trigger) is a file only: `data/live_triage/<area>/sensors_lead_<storm>.json`, not served.
- Errors: 400 with a message for an unknown area, storm, scenario or start.

## `GET /drainage-areas` and `GET /drainage-areas/profiles` (GRO-12)

- `GET /drainage-areas` → `{"count": 282, "geojson_url": "data/citywide/areas/areas_4326.geojson", "profiles_url": "drainage-areas/profiles", "id_field": "area_id", "storms": ["2010-06-27", …], "design_storm": {"total_mm": 80.0, "duration_min": 120.0}}`. The GeoJSON (EPSG:4326, 2.3 MB) is served by the existing `/data` mount; its properties are `area_id`, `name`, `neighbourhood`, `area_km2`, `n_buildings`, `buildings_per_ha`, `roof_share`, `impervious_share`, `combined_share`, `drains_to`, `end_kind`, `study_area`, `upstream`, `downstream`.
- `GET /drainage-areas/profiles` → `{"reference": {…}, "areas": [{…}, …]}`: one object per area with every field of `profiles.csv` (source shares, type, risk; two rain columns, suffix `_hist` and `_design`), joined to the GeoJSON by `area_id`. `reference` holds the city-wide line and the Area 1 box; show them as reference lines only, never as a general statement. `?area_id=DA036` returns one area. Fields: [[drainage-areas|Drainage areas]].

## `GET /areas/{area}` — static layers for the viewer

Returns `manifest.json` of the bundle plus URLs of `web/buildings_4326.geojson` and `dem_5m.tif`.

## Decisions

- **One CRS (EPSG:2952) in the contract**, reprojection to EPSG:4326 only in the viewer or in `web/` copies. *Ruled out:* mixed CRS between engine and viewer.
- **Tracing and drainage areas under their own paths** (`/trace`, `/drainage-areas`), not under `/areas/…`, which is taken by the area bundles. The routes live in `src/drainage_areas/api.py`; `flood_engine/api.py` only includes the router.
- **The replay under its own path** (`/replay`), with its routes in `src/live_triage/api.py`; `flood_engine/api.py` only includes the router. It is labelled as a replay in every response (`note`).
- **No numeric defaults for measures or design storms in the contract**: retention depths and return-period storms need a cited source first. *Ruled out:* the uncited values in the project brief.
