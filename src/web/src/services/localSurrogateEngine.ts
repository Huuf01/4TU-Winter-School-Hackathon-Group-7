import type {
  AreaManifest,
  BuildingGeoJsonFeature,
  BuildingResult,
  DamageBand,
  DepthGridData,
  HyetographType,
  MeasureType,
  SelectedMeasure,
  SimulateRequest,
  SimulateResponse,
  SimulationBundleResult,
  TriageTier,
} from '../types/contract';
import { lonLatToEpsg2952 } from '../utils/depthOverlay';

export interface MeasureDefinition {
  type: MeasureType;
  label: string;
  shortLabel: string;
  retentionMm: number;
  description: string;
}

export const MEASURE_CATALOG: Record<MeasureType, MeasureDefinition> = {
  extensive_green_roof: {
    type: 'extensive_green_roof',
    label: 'Extensive Green Roof',
    shortLabel: 'Green Roof',
    retentionMm: 20,
    description: 'Shallow vegetated substrate retaining ~20 mm of storm rainfall.',
  },
  blue_roof: {
    type: 'blue_roof',
    label: 'Blue Roof (Controlled Detention)',
    shortLabel: 'Blue Roof',
    retentionMm: 102,
    description: 'Controlled-flow drain holds up to ~102 mm (maximum at the drain); drains within 24-72 h.',
  },
  blue_green_roof: {
    type: 'blue_green_roof',
    label: 'Blue-Green Roof',
    shortLabel: 'Blue-Green',
    retentionMm: 83,
    description: 'Green layer (12 mm) over storage crates (71 mm): ~83 mm (Busker et al. 2022).',
  },
  cistern_disconnection: {
    type: 'cistern_disconnection',
    label: 'Roof Cistern / Downspout Disconnection',
    shortLabel: 'Cistern',
    retentionMm: 5,
    description: 'Captures or redirects the first 5 mm of roof runoff for smaller/pitched roofs.',
  },
};

export interface HistoricalPresetConfig {
  id: string;
  label: string;
  subtitle: string;
  total_mm: number;
  duration_h: number;
  hyetograph: HyetographType;
  hotspot?: { centre_xy: [number, number]; radius_m: number };
  sourceNote: string;
}

export const HISTORICAL_PRESETS: HistoricalPresetConfig[] = [
  {
    id: 'hist-2024-07-16',
    label: '16 July 2024 Cloudburst',
    subtitle: '122.5 mm · 3.0 h · Nearest gauge RG_057',
    total_mm: 122.5,
    duration_h: 3.0,
    hyetograph: 'chicago',
    hotspot: { centre_xy: [311950, 4833250], radius_m: 1450 },
    sourceNote: 'Open Data Toronto 5-min gauges (RG_057, 49.2 mm peak 60-min)',
  },
  {
    id: 'hist-2013-07-08',
    label: '8 July 2013 Storm',
    subtitle: '87.0 mm · 2.5 h · Nearest gauge RG-003',
    total_mm: 87.0,
    duration_h: 2.5,
    hyetograph: 'chicago',
    hotspot: { centre_xy: [311350, 4833450], radius_m: 1200 },
    sourceNote: 'Open Data Toronto storm gauge totals (>100 yr class at RG-003)',
  },
  {
    id: 'hist-2005-08-19',
    label: '19 Aug 2005 Storm (Ref.)',
    subtitle: '103.0 mm · 3.0 h · Front-loaded cloudburst',
    total_mm: 103.0,
    duration_h: 3.0,
    hyetograph: 'front',
    hotspot: { centre_xy: [311650, 4833600], radius_m: 1350 },
    sourceNote: 'Kaur et al. (2025) 2005 historical validation reference',
  },
];

const GRID_W = 120;
const GRID_H = 78;

interface IndexedBuilding {
  bldg_id: string;
  cx: number;
  cy: number;
  row: number;
  col: number;
  height_avg_m: number;
  storeys_est: number;
  building_use: string;
  existing_green_roof: boolean;
  footprint_area_m2: number;
  eligible_measures: MeasureType[];
  useFactor: number;
}

function computePolygonCentroidLonLat(feature: BuildingGeoJsonFeature): [number, number] {
  const ring =
    feature.geometry.type === 'Polygon'
      ? (feature.geometry.coordinates as number[][][])[0]
      : (feature.geometry.coordinates as number[][][][])[0][0];
  let sumLon = 0;
  let sumLat = 0;
  const count = Math.max(1, ring.length - 1);
  for (let i = 0; i < count; i++) {
    sumLon += ring[i][0];
    sumLat += ring[i][1];
  }
  return [sumLon / count, sumLat / count];
}

