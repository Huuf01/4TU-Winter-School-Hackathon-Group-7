export type MeasureType =
  | 'extensive_green_roof'
  | 'blue_roof'
  | 'blue_green_roof'
  | 'cistern_disconnection';

export type InterventionType =
  | 'green_infiltration_corridor'
  | 'underground_tank'
  | 'sewer_relief'
  | 'underground_basin';

export type CostTier = 'low' | 'medium' | 'high';

export type TriageTier = 'Critical' | 'High' | 'Moderate' | 'Low';

export type DamageBand = 'none' | 'low' | 'moderate' | 'high' | 'severe';

export type HyetographType = 'uniform' | 'chicago' | 'front' | 'back';

export type ViewMode = 'baseline' | 'with_measures' | 'delta';

export type PipeStatus = 'surcharged' | 'inlets_full' | 'high' | 'ok' | 'not_modelled';

export interface StormCellConfig {
  centre_xy: [number, number];
  radius_m: number;
  track_azimuth_deg?: number;
  track_speed_kmh?: number;
}

export interface StormConfig {
  preset_id?: string;
  total_mm?: number;
  duration_h?: number;
  hyetograph?: HyetographType;
  cell?: StormCellConfig;
}

export interface SelectedMeasure {
  bldg_id: string;
  type: MeasureType;
}

export interface SelectedIntervention {
  type: InterventionType;
  street_id?: number | string;
  pipe_id?: string;
  park_id?: number | string;
  xy?: [number, number];
  width_m?: number;
  depth_m?: number;
  volume_m3?: number;
  diameter_mm?: number;
  added_capacity_m3s?: number;
}

export interface SimulateRequest {
  area: string;
  storm: StormConfig;
  measures?: SelectedMeasure[];
  interventions?: SelectedIntervention[];
  options?: {
    sewer_capacity?: boolean;
    return_grid?: boolean;
    /** GRO-4 Easter egg, off by default */
    gpu_datacenter?: boolean;
    /** GRO-16: share of roof storage empty at the storm start (1 = dry start) */
    roof_storage_available?: number;
  };
}

/** GRO-4: the GPU data centre block, only when options.gpu_datacenter is true */
export interface GpuDatacenterResult {
  bldg_id: string;
  label: string;
  depth_max_m: number;
  steam_intensity: number;
  vaporized_m3: number;
  vaporization_limit_m3: number;
  alert: string | null;
  recommendation: {
    title: string;
    measures: SelectedMeasure[];
    rack_elevation_m: number;
    text: string;
  } | null;
}

export interface TriageFactors {
  depth: number;
  use: number;
  displacement: number;
  damage: number;
}

export interface BuildingResult {
  bldg_id: string;
  depth_max_m: number;
  depth_mean_m: number;
  building_use: string;
  people_displaced_est: number;
  damage_band: DamageBand;
  triage_tier: TriageTier;
  factors: TriageFactors;
  eligible_measures: MeasureType[];
  existing_green_roof?: boolean;
  roof_retained_m3?: number;
  /** GRO-8: roof downspout micro-hydro energy over the storm (live engine only) */
  flood_power_kwh?: number;
  /** GRO-8: hours that energy runs a 150 W local triage hub (live engine only) */
  hub_hours?: number;
}

export interface PipeResult {
  pipe_id: string;
  flow_type: string | null;
  combined_sewer: boolean;
  capacity_m3s: number;
  status: PipeStatus;
  load_ratio: number | null;
  inlet_ratio: number | null;
  conveyed_m3?: number;
}

export interface CostSummary {
  total_cost_cad: number;
  cost_by_tier: Record<CostTier, number>;
  count_by_tier: Record<CostTier, number>;
  cost_per_m3_retained_cad: number | null;
}

export interface SimulationKpis {
  flooded_area_m2: number;
  buildings_by_tier: Record<TriageTier, number>;
  people_displaced_est: number;
  runoff_retained_m3: number;
  sewer_overloaded_pipes: number;
  sewer_surcharged_pipes?: number;
  intervention_storage_m3?: number;
  relief_sewer_m3?: number;
  total_cost_cad?: number;
  cost_summary?: CostSummary;
  delta_vs_baseline: {
    flooded_area_m2?: number;
    buildings_high_or_critical?: number;
    people_displaced_est?: number;
    people_displaced_avoided?: number;
    sewer_overloaded_pipes?: number;
    sewer_surcharged_pipes?: number;
    stormwater_retained_added_m3?: number;
    intervention_storage_added_m3?: number;
    relief_sewer_added_m3?: number;
    [key: string]: number | undefined;
  } | null;
}

