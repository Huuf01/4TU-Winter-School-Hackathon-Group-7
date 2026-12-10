import type { CostTier, InterventionType, MeasureType } from '../types/contract';

export interface CostTierMeta {
  tier: CostTier;
  symbol: '$' | '$$' | '$$$';
  label: string;
  shortLabel: string;
  color: string;
  bg: string;
  border: string;
}

export const COST_TIER_META: Record<CostTier, CostTierMeta> = {
  low: {
    tier: 'low',
    symbol: '$',
    label: '$ Low Cost',
    shortLabel: 'Low Cost',
    color: '#6ee7b7',
    bg: 'rgba(16, 185, 129, 0.16)',
    border: 'rgba(16, 185, 129, 0.4)',
  },
  medium: {
    tier: 'medium',
    symbol: '$$',
    label: '$$ Medium Cost',
    shortLabel: 'Medium Cost',
    color: '#fcd34d',
    bg: 'rgba(245, 158, 11, 0.16)',
    border: 'rgba(245, 158, 11, 0.42)',
  },
  high: {
    tier: 'high',
    symbol: '$$$',
    label: '$$$ High Infrastructure',
    shortLabel: 'High Infra',
    color: '#fda4af',
    bg: 'rgba(244, 63, 94, 0.16)',
    border: 'rgba(244, 63, 94, 0.42)',
  },
};

export interface RoofMeasureCostMeta {
  tier: CostTier;
  flatCad?: number;
  perM2Cad?: number;
  unitNote: string;
}

export const ROOF_MEASURE_COST_META: Record<MeasureType, RoofMeasureCostMeta> = {
  cistern_disconnection: {
    tier: 'low',
    flatCad: 3500,
    unitNote: '~$3,500 / building',
  },
  blue_roof: {
    tier: 'low',
    perM2Cad: 60,
    unitNote: '~$60 / m² roof',
  },
  extensive_green_roof: {
    tier: 'medium',
    perM2Cad: 220,
    unitNote: '~$220 / m² roof',
  },
  blue_green_roof: {
    tier: 'medium',
    perM2Cad: 280,
    unitNote: '~$280 / m² roof',
  },
};

export interface InterventionMeta {
  type: InterventionType;
  label: string;
  shortLabel: string;
  tier: CostTier;
  unitNote: string;
  description: string;
  defaultSpecs: string;
}

export const INTERVENTION_META: Record<InterventionType, InterventionMeta> = {
  green_infiltration_corridor: {
    type: 'green_infiltration_corridor',
    label: 'Green Infiltration Corridor',
    shortLabel: 'Green Corridor',
    tier: 'medium',
    unitNote: '~$1,200 / m corridor',
    description:
      'Street-edge vegetated bioswale capturing surface runoff with engineered soil infiltration.',
    defaultSpecs: '2.0 m wide × 0.30 m ponding · 15 mm/h infiltration (Toronto GI 2021)',
  },
  underground_tank: {
    type: 'underground_tank',
    label: 'Underground Retention Tank',
    shortLabel: 'Underground Tank',
    tier: 'high',
    unitNote: '~$1,500 / m³ storage',
    description:
      'Subsurface concrete storage chamber linked to this sewer segment, shaving peak conveyed load downstream.',
    defaultSpecs: '2,000 m³ retention basin (~$3.0M planning est.)',
  },
  sewer_relief: {
    type: 'sewer_relief',
    label: 'Sewer Relief Pipe',
    shortLabel: 'Sewer Relief',
    tier: 'high',
    unitNote: '~$4,500 / m pipe',
    description:
      'Parallel 900 mm relief sewer relieving overloaded street inlets and downstream pipe capacity.',
    defaultSpecs: '900 mm parallel pipe at existing invert slope',
  },
  underground_basin: {
    type: 'underground_basin',
    label: 'Highview Park Underground Basin',
    shortLabel: 'Highview Basin',
    tier: 'high',
    unitNote: '~$1,500 / m³ storage (~$60M)',
    description:
      '40,000 m³ subsurface concrete stormwater cavern beneath Highview Park connected to surrounding storm/combined sewers and overland flow.',
    defaultSpecs: '40,000 m³ park cavern + 250 m sewer collector tie-ins',
  },
};

export const DEFAULT_TANK_VOLUME_M3 = 2000;
export const HIGHVIEW_PARK_ID = 41004;
export const HIGHVIEW_BASIN_VOLUME_M3 = 40000;

export function estimateBasinCost(volumeM3 = HIGHVIEW_BASIN_VOLUME_M3): number {
  return Math.round(Math.max(volumeM3, 0) * 1500);
}

export function estimateRoofMeasureCost(type: MeasureType, footprintM2: number): number {
  const meta = ROOF_MEASURE_COST_META[type];
  if (meta.flatCad !== undefined) return meta.flatCad;
  return Math.round((meta.perM2Cad ?? 0) * Math.max(footprintM2, 0));
}

export function estimateStreetCorridorCost(lengthM: number): number {
  return Math.round(Math.max(lengthM, 0) * 1200);
}

export function estimateTankCost(volumeM3 = DEFAULT_TANK_VOLUME_M3): number {
  return Math.round(Math.max(volumeM3, 0) * 1500);
}

export function estimateSewerReliefCost(lengthM: number): number {
  return Math.round(Math.max(lengthM, 0) * 4500);
}

export function formatCad(amount: number): string {
  if (!Number.isFinite(amount) || amount <= 0) return '$0';
  if (amount >= 1_000_000) {
    return `$${(amount / 1_000_000).toFixed(2)}M`;
  }
  if (amount >= 10_000) {
    return `$${Math.round(amount / 1_000)}k`;
  }
  return `$${Math.round(amount).toLocaleString()}`;
}