// GRO-21: as the flood engine's default, every roof can take every measure (upper bound: roof shape and
// spare load are unknown); a roof that already has a green roof is not offered a green or blue-green roof again.
function getEligibleMeasures(
  _footprintAreaM2: number,
  _heightAvgM: number,
  existingGreenRoof: boolean,
): MeasureType[] {
  const all: MeasureType[] = ['extensive_green_roof', 'blue_roof', 'blue_green_roof', 'cistern_disconnection'];
  return existingGreenRoof
    ? all.filter((m) => m !== 'extensive_green_roof' && m !== 'blue_green_roof')
    : all;
}

function getUseFactor(buildingUse: string): number {
  switch (buildingUse) {
    case 'residential':
      return 0.85;
    case 'mixed_residential_commercial':
      return 0.72;
    case 'employment_industrial':
      return 0.45;
    case 'open_space':
      return 0.25;
    default:
      return 0.52;
  }
}

function indexBuildings(
  features: BuildingGeoJsonFeature[],
  manifest: AreaManifest,
): IndexedBuilding[] {
  const [minX, minY, maxX, maxY] = manifest.bbox;
  const spanX = maxX - minX;
  const spanY = maxY - minY;

  return features.map((f) => {
    const [lon, lat] = computePolygonCentroidLonLat(f);
    const [cx, cy] = lonLatToEpsg2952(lon, lat, manifest);
    const col = Math.max(0, Math.min(GRID_W - 1, Math.floor(((cx - minX) / spanX) * GRID_W)));
    const row = Math.max(0, Math.min(GRID_H - 1, Math.floor(((maxY - cy) / spanY) * GRID_H)));
    const p = f.properties;
    return {
      bldg_id: p.bldg_id,
      cx,
      cy,
      row,
      col,
      height_avg_m: p.height_avg_m ?? 6,
      storeys_est: p.storeys_est ?? 2,
      building_use: p.building_use ?? 'unknown',
      existing_green_roof: Boolean(p.existing_green_roof),
      footprint_area_m2: p.footprint_area_m2 ?? 120,
      eligible_measures: getEligibleMeasures(
        p.footprint_area_m2 ?? 120,
        p.height_avg_m ?? 6,
        Boolean(p.existing_green_roof),
      ),
      useFactor: getUseFactor(p.building_use ?? 'unknown'),
    };
  });
}

// Coherent Downtown West low-lying ponding corridors (Liberty Village basin, King West sag, Fort York / Lake Shore)
const TOPOGRAPHIC_BASINS = [
  { x: 311180, y: 4833280, rx: 320, ry: 210, weight: 1.2 }, // Liberty Village rail corridor depression
  { x: 311780, y: 4833020, rx: 360, ry: 220, weight: 1.1 }, // Fort York / Garrison Common low ground
  { x: 312320, y: 4833420, rx: 280, ry: 190, weight: 1.06 }, // Bathurst / Front sag
  { x: 311560, y: 4833720, rx: 300, ry: 170, weight: 0.85 }, // King West pocket
  { x: 310940, y: 4832950, rx: 270, ry: 190, weight: 0.98 }, // Dufferin / Exhibition underpass
];

function resolveStormParams(storm: SimulateRequest['storm']) {
  const preset = storm.preset_id
    ? HISTORICAL_PRESETS.find((p) => p.id === storm.preset_id)
    : undefined;

  const totalMm = storm.total_mm ?? preset?.total_mm ?? 80;
  const durationH = Math.max(0.25, storm.duration_h ?? preset?.duration_h ?? 2.0);
  const hyetograph: HyetographType = storm.hyetograph ?? preset?.hyetograph ?? 'chicago';
  const cell = storm.cell ?? preset?.hotspot;

  const hyetoPeakMult =
    hyetograph === 'chicago' ? 1.25 : hyetograph === 'front' ? 1.15 : hyetograph === 'back' ? 1.12 : 0.92;

  return { totalMm, durationH, hyetograph, hyetoPeakMult, cell };
}