export interface SimulateResponse {
  run_id: string;
  area: string;
  grid: {
    crs: 'EPSG:2952';
    cell_size_m: number;
    bbox: [number, number, number, number];
    shape?: [number, number];
    max_depth_url: string;
    delta_depth_url: string | null;
    max_depth_bin_url?: string;
    delta_depth_bin_url?: string | null;
  };
  buildings: BuildingResult[];
  pipes?: PipeResult[];
  interventions?: Array<Record<string, unknown>>;
  kpis: SimulationKpis;
  gpu_datacenter?: GpuDatacenterResult;
}

export interface AreaManifest {
  area: string;
  name: string;
  lonlat_bbox: [number, number, number, number];
  crs: 'EPSG:2952';
  bbox: [number, number, number, number];
  cell_size_m: number;
  summary?: {
    dem?: {
      shape?: [number, number];
      min?: number;
      max?: number;
    };
    buildings?: {
      count?: number;
      existing_green_roof?: number;
    };
    sewers?: {
      count?: number;
    };
  };
}

export interface StormPresetEntry {
  id: string;
  name?: string;
  type: 'historical' | 'synthetic';
  source?: string;
  nearest_gauge_to_area?: {
    gauge_id: string;
    distance_m: number;
    total_mm: number;
  };
}

export interface StormsFile {
  crs: string;
  presets: StormPresetEntry[];
}

export interface BuildingFeatureProperties {
  bldg_id: string;
  height_avg_m: number;
  base_above_ground_m: number;
  storeys_est: number;
  building_use: string;
  existing_green_roof: boolean;
  footprint_area_m2: number;
}

export interface BuildingGeoJsonFeature {
  type: 'Feature';
  properties: BuildingFeatureProperties;
  geometry: {
    type: 'Polygon' | 'MultiPolygon';
    coordinates: number[][][] | number[][][][];
  };
}

export interface BuildingGeoJsonCollection {
  type: 'FeatureCollection';
  features: BuildingGeoJsonFeature[];
}

export interface StreetFeatureProperties {
  street_id: number | string;
  name: string | null;
  road_class: string | null;
  length_m?: number;
}

export interface StreetGeoJsonFeature {
  type: 'Feature';
  properties: StreetFeatureProperties;
  geometry: {
    type: 'LineString' | 'MultiLineString';
    coordinates: number[][] | number[][][];
  };
}

export interface StreetGeoJsonCollection {
  type: 'FeatureCollection';
  features: StreetGeoJsonFeature[];
}

export interface SewerFeatureProperties {
  pipe_id: string;
  flow_type: string | null;
  diameter_mm: number | null;
  us_manhole: string | null;
  ds_manhole: string | null;
  length_m?: number;
}

export interface SewerGeoJsonFeature {
  type: 'Feature';
  properties: SewerFeatureProperties;
  geometry: {
    type: 'LineString' | 'MultiLineString';
    coordinates: number[][] | number[][][];
  };
}

export interface SewerGeoJsonCollection {
  type: 'FeatureCollection';
  features: SewerGeoJsonFeature[];
}

export interface DepthGridData {
  width: number;
  height: number;
  values: Float32Array;
}

export interface SimulationBundleResult {
  baselineResponse: SimulateResponse;
  currentResponse: SimulateResponse;
  baselineGrid: DepthGridData;
  currentGrid: DepthGridData;
  deltaGrid: DepthGridData | null;
  engineMode: 'local-surrogate' | 'live-api';
  runtimeMs: number;
}

// GRO-14: Drainage areas, source profiles & /trace types (GRO-12 backend)

export type DrainageColorMode = 'leading_source' | 'risk_score';
export type DrainageSourceKey = 'roofs' | 'roads' | 'other_paved' | 'unpaved';
export type DrainageLeadingSource = 'roofs' | 'roads' | 'other paved' | 'unpaved' | 'none';
export type DrainageAreaType = 'roof-dominated' | 'street/ground-dominated' | 'no overload';

export interface DrainageAreasMeta {
  count: number;
  geojson_url: string;
  profiles_url: string;
  id_field: string;
  storms: string[];
  design_storm: {
    total_mm: number;
    duration_min: number;
  };
}

export interface DrainageSourceShares {
  roofs: number | null;
  roads: number | null;
  other_paved: number | null;
  unpaved: number | null;
}

export interface DrainageReference {
  note: string;
  city: {
    hist: {
      exposed_buildings_mean_per_rain: number;
      load_share: DrainageSourceShares;
    };
    design: {
      exposed_buildings_mean_per_rain: number;
      load_share: DrainageSourceShares;
    };
  };
  storms: string[];
  design_storm: {
    total_mm: number;
    duration_min: number;
  };
}

