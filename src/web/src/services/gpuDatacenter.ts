/**
 * GRO-4 Easter egg: a Liberty Village building plays a local AI / GPU data centre.
 * Off unless the user turns it on. With the live API the engine computes the block
 * (src/flood_engine/gpu_datacenter.py); with the in-browser surrogate the same thresholds are
 * applied here to the surrogate's building depth. Two approximations: the surrogate has no ponded
 * volume, so boiled-off water = heat limit x intensity; and the roofs within 250 m stand in for the
 * roofs that drain to the building.
 */
import type {
  BuildingGeoJsonFeature,
  BuildingResult,
  GpuDatacenterResult,
  MeasureType,
  SelectedMeasure,
  SimulateResponse,
} from '../types/contract';

// Same values as GPU_DC in src/flood_engine/config.py
export const GPU_DC = {
  bldgId: 'TO3DM2025-101157',
  bldgIdByArea: {
    area1: 'TO3DM2025-101157',
    da034: 'TO3DM2025-370848',
    da208: 'TO3DM2025-75947',
    da036: 'TO3DM2025-116908',
    da272: 'TO3DM2025-109055',
  } as Record<string, string>,
  label: 'Local AI / GPU Data Center (Critical Compute)',
  alert: 'GPU Cluster at risk — involuntary liquid cooling detected',
  itLoadW: 20e6, // ASSUMPTION: a 20 MW AI hall
  latentHeatJPerKg: 2.257e6, // latent heat of vaporization of water
  minDepthM: 0.05, // below this the building counts as dry (triage floor)
  fullPlumeDepthM: 0.5, // ASSUMPTION: plume at full strength from 0.5 m
  rackFreeboardM: 0.3, // FEMA freeboard of 1 ft above the flood level
  surrogateRadiusM: 250, // surrogate only: roofs within this distance count as draining to the site
};

const MEASURE_PREFERENCE: MeasureType[] = [
  'blue_roof',
  'blue_green_roof',
  'extensive_green_roof',
  'cistern_disconnection',
];

export function gpuBldgIdForArea(area?: string): string {
  if (!area) return GPU_DC.bldgId;
  return GPU_DC.bldgIdByArea[area] ?? GPU_DC.bldgId;
}

export function featureCentroid(f: BuildingGeoJsonFeature): [number, number] {
  const g = f.geometry as GeoJSON.Polygon | GeoJSON.MultiPolygon;
  const ring = g.type === 'Polygon' ? g.coordinates[0] : g.coordinates[0][0];
  let x = 0;
  let y = 0;
  for (const [lon, lat] of ring) {
    x += lon;
    y += lat;
  }
  return [x / ring.length, y / ring.length];
}

function metresBetween(a: [number, number], b: [number, number]): number {
  const kx = 111320 * Math.cos((a[1] * Math.PI) / 180);
  return Math.hypot((a[0] - b[0]) * kx, (a[1] - b[1]) * 110540);
}

/** Surrogate stand-in for the engine's block (the engine traces the drainage tree; here: nearby roofs). */
function surrogateBlock(
  response: SimulateResponse,
  features: BuildingGeoJsonFeature[],
  durationH: number,
): GpuDatacenterResult | undefined {
  const bldgId = gpuBldgIdForArea(response.area);
  const me = response.buildings.find((b) => b.bldg_id === bldgId);
  const site = features.find((f) => f.properties.bldg_id === bldgId);
  if (!me || !site) return undefined;
  const depth = me.depth_max_m;
  const flooded = depth >= GPU_DC.minDepthM;
  const limit = (GPU_DC.itLoadW * durationH * 3600) / GPU_DC.latentHeatJPerKg / 1000;
  const intensity = flooded
    ? Math.min(1, (depth - GPU_DC.minDepthM) / (GPU_DC.fullPlumeDepthM - GPU_DC.minDepthM))
    : 0;
  const block: GpuDatacenterResult = {
    bldg_id: bldgId,
    label: GPU_DC.label,
    depth_max_m: depth,
    steam_intensity: Number(intensity.toFixed(3)),
    vaporized_m3: Number((limit * intensity).toFixed(1)),
    vaporization_limit_m3: Number(limit.toFixed(1)),
    alert: null,
    recommendation: null,
  };
  if (!flooded) return block;
  const c = featureCentroid(site);
  const byId = new Map<string, BuildingResult>(response.buildings.map((b) => [b.bldg_id, b]));
  const measures: SelectedMeasure[] = [];
  for (const f of features) {
    if (metresBetween(featureCentroid(f), c) > GPU_DC.surrogateRadiusM) continue;
    const el = byId.get(f.properties.bldg_id)?.eligible_measures ?? [];
    const t = MEASURE_PREFERENCE.find((m) => el.includes(m));
    if (t) measures.push({ bldg_id: f.properties.bldg_id, type: t });
  }
  const rack = Math.ceil((depth + GPU_DC.rackFreeboardM) * 10) / 10;
  block.alert = GPU_DC.alert;
  block.recommendation = {
    title: 'Blue Roof + Rack Elevation',
    measures,
    rack_elevation_m: rack,
    text: `Fit blue roofs on the data centre and roof storage on the ${Math.max(0, measures.length - 1)} roofs around it, and raise the racks at least ${rack.toFixed(1)} m above the ground floor (${GPU_DC.rackFreeboardM.toFixed(1)} m freeboard over the flood depth).`,
  };
  return block;
}

/** The block to show, or null when the mode is off. */
export function gpuDatacenterState(
  enabled: boolean,
  response: SimulateResponse | null | undefined,
  features: BuildingGeoJsonFeature[],
  durationH: number,
): GpuDatacenterResult | null {
  if (!enabled || !response) return null;
  return response.gpu_datacenter ?? surrogateBlock(response, features, durationH) ?? null;
}