function buildFloodGrid(
  manifest: AreaManifest,
  storm: SimulateRequest['storm'],
  indexedBuildings: IndexedBuilding[],
  measureMap: Map<string, MeasureType>,
  sewerCapacityEnabled: boolean,
): { grid: DepthGridData; retainedVolumeM3: number; overloadedPipes: number } {
  const [minX, minY, maxX, maxY] = manifest.bbox;
  const dx = (maxX - minX) / GRID_W;
  const dy = (maxY - minY) / GRID_H;
  const cellAreaM2 = dx * dy;

  const { totalMm, durationH, hyetoPeakMult, cell } = resolveStormParams(storm);

  // Sewer conveyance capacity (mm/h equivalent before surcharge)
  const sewerDrainMmPerH = sewerCapacityEnabled ? 22 : 0;
  const meanIntensityMmPerH = totalMm / durationH;
  const peakIntensityMmPerH = meanIntensityMmPerH * hyetoPeakMult;
  // Smooth surcharge runoff depth (mm) ensuring strict monotonicity with totalMm
  const baseExcessMm = Math.max(
    0,
    totalMm * 0.34 + Math.max(0, peakIntensityMmPerH - sewerDrainMmPerH) * durationH * 0.42,
  );

  // Precompute retention sinks per grid cell from applied roof measures (plus slight downslope spread)
  const retentionDepthGrid = new Float32Array(GRID_W * GRID_H);
  let retainedVolumeM3 = 0;

  for (const b of indexedBuildings) {
    const mType = measureMap.get(b.bldg_id);
    if (!mType) continue;
    const def = MEASURE_CATALOG[mType];
    // Cap retained rain by actual storm depth
    const effectiveRetainedM = Math.min(totalMm / 1000, def.retentionMm / 1000);
    const volM3 = b.footprint_area_m2 * effectiveRetainedM;
    retainedVolumeM3 += volM3;

    // Distribute hydraulic relief locally and slightly downslope (southward toward Lake Ontario)
    const radiusCells = 4;
    let kernelSum = 0;
    const weights: { idx: number; w: number }[] = [];
    for (let dr = -2; dr <= radiusCells; dr++) {
      const r = b.row + dr;
      if (r < 0 || r >= GRID_H) continue;
      for (let dc = -radiusCells; dc <= radiusCells; dc++) {
        const c = b.col + dc;
        if (c < 0 || c >= GRID_W) continue;
        // Shift kernel centre slightly south (+dr) to reflect downslope drainage relief
        const dist2 = (dr - 0.8) * (dr - 0.8) + dc * dc;
        const w = Math.exp(-dist2 / 4.2);
        kernelSum += w;
        weights.push({ idx: r * GRID_W + c, w });
      }
    }
    if (kernelSum > 0) {
      const reliefDepthM = (volM3 * 1.45) / cellAreaM2;
      for (const item of weights) {
        retentionDepthGrid[item.idx] += (reliefDepthM * item.w) / kernelSum;
      }
    }
  }

  const values = new Float32Array(GRID_W * GRID_H);
  let sumpReliefRatioSum = 0;

  for (let r = 0; r < GRID_H; r++) {
    const y = maxY - (r + 0.5) * dy;
    const northToSouthSlopeFactor = 0.72 + 0.52 * ((maxY - y) / (maxY - minY));

    for (let c = 0; c < GRID_W; c++) {
      const x = minX + (c + 0.5) * dx;
      const idx = r * GRID_W + c;

      // Topographic depression susceptibility
      let basinFactor = 0.14;
      for (const b of TOPOGRAPHIC_BASINS) {
        const nx = (x - b.x) / b.rx;
        const ny = (y - b.y) / b.ry;
        const g = Math.exp(-(nx * nx + ny * ny));
        basinFactor += b.weight * g;
      }

      // Spatial storm hotspot weighting
      let spatialRainWeight = 1.0;
      if (cell) {
        const distSq =
          (x - cell.centre_xy[0]) * (x - cell.centre_xy[0]) +
          (y - cell.centre_xy[1]) * (y - cell.centre_xy[1]);
        const sigmaSq = cell.radius_m * cell.radius_m * 0.55;
        spatialRainWeight = 0.48 + 0.92 * Math.exp(-distSq / Math.max(1, sigmaSq));
      }

      const rawDepthM =
        (baseExcessMm / 1000) * basinFactor * northToSouthSlopeFactor * spatialRainWeight * 3.35;
      const netDepthM = Math.max(0, rawDepthM - retentionDepthGrid[idx]);
      values[idx] = netDepthM;
      if (rawDepthM > 0.03) {
        sumpReliefRatioSum += Math.min(1, retentionDepthGrid[idx] / rawDepthM);
      }
    }
  }

  const totalPipes = manifest.summary?.sewers?.count ?? 1391;
  const overloadFraction = sewerCapacityEnabled
    ? Math.min(0.68, Math.max(0, (peakIntensityMmPerH - sewerDrainMmPerH) / 75) * 0.55)
    : 0.78;
  const reliefFactor = Math.max(0.55, 1 - (sumpReliefRatioSum / (GRID_W * GRID_H)) * 1.8);
  const overloadedPipes = Math.round(totalPipes * overloadFraction * reliefFactor);

  return {
    grid: { width: GRID_W, height: GRID_H, values },
    retainedVolumeM3: Math.round(retainedVolumeM3),
    overloadedPipes,
  };
}