export interface DrainageAreaProfile {
  area_id: string;
  name: string;
  neighbourhood: string;
  study_area: string;
  area_km2: number;
  n_buildings: number;
  buildings_per_ha: number;
  roof_share: number;
  impervious_share: number;
  combined_share: number;
  sewer_system: string;
  n_parts: number;
  largest_part_share: number;
  lon: number;
  lat: number;
  xmin: number;
  ymin: number;
  xmax: number;
  ymax: number;
  load_share_roofs_hist: number | null;
  load_share_roads_hist: number | null;
  load_share_other_paved_hist: number | null;
  load_share_unpaved_hist: number | null;
  leading_source_hist: DrainageLeadingSource;
  type_hist: DrainageAreaType;
  exposed_hist: number | null;
  buildings_on_overloaded_hist: number | null;
  load_share_roofs_design: number | null;
  load_share_roads_design: number | null;
  load_share_other_paved_design: number | null;
  load_share_unpaved_design: number | null;
  leading_source_design: DrainageLeadingSource;
  type_design: DrainageAreaType;
  lead_points_design: number | null;
  exposed_design: number | null;
  buildings_on_overloaded_design: number | null;
  risk_score: number | null;
  risk_rank: number | null;
  storms_hit_observed: number | null;
  load_share_from_upstream_areas_design: number | null;
}

export interface DrainageProfilesResponse {
  reference: DrainageReference;
  areas: DrainageAreaProfile[];
}

export interface DrainageAreaGeoJsonProperties {
  area_id: string;
  name: string;
  neighbourhood: string;
  area_km2: number;
  n_buildings: number;
  buildings_per_ha: number;
  roof_share: number;
  impervious_share: number;
  combined_share: number;
  drains_to: string;
  end_kind: string;
  study_area: string;
  upstream: string;
  downstream: string;
}

export interface DrainageAreaGeoJsonFeature {
  type: 'Feature';
  properties: DrainageAreaGeoJsonProperties;
  geometry: {
    type: 'Polygon' | 'MultiPolygon';
    coordinates: number[][][] | number[][][][];
  };
}

export interface DrainageAreaGeoJsonCollection {
  type: 'FeatureCollection';
  features: DrainageAreaGeoJsonFeature[];
}

export interface TraceRequest {
  storm: {
    historic?: string;
    preset_id?: string;
    total_mm?: number;
    duration_h?: number;
    cell?: StormCellConfig;
  };
  receivers: {
    area_id?: string;
    area_ids?: string[];
    bundle?: string;
    bbox?: [number, number, number, number];
  };
  top_roofs?: number;
  max_items?: number;
}

export interface TracePipe {
  pipe_id: string;
  flow_type: string;
  line_lonlat: [[number, number], [number, number]];
  load_ratio: number;
  severity: number;
  exposed_buildings: number;
  area_id: string;
}

export interface TraceBuilding {
  lonlat: [number, number];
  xy: [number, number];
  roof_m2: number;
  area_id: string | null;
  severity: number;
  pipe_id: string;
  bldg_id?: string | null;
}

export interface TraceTopRoof {
  rank: number;
  lonlat: [number, number];
  xy: [number, number];
  roof_m2: number;
  area_id: string | null;
  runoff_m3: number;
  peak_l_s: number;
  attributed_exposed_buildings: number;
  pipe_id: string;
  bldg_id?: string | null;
}

export interface TraceContributingArea {
  area_id: string;
  name: string;
  attributed_exposed_buildings: number;
  share: number;
  contribution_share: DrainageSourceShares;
}

export interface TraceResponse {
  storm: {
    type: string;
    storm?: string;
    total_mm?: number;
    duration_h?: number;
    rain_mm: {
      total_median: number;
      peak60_median: number;
    };
  };
  receivers: {
    kind: string;
    area_ids?: string[];
    names?: string[];
    buildings: number;
  };
  kpis: {
    pipes_overloaded_city: number;
    pipes_overloaded_with_receivers: number;
    buildings_on_overloaded_pipes: number;
    exposed_buildings: number;
    contribution_share: DrainageSourceShares;
    contribution_exposed_buildings: DrainageSourceShares;
    leading_source: DrainageLeadingSource;
    type: DrainageAreaType;
    lead_points: number | null;
    share_from_outside_receivers: number | null;
  };
  overloaded_pipes: TracePipe[];
  exposed_buildings: TraceBuilding[];
  top_roofs: TraceTopRoof[];
  contributing_areas: TraceContributingArea[];
  limits: string;
  seconds: number;
}
