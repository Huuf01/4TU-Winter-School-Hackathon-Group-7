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

## `GET /areas/{area}` — static layers for the viewer

Returns `manifest.json` of the bundle plus URLs of `web/buildings_4326.geojson` and `dem_5m.tif`.

## Decisions

- **One CRS (EPSG:2952) in the contract**, reprojection to EPSG:4326 only in the viewer or in `web/` copies. *Ruled out:* mixed CRS between engine and viewer.
- **No numeric defaults for measures or design storms in the contract**: retention depths and return-period storms need a cited source first. *Ruled out:* the uncited values in the project brief.