function classifyDamageBand(depthMaxM: number): DamageBand {
  if (depthMaxM < 0.05) return 'none';
  if (depthMaxM < 0.15) return 'low';
  if (depthMaxM < 0.30) return 'moderate';
  if (depthMaxM < 0.50) return 'high';
  return 'severe';
}

function scoreBuildings(
  indexedBuildings: IndexedBuilding[],
  grid: DepthGridData,
): {
  buildings: BuildingResult[];
  buildingsByTier: Record<TriageTier, number>;
  peopleDisplacedTotal: number;
} {
  const buildingsByTier: Record<TriageTier, number> = {
    Critical: 0,
    High: 0,
    Moderate: 0,
    Low: 0,
  };
  let peopleDisplacedTotal = 0;

  const buildings: BuildingResult[] = indexedBuildings.map((b) => {
    // Sample 3x3 perimeter window around building centroid cell
    let maxD = 0;
    let sumD = 0;
    let count = 0;
    for (let dr = -1; dr <= 1; dr++) {
      const rr = Math.max(0, Math.min(grid.height - 1, b.row + dr));
      for (let dc = -1; dc <= 1; dc++) {
        const cc = Math.max(0, Math.min(grid.width - 1, b.col + dc));
        const d = grid.values[rr * grid.width + cc];
        if (d > maxD) maxD = d;
        sumD += d;
        count++;
      }
    }
    const meanD = count > 0 ? sumD / count : 0;

    // People displacement estimate: residential/mixed GFA proxy triggered above 0.12 m access threshold
    const gfa = b.footprint_area_m2 * Math.max(1, b.storeys_est);
    const occupancyShare =
      b.building_use === 'residential'
        ? 1.0
        : b.building_use === 'mixed_residential_commercial'
          ? 0.55
          : b.building_use === 'unknown'
            ? 0.35
            : 0.08;
    const estResidents = (gfa / 45) * occupancyShare;
    const displacementFraction =
      maxD < 0.12 ? 0 : Math.min(1, (maxD - 0.12) / 0.55);
    const peopleDisplaced = Math.round(estResidents * displacementFraction);
    peopleDisplacedTotal += peopleDisplaced;

    const depthFactor = Math.min(1, maxD / 0.45);
    const useFactor = b.useFactor;
    const displacementFactor = Math.min(1, peopleDisplaced / 40);
    const damageBand = classifyDamageBand(maxD);
    const damageFactor = Math.min(1, (maxD / 0.42) * (0.65 + 0.35 * useFactor));

    // Composite triage score weighted heavily toward flood depth & exposure
    const composite =
      depthFactor < 0.08
        ? depthFactor * 0.5
        : 0.48 * depthFactor + 0.18 * useFactor + 0.18 * displacementFactor + 0.16 * damageFactor;

    let triageTier: TriageTier = 'Low';
    if (maxD >= 0.35 || composite >= 0.56) {
      triageTier = 'Critical';
    } else if (maxD >= 0.20 || composite >= 0.38) {
      triageTier = 'High';
    } else if (maxD >= 0.08 || composite >= 0.20) {
      triageTier = 'Moderate';
    }

    buildingsByTier[triageTier] += 1;

    return {
      bldg_id: b.bldg_id,
      depth_max_m: Number(maxD.toFixed(3)),
      depth_mean_m: Number(meanD.toFixed(3)),
      building_use: b.building_use,
      people_displaced_est: peopleDisplaced,
      damage_band: damageBand,
      triage_tier: triageTier,
      factors: {
        depth: Number(depthFactor.toFixed(2)),
        use: Number(useFactor.toFixed(2)),
        displacement: Number(displacementFactor.toFixed(2)),
        damage: Number(damageFactor.toFixed(2)),
      },
      eligible_measures: b.eligible_measures,
    };
  });

  return { buildings, buildingsByTier, peopleDisplacedTotal };
}

function computeFloodedAreaM2(grid: DepthGridData, manifest: AreaManifest): number {
  const [minX, minY, maxX, maxY] = manifest.bbox;
  const cellAreaM2 = ((maxX - minX) / grid.width) * ((maxY - minY) / grid.height);
  let floodedCells = 0;
  for (let i = 0; i < grid.values.length; i++) {
    if (grid.values[i] >= 0.05) floodedCells++;
  }
  return Math.round(floodedCells * cellAreaM2);
}

