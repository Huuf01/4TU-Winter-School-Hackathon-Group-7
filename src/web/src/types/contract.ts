export type MeasureType =
  | 'extensive_green_roof'
  | 'blue_roof'
  | 'blue_green_roof'
  | 'cistern_disconnection';

export type InterventionType =
  | 'green_infiltration_corridor'
  | 'underground_tank'
  | 'sewer_relief';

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
