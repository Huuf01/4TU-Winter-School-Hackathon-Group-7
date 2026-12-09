export type MeasureType =
  | 'extensive_green_roof'
  | 'blue_roof'
  | 'blue_green_roof'
  | 'cistern_disconnection';

export type TriageTier = 'Critical' | 'High' | 'Moderate' | 'Low';

export type DamageBand = 'none' | 'low' | 'moderate' | 'high' | 'severe';

export type HyetographType = 'uniform' | 'chicago' | 'front' | 'back';

export type ViewMode = 'baseline' | 'with_measures' | 'delta';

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

export interface SimulateRequest {
  area: string;
  storm: StormConfig;
  measures?: SelectedMeasure[];
  options?: {
    sewer_capacity?: boolean;
    return_grid?: boolean;
    /** GRO-4 Easter egg, off by default */
    gpu_datacenter?: boolean;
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
  /** GRO-8: roof downspout micro-hydro energy over the storm (live engine only) */
  flood_power_kwh?: number;
  /** GRO-8: hours that energy runs a 150 W local triage hub (live engine only) */
  hub_hours?: number;
}

export interface SimulationKpis {
  flooded_area_m2: number;
  buildings_by_tier: Record<TriageTier, number>;
  people_displaced_est: number;
  runoff_retained_m3: number;
  sewer_overloaded_pipes: number;
  delta_vs_baseline: {
    flooded_area_m2?: number;
    buildings_high_or_critical?: number;
    people_displaced_est?: number;
    sewer_overloaded_pipes?: number;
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
    max_depth_url: string;
    delta_depth_url: string | null;
  };
  buildings: BuildingResult[];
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