export function runLocalSurrogate(
  request: SimulateRequest,
  manifest: AreaManifest,
  features: BuildingGeoJsonFeature[],
): SimulationBundleResult {
  const t0 = performance.now();
  const indexed = indexBuildings(features, manifest);
  const sewerEnabled = request.options?.sewer_capacity ?? true;

  // 1. Always run baseline (no measures) for exact Before/After comparison
  const emptyMeasures = new Map<string, MeasureType>();
  const baseSim = buildFloodGrid(manifest, request.storm, indexed, emptyMeasures, sewerEnabled);
  const baseScored = scoreBuildings(indexed, baseSim.grid);
  const baseFloodedM2 = computeFloodedAreaM2(baseSim.grid, manifest);

  const runIdBase = new Date().toISOString();

  const baselineResponse: SimulateResponse = {
    run_id: `${runIdBase}-baseline`,
    area: request.area,
    grid: {
      crs: 'EPSG:2952',
      cell_size_m: manifest.cell_size_m,
      bbox: manifest.bbox,
      max_depth_url: 'local://baseline/max_depth',
      delta_depth_url: null,
    },
    buildings: baseScored.buildings,
    kpis: {
      flooded_area_m2: baseFloodedM2,
      buildings_by_tier: baseScored.buildingsByTier,
      people_displaced_est: baseScored.peopleDisplacedTotal,
      runoff_retained_m3: 0,
      sewer_overloaded_pipes: baseSim.overloadedPipes,
      delta_vs_baseline: null,
    },
  };

  const selectedList: SelectedMeasure[] = request.measures ?? [];
  if (selectedList.length === 0) {
    return {
      baselineResponse,
      currentResponse: baselineResponse,
      baselineGrid: baseSim.grid,
      currentGrid: baseSim.grid,
      deltaGrid: null,
      engineMode: 'local-surrogate',
      runtimeMs: Math.round(performance.now() - t0),
    };
  }

  // 2. Run scenario with measures
  const measureMap = new Map<string, MeasureType>();
  for (const m of selectedList) {
    measureMap.set(m.bldg_id, m.type);
  }
  const curSim = buildFloodGrid(manifest, request.storm, indexed, measureMap, sewerEnabled);
  const curScored = scoreBuildings(indexed, curSim.grid);
  const curFloodedM2 = computeFloodedAreaM2(curSim.grid, manifest);

  const deltaValues = new Float32Array(baseSim.grid.values.length);
  for (let i = 0; i < deltaValues.length; i++) {
    deltaValues[i] = curSim.grid.values[i] - baseSim.grid.values[i];
  }
  const deltaGrid: DepthGridData = {
    width: curSim.grid.width,
    height: curSim.grid.height,
    values: deltaValues,
  };

  const baseHighCrit =
    baseScored.buildingsByTier.Critical + baseScored.buildingsByTier.High;
  const curHighCrit =
    curScored.buildingsByTier.Critical + curScored.buildingsByTier.High;

  const currentResponse: SimulateResponse = {
    run_id: `${runIdBase}-measures`,
    area: request.area,
    grid: {
      crs: 'EPSG:2952',
      cell_size_m: manifest.cell_size_m,
      bbox: manifest.bbox,
      max_depth_url: 'local://measures/max_depth',
      delta_depth_url: 'local://measures/delta_depth',
    },
    buildings: curScored.buildings,
    kpis: {
      flooded_area_m2: curFloodedM2,
      buildings_by_tier: curScored.buildingsByTier,
      people_displaced_est: curScored.peopleDisplacedTotal,
      runoff_retained_m3: curSim.retainedVolumeM3,
      sewer_overloaded_pipes: curSim.overloadedPipes,
      delta_vs_baseline: {
        flooded_area_m2: curFloodedM2 - baseFloodedM2,
        buildings_high_or_critical: curHighCrit - baseHighCrit,
        people_displaced_est:
          curScored.peopleDisplacedTotal - baseScored.peopleDisplacedTotal,
        sewer_overloaded_pipes: curSim.overloadedPipes - baseSim.overloadedPipes,
      },
    },
  };

  return {
    baselineResponse,
    currentResponse,
    baselineGrid: baseSim.grid,
    currentGrid: curSim.grid,
    deltaGrid,
    engineMode: 'local-surrogate',
    runtimeMs: Math.round(performance.now() - t0),
  };
}
