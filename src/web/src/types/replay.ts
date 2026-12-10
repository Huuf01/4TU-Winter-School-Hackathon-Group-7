/** Stage 2 replay (GRO-18): shapes of POST /replay and GET /replay/sensors, see docs/api-contract.md. */
export type ReplayScenario = 'none' | 'passive' | 'passive_street' | 'smart' | 'smart_street';

export interface ReplayStep {
  t: string;
  rain_mm: number;
  rain_so_far_mm: number;
  forecast_next_hour_mm: number;
  at_risk_now: number;
  at_risk_within_hour: number;
  roofs: {
    with_store: number;
    stored_m3: number;
    free_m3: number;
    held_of_this_storm_m3: number;
    to_sewer_m3: number;
  };
  sewers: {
    exposed: number;
    pipes_over_capacity: number;
    buildings_on_these_pipes: number;
  };
  surface: {
    critical: number;
    high: number;
    moderate: number;
    people_displaced: number;
    ponded_m3: number;
  };
  actions: {
    inlets_to_clear_first: Array<{
      pipe_id: string;
      water_left_on_street_m3: number;
      pipe_load_ratio: number;
    }>;
    buildings_to_warn: {
      new_at_risk_now: number;
      new_within_hour: number;
      list: Array<{ bldg_id: string; when: string; reason: string }>;
    };
  };
  ids?: {
    at_risk_now: string[];
    at_risk_within_hour: string[];
    pipes_over_capacity: string[];
  };
}

export interface ReplayResponse {
  note: string;
  area: string;
  buildings_in_area: number;
  storm: string;
  scenario: ReplayScenario;
  start: string;
  programme: string;
  window: [string, string];
  step_min: number;
  rain_total_mm: number;
  street_measures: Array<{ type: string; pipe_id?: string; street_id?: string | number }>;
  impact: {
    critical_high: number;
    people_displaced: number;
    exposed_peak: number;
    held_m3: number;
    at_risk_now_peak: number;
    at_risk_now_peak_at: string;
    buildings_at_risk_at_any_step: number;
  };
  steps: ReplayStep[];
}

export interface ReplaySensor {
  id: string;
  pipe_id: string;
  lon: number;
  lat: number;
  diameter_mm: number;
  storms_over_capacity: number;
  of_storms: number;
  buildings_downstream: number;
  alert_level?: number;
  alert_at: string | null;
}

export interface ReplaySensorsResponse {
  note: string;
  sensors: ReplaySensor[];
  steps: Array<{
    t: string;
    rain_mm: number;
    internet: boolean;
    readings: Record<string, number | null>;
  }>;
}

/** One synthetic sensor at the slider step: level as a share of the pipe diameter (null = reading lost). */
export interface ReplaySensorDot {
  id: string;
  lonLat: [number, number];
  level: number | null;
  alert: boolean;
}

/** What the map needs of one replay step. */
export interface ReplayMapState {
  atRiskNow: Set<string>;
  atRiskWithinHour: Set<string>;
  /** synthetic sewer sensors (only with the scenario they were generated from: no measures) */
  sensors: ReplaySensorDot[];
}
