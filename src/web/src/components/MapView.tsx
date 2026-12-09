import { useEffect, useMemo, useRef } from 'react';
import maplibregl from 'maplibre-gl';
import type {
  AreaManifest,
  BuildingGeoJsonCollection,
  BuildingResult,
  DepthGridData,
  DrainageAreaGeoJsonCollection,
  DrainageAreaProfile,
  DrainageColorMode,
  MeasureType,
  PipeResult,
  SewerGeoJsonCollection,
  StormCellConfig,
  StreetGeoJsonCollection,
  TraceResponse,
  ViewMode,
} from '../types/contract';
import {
  buildHotspotCircleGeoJson,
  createWaveTileCanvas,
  lonLatToEpsg2952,
  renderGridToCanvas,
} from '../utils/depthOverlay';

interface MapViewProps {
  manifest: AreaManifest;
  buildingsGeoJson: BuildingGeoJsonCollection;
  streetsGeoJson: StreetGeoJsonCollection | null;
  sewersGeoJson: SewerGeoJsonCollection | null;
  activeBuildingResults: Map<string, BuildingResult>;
  activePipeResults: Map<string, PipeResult>;
  baselineGrid: DepthGridData | null;
  currentGrid: DepthGridData | null;
  deltaGrid: DepthGridData | null;
  viewMode: ViewMode;
  showSewerOverlay: boolean;
  weatherFxEnabled: boolean;
  stagedMeasures: Record<string, MeasureType>;
  stagedStreetCorridors: Record<string, boolean>;
  stagedPipeTanks: Record<string, boolean>;
  stagedPipeReliefs: Record<string, boolean>;
  selectedBldgId: string | null;
  selectedStreetId: string | null;
  selectedPipeId: string | null;
  placingHotspot: boolean;
  syntheticHotspot: StormCellConfig | null;
  onSelectBuilding: (bldgId: string | null) => void;
  onSelectStreet: (streetId: string | null) => void;
  onSelectPipe: (pipeId: string | null) => void;
  onPlaceHotspot: (centreXY: [number, number]) => void;
  /** GRO-4: the GPU data centre site (null when the mode is off) and its steam strength 0..1 */
  gpuSite?: { lonLat: [number, number]; roofHeightM: number; label: string } | null;
  steamIntensity?: number;
  /** GRO-8: draw the basemap from the local Area 1 layers instead of OpenStreetMap (no Internet use) */
  offlineBasemap?: boolean;
  /** GRO-14: 282 drainage areas layer, source profiles, and /trace overlay */
  showDrainageAreas?: boolean;
  drainageColorMode?: DrainageColorMode;
  drainageGeoJson?: DrainageAreaGeoJsonCollection | null;
  drainageProfileMap?: Map<string, DrainageAreaProfile>;
  selectedAreaId?: string | null;
  traceResult?: TraceResponse | null;
  onSelectArea?: (areaId: string | null) => void;
  cameraRequest?: { kind: 'top3' | 'bundle'; nonce: number } | null;
}

const EMPTY_FC: GeoJSON.FeatureCollection = {
  type: 'FeatureCollection',
  features: [],
};

const DRAINAGE_SOURCE_COLOR_EXPR: maplibregl.ExpressionSpecification = [
  'match',
  ['get', 'leading_source_design'],
  'roofs',
  '#38bdf8',
  'other paved',
  '#f59e0b',
  'roads',
  '#a855f7',
  'unpaved',
  '#22c55e',
  '#475569',
];

const DRAINAGE_RISK_COLOR_EXPR: maplibregl.ExpressionSpecification = [
  'case',
  ['==', ['get', 'has_risk_score'], true],
  [
    'interpolate',
    ['linear'],
    ['get', 'risk_score'],
    0,
    '#1e3a5f',
    0.35,
    '#0284c7',
    0.6,
    '#eab308',
    0.8,
    '#f97316',
    1.0,
    '#ef4444',
  ],
  '#334155',
];

function computeFeatureLonLatBounds(
  geometry: DrainageAreaGeoJsonCollection['features'][number]['geometry'],
): [[number, number], [number, number]] | null {
  let minLon = Infinity;
  let minLat = Infinity;
  let maxLon = -Infinity;
  let maxLat = -Infinity;

  const visitRing = (ring: number[][]) => {
    for (const pt of ring) {
      if (pt[0] < minLon) minLon = pt[0];
      if (pt[0] > maxLon) maxLon = pt[0];
      if (pt[1] < minLat) minLat = pt[1];
      if (pt[1] > maxLat) maxLat = pt[1];
    }
  };

  if (geometry.type === 'Polygon') {
    for (const ring of geometry.coordinates as number[][][]) visitRing(ring);
  } else {
    for (const poly of geometry.coordinates as number[][][][]) {
      for (const ring of poly) visitRing(ring);
    }
  }

  if (!Number.isFinite(minLon)) return null;
  return [
    [minLon, minLat],
    [maxLon, maxLat],
  ];
}

const PIPE_STATUS_COLOR_EXPR: maplibregl.ExpressionSpecification = [
  'match',
  ['get', 'pipe_status'],
  'surcharged',
  '#ef4444',
  'inlets_full',
  '#f97316',
  'high',
  '#eab308',
  'ok',
  '#22c55e',
  '#64748b',
];

export function MapView({
  manifest,
  buildingsGeoJson,
  streetsGeoJson,
  sewersGeoJson,
  activeBuildingResults,
  activePipeResults,
  baselineGrid,
  currentGrid,
  deltaGrid,
  viewMode,
  showSewerOverlay,
  weatherFxEnabled,
  stagedMeasures,
  stagedStreetCorridors,
  stagedPipeTanks,
  stagedPipeReliefs,
  selectedBldgId,
  selectedStreetId,
  selectedPipeId,
  placingHotspot,
  syntheticHotspot,
  onSelectBuilding,
  onSelectStreet,
  onSelectPipe,
  onPlaceHotspot,
  gpuSite = null,
  steamIntensity = 0,
  offlineBasemap = false,
  showDrainageAreas = false,
  drainageColorMode = 'leading_source',
  drainageGeoJson = null,
  drainageProfileMap,
  selectedAreaId = null,
  traceResult = null,
  onSelectArea,
  cameraRequest = null,
}: MapViewProps) {
  const offlineRef = useRef(offlineBasemap);
  offlineRef.current = offlineBasemap;
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const loadedRef = useRef(false);

  // Offscreen canvas for MapLibre `canvas` flood depth source + animated water waves
  // Fixed dimensions must be set once before map.addSource; resizing later breaks MapLibre's texture.
  const floodCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const baseFloodCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const waveTileRef = useRef<HTMLCanvasElement | null>(null);
  if (!floodCanvasRef.current && typeof document !== 'undefined') {
    const demShape = manifest.summary?.dem?.shape;
    const c = document.createElement('canvas');
    c.width = demShape?.[1] ?? 453;
    c.height = demShape?.[0] ?? 291;
    floodCanvasRef.current = c;
  }
  if (!waveTileRef.current && typeof document !== 'undefined') {
    waveTileRef.current = createWaveTileCanvas();
  }

  const placingHotspotRef = useRef(placingHotspot);
  placingHotspotRef.current = placingHotspot;
  const weatherFxRef = useRef(weatherFxEnabled);
  weatherFxRef.current = weatherFxEnabled;
  const viewModeRef = useRef(viewMode);
  viewModeRef.current = viewMode;
  const showSewerOverlayRef = useRef(showSewerOverlay);
  showSewerOverlayRef.current = showSewerOverlay;
  const showDrainageAreasRef = useRef(showDrainageAreas);
  showDrainageAreasRef.current = showDrainageAreas;
  const drainageColorModeRef = useRef(drainageColorMode);
  drainageColorModeRef.current = drainageColorMode;
  const onSelectBuildingRef = useRef(onSelectBuilding);
  onSelectBuildingRef.current = onSelectBuilding;
  const onSelectStreetRef = useRef(onSelectStreet);
  onSelectStreetRef.current = onSelectStreet;
  const onSelectPipeRef = useRef(onSelectPipe);
  onSelectPipeRef.current = onSelectPipe;
  const onSelectAreaRef = useRef(onSelectArea);
  onSelectAreaRef.current = onSelectArea;
  const onPlaceHotspotRef = useRef(onPlaceHotspot);
  onPlaceHotspotRef.current = onPlaceHotspot;
  const manifestRef = useRef(manifest);
  manifestRef.current = manifest;

  // Enrich GeoJSON features with current triage tier & measure flags
  const enrichedBuildingsGeoJson = useMemo(() => {
    return {
      type: 'FeatureCollection' as const,
      features: buildingsGeoJson.features.map((f) => {
        const bId = f.properties.bldg_id;
        const res = activeBuildingResults.get(bId);
        return {
          ...f,
          properties: {
            ...f.properties,
            triage_tier: res?.triage_tier ?? 'Low',
            depth_max_m: res?.depth_max_m ?? 0,
            has_measure: Boolean(stagedMeasures[bId]),
          },
        };
      }),
    };
  }, [buildingsGeoJson, activeBuildingResults, stagedMeasures]);

  const enrichedStreetsGeoJson = useMemo(() => {
    if (!streetsGeoJson) return EMPTY_FC;
    return {
      type: 'FeatureCollection' as const,
      features: streetsGeoJson.features.map((f) => {
        const sid = String(f.properties.street_id);
        return {
          ...f,
          properties: {
            ...f.properties,
            street_id_str: sid,
            has_corridor: Boolean(stagedStreetCorridors[sid]),
          },
        };
      }),
    };
  }, [streetsGeoJson, stagedStreetCorridors]);

  const enrichedSewersGeoJson = useMemo(() => {
    if (!sewersGeoJson) return EMPTY_FC;
    return {
      type: 'FeatureCollection' as const,
      features: sewersGeoJson.features.map((f) => {
        const pid = f.properties.pipe_id;
        const res = activePipeResults.get(pid);
        return {
          ...f,
          properties: {
            ...f.properties,
            pipe_status: res?.status ?? 'not_modelled',
            combined_sewer: res?.combined_sewer ?? f.properties.flow_type === 'Combined',
            has_tank: Boolean(stagedPipeTanks[pid]),
            has_relief: Boolean(stagedPipeReliefs[pid]),
          },
        };
      }),
    };
  }, [sewersGeoJson, activePipeResults, stagedPipeTanks, stagedPipeReliefs]);

  // Build static base flood canvas when active grid or viewMode changes
  const activeGridInfo = useMemo<{ grid: DepthGridData | null; mode: 'depth' | 'delta' }>(() => {
    if (viewMode === 'delta' && deltaGrid) {
      return { grid: deltaGrid, mode: 'delta' };
    }
    if (viewMode === 'with_measures' && currentGrid) {
      return { grid: currentGrid, mode: 'depth' };
    }
    if (baselineGrid) {
      return { grid: baselineGrid, mode: 'depth' };
    }
    return { grid: null, mode: 'depth' };
  }, [viewMode, baselineGrid, currentGrid, deltaGrid]);

  const baseFloodCanvas = useMemo(() => {
    if (!activeGridInfo.grid) return null;
    return renderGridToCanvas(activeGridInfo.grid, activeGridInfo.mode);
  }, [activeGridInfo]);

  const hotspotGeoJson = useMemo(() => {
    if (!syntheticHotspot) return EMPTY_FC;
    return buildHotspotCircleGeoJson(
      syntheticHotspot.centre_xy,
      syntheticHotspot.radius_m,
      manifest,
    );
  }, [syntheticHotspot, manifest]);

  const enrichedDrainageGeoJson = useMemo(() => {
    if (!drainageGeoJson) return EMPTY_FC;
    return {
      type: 'FeatureCollection' as const,
      features: drainageGeoJson.features.map((f) => {
        const aid = f.properties.area_id;
        const prof = drainageProfileMap?.get(aid);
        return {
          ...f,
          properties: {
            ...f.properties,
            leading_source_design: prof?.leading_source_design ?? 'none',
            type_design: prof?.type_design ?? 'no overload',
            risk_score: prof?.risk_score ?? -1,
            has_risk_score: prof?.risk_score != null,
            risk_rank: prof?.risk_rank ?? null,
            exposed_design: prof?.exposed_design ?? 0,
          },
        };
      }),
    };
  }, [drainageGeoJson, drainageProfileMap]);

  const tracePipesGeoJson = useMemo<GeoJSON.FeatureCollection>(() => {
    if (!traceResult?.overloaded_pipes?.length) return EMPTY_FC;
    return {
      type: 'FeatureCollection',
      features: traceResult.overloaded_pipes.map((p) => ({
        type: 'Feature',
        properties: {
          pipe_id: p.pipe_id,
          severity: p.severity,
          load_ratio: p.load_ratio,
          exposed_buildings: p.exposed_buildings,
        },
        geometry: {
          type: 'LineString',
          coordinates: p.line_lonlat,
        },
      })),
    };
  }, [traceResult]);

  const traceExposedBuildingsGeoJson = useMemo<GeoJSON.FeatureCollection>(() => {
    if (!traceResult?.exposed_buildings?.length) return EMPTY_FC;
    return {
      type: 'FeatureCollection',
      features: traceResult.exposed_buildings.map((b) => ({
        type: 'Feature',
        properties: {
          severity: b.severity,
          roof_m2: b.roof_m2,
          pipe_id: b.pipe_id,
        },
        geometry: {
          type: 'Point',
          coordinates: b.lonlat,
        },
      })),
    };
  }, [traceResult]);

  const traceTopRoofsGeoJson = useMemo<GeoJSON.FeatureCollection>(() => {
    if (!traceResult?.top_roofs?.length) return EMPTY_FC;
    return {
      type: 'FeatureCollection',
      features: traceResult.top_roofs.map((r) => ({
        type: 'Feature',
        properties: {
          rank: r.rank,
          roof_m2: r.roof_m2,
          attributed_exposed_buildings: r.attributed_exposed_buildings,
          pipe_id: r.pipe_id,
        },
        geometry: {
          type: 'Point',
          coordinates: r.lonlat,
        },
      })),
    };
  }, [traceResult]);

  const latestBuildingsRef = useRef(enrichedBuildingsGeoJson);
  latestBuildingsRef.current = enrichedBuildingsGeoJson;
  const latestStreetsRef = useRef(enrichedStreetsGeoJson);
  latestStreetsRef.current = enrichedStreetsGeoJson;
  const latestSewersRef = useRef(enrichedSewersGeoJson);
  latestSewersRef.current = enrichedSewersGeoJson;
  const latestDrainageRef = useRef(enrichedDrainageGeoJson);
  latestDrainageRef.current = enrichedDrainageGeoJson;
  const latestTracePipesRef = useRef(tracePipesGeoJson);
  latestTracePipesRef.current = tracePipesGeoJson;
  const latestTraceBuildingsRef = useRef(traceExposedBuildingsGeoJson);
  latestTraceBuildingsRef.current = traceExposedBuildingsGeoJson;
  const latestTraceRoofsRef = useRef(traceTopRoofsGeoJson);
  latestTraceRoofsRef.current = traceTopRoofsGeoJson;
  baseFloodCanvasRef.current = baseFloodCanvas;
  const latestHotspotRef = useRef(hotspotGeoJson);
  latestHotspotRef.current = hotspotGeoJson;
  const latestSelectedIdRef = useRef(selectedBldgId);
  latestSelectedIdRef.current = selectedBldgId;
  const latestSelectedStreetIdRef = useRef(selectedStreetId);
  latestSelectedStreetIdRef.current = selectedStreetId;
  const latestSelectedPipeIdRef = useRef(selectedPipeId);
  latestSelectedPipeIdRef.current = selectedPipeId;
  const latestSelectedAreaIdRef = useRef(selectedAreaId);
  latestSelectedAreaIdRef.current = selectedAreaId;

  // Initialize MapLibre once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const [minLon, minLat, maxLon, maxLat] = manifest.lonlat_bbox;
    const centerLon = (minLon + maxLon) / 2;
    const centerLat = (minLat + maxLat) / 2;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: {
        version: 8,
        sources: {
          'osm-basemap': {
            type: 'raster',
            tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
            tileSize: 256,
            attribution: '&copy; OpenStreetMap contributors',
          },
        },
        layers: [
          {
            id: 'background',
            type: 'background',
            paint: { 'background-color': '#0b1220' },
          },
          {
            id: 'osm-dark-layer',
            type: 'raster',
            source: 'osm-basemap',
            // hidden layers fetch no tiles: in blackout mode nothing goes to tile.openstreetmap.org
            layout: { visibility: offlineRef.current ? 'none' : 'visible' },
            paint: {
              'raster-saturation': -0.92,
              'raster-brightness-min': 0.02,
              'raster-brightness-max': 0.28,
              'raster-contrast': 0.22,
              'raster-opacity': 0.9,
            },
          },
        ],
      },
      center: [centerLon, centerLat],
      zoom: 14.65,
      pitch: 52,
      bearing: -18,
      antialias: true,
    });

    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'bottom-right');

    map.on('load', () => {
      // 0. Offline basemap from the local bundle (GRO-8): parks, streets, sewers
      const localVis = offlineRef.current ? 'visible' : 'none';
      const initialArea = manifestRef.current.area;
      map.addSource('local-parks', { type: 'geojson', data: `/data/${initialArea}/web/parks_4326.geojson` });
      map.addSource('local-streets', { type: 'geojson', data: `/data/${initialArea}/web/streets_4326.geojson` });
      map.addSource('local-sewers', { type: 'geojson', data: `/data/${initialArea}/web/sewers_4326.geojson` });
      map.addLayer({
        id: 'local-parks-fill',
        type: 'fill',
        source: 'local-parks',
        layout: { visibility: localVis },
        paint: { 'fill-color': '#14532d', 'fill-opacity': 0.55 },
      });
      map.addLayer({
        id: 'local-streets-line',
        type: 'line',
        source: 'local-streets',
        layout: { visibility: localVis, 'line-cap': 'round', 'line-join': 'round' },
        paint: {
          'line-color': '#64748b',
          'line-width': ['interpolate', ['linear'], ['zoom'], 13, 0.8, 17, 4],
        },
      });
      map.addLayer({
        id: 'local-sewers-line',
        type: 'line',
        source: 'local-sewers',
        layout: { visibility: localVis },
        paint: { 'line-color': '#0e7490', 'line-width': 0.8, 'line-dasharray': [2, 2], 'line-opacity': 0.7 },
      });

      // 0b. City-wide 282 Drainage Areas Layer (GRO-14)
      const drainageVis = showDrainageAreasRef.current ? 'visible' : 'none';
      map.addSource('drainage-areas-source', {
        type: 'geojson',
        data: latestDrainageRef.current as GeoJSON.FeatureCollection,
      });

      map.addLayer({
        id: 'drainage-areas-fill',
        type: 'fill',
        source: 'drainage-areas-source',
        layout: { visibility: drainageVis },
        paint: {
          'fill-color':
            drainageColorModeRef.current === 'risk_score'
              ? DRAINAGE_RISK_COLOR_EXPR
              : DRAINAGE_SOURCE_COLOR_EXPR,
          'fill-opacity': 0.52,
        },
      });

      map.addLayer({
        id: 'drainage-areas-outline',
        type: 'line',
        source: 'drainage-areas-source',
        layout: { visibility: drainageVis },
        paint: {
          'line-color': '#94a3b8',
          'line-width': 1,
          'line-opacity': 0.65,
        },
      });

      map.addLayer({
        id: 'drainage-areas-selected-outline',
        type: 'line',
        source: 'drainage-areas-source',
        filter: ['==', ['get', 'area_id'], latestSelectedAreaIdRef.current ?? '__none__'],
        layout: { visibility: drainageVis },
        paint: {
          'line-color': '#f8fafc',
          'line-width': 3.2,
        },
      });

      // 1. Flood depth canvas overlay draped over Area 1 bbox (supports animated water waves)
      if (baseFloodCanvasRef.current && floodCanvasRef.current) {
        const fctx = floodCanvasRef.current.getContext('2d');
        fctx?.clearRect(0, 0, floodCanvasRef.current.width, floodCanvasRef.current.height);
        fctx?.drawImage(
          baseFloodCanvasRef.current,
          0,
          0,
          floodCanvasRef.current.width,
          floodCanvasRef.current.height,
        );
      }
      map.addSource('flood-depth-source', {
        type: 'canvas',
        canvas: floodCanvasRef.current!,
        animate: true,
        coordinates: [
          [minLon, maxLat],
          [maxLon, maxLat],
          [maxLon, minLat],
          [minLon, minLat],
        ],
      });

      map.addLayer({
        id: 'flood-depth-layer',
        type: 'raster',
        source: 'flood-depth-source',
        paint: {
          'raster-opacity': 0.8,
          'raster-fade-duration': 0,
        },
      });

      // 2. Street corridors for Green Infiltration Corridors
      map.addSource('streets-source', {
        type: 'geojson',
        data: latestStreetsRef.current as GeoJSON.FeatureCollection,
      });

      map.addLayer({
        id: 'streets-base',
        type: 'line',
        source: 'streets-source',
        paint: {
          'line-color': '#64748b',
          'line-width': 2,
          'line-opacity': 0.28,
        },
      });

      map.addLayer({
        id: 'streets-hit',
        type: 'line',
        source: 'streets-source',
        paint: {
          'line-color': '#ffffff',
          'line-width': 14,
          'line-opacity': 0.01,
        },
      });

      map.addLayer({
        id: 'streets-corridor',
        type: 'line',
        source: 'streets-source',
        filter: ['==', ['get', 'has_corridor'], true],
        paint: {
          'line-color': '#10b981',
          'line-width': 5.5,
          'line-opacity': 0.92,
        },
      });

      map.addLayer({
        id: 'streets-selected',
        type: 'line',
        source: 'streets-source',
        filter: [
          '==',
          ['get', 'street_id_str'],
          latestSelectedStreetIdRef.current ?? '__none__',
        ],
        paint: {
          'line-color': '#fcd34d',
          'line-width': 4.5,
        },
      });

      // 3. 3D Extruded buildings coloured by triage tier
      map.addSource('buildings-source', {
        type: 'geojson',
        data: latestBuildingsRef.current as unknown as GeoJSON.FeatureCollection,
      });

      map.addLayer({
        id: 'buildings-3d',
        type: 'fill-extrusion',
        source: 'buildings-source',
        paint: {
          'fill-extrusion-color': [
            'match',
            ['get', 'triage_tier'],
            'Critical',
            '#ef4444',
            'High',
            '#f97316',
            'Moderate',
            '#eab308',
            '#475569',
          ],
          'fill-extrusion-height': ['max', 3, ['coalesce', ['get', 'height_avg_m'], 6]],
          'fill-extrusion-base': ['coalesce', ['get', 'base_above_ground_m'], 0],
          'fill-extrusion-opacity': 0.88,
        },
      });

      map.addLayer({
        id: 'buildings-measured-outline',
        type: 'line',
        source: 'buildings-source',
        filter: ['==', ['get', 'has_measure'], true],
        paint: {
          'line-color': '#10b981',
          'line-width': 2.5,
        },
      });

      map.addLayer({
        id: 'buildings-green-roof-outline',
        type: 'line',
        source: 'buildings-source',
        filter: ['==', ['get', 'existing_green_roof'], true],
        paint: {
          'line-color': '#2dd4bf',
          'line-width': 1.5,
          'line-dasharray': [2, 1],
        },
      });

      map.addLayer({
        id: 'buildings-selected-outline',
        type: 'line',
        source: 'buildings-source',
        filter: ['==', ['get', 'bldg_id'], latestSelectedIdRef.current ?? '__none__'],
        paint: {
          'line-color': '#38bdf8',
          'line-width': 3.5,
        },
      });

      // 4. Sewer Network / Surcharge Overlay
      map.addSource('sewers-source', {
        type: 'geojson',
        data: latestSewersRef.current as GeoJSON.FeatureCollection,
      });

      const sewerVis = showSewerOverlayRef.current ? 'visible' : 'none';

      map.addLayer({
        id: 'sewers-tank-halo',
        type: 'line',
        source: 'sewers-source',
        filter: ['==', ['get', 'has_tank'], true],
        layout: { visibility: sewerVis },
        paint: {
          'line-color': '#a855f7',
          'line-width': 10,
          'line-opacity': 0.65,
        },
      });

      map.addLayer({
        id: 'sewers-relief-halo',
        type: 'line',
        source: 'sewers-source',
        filter: ['==', ['get', 'has_relief'], true],
        layout: { visibility: sewerVis },
        paint: {
          'line-color': '#38bdf8',
          'line-width': 7.5,
          'line-opacity': 0.72,
        },
      });

      map.addLayer({
        id: 'sewers-combined-lines',
        type: 'line',
        source: 'sewers-source',
        filter: ['==', ['get', 'combined_sewer'], true],
        layout: { visibility: sewerVis },
        paint: {
          'line-color': PIPE_STATUS_COLOR_EXPR,
          'line-width': 3.4,
          'line-opacity': 0.92,
        },
      });

      map.addLayer({
        id: 'sewers-separate-lines',
        type: 'line',
        source: 'sewers-source',
        filter: ['!=', ['get', 'combined_sewer'], true],
        layout: { visibility: sewerVis },
        paint: {
          'line-color': PIPE_STATUS_COLOR_EXPR,
          'line-width': 2.4,
          'line-dasharray': [2.2, 1.5],
          'line-opacity': 0.85,
        },
      });

      map.addLayer({
        id: 'sewers-selected',
        type: 'line',
        source: 'sewers-source',
        filter: ['==', ['get', 'pipe_id'], latestSelectedPipeIdRef.current ?? '__none__'],
        layout: { visibility: sewerVis },
        paint: {
          'line-color': '#ffffff',
          'line-width': 5.5,
        },
      });

      map.addLayer({
        id: 'sewers-hit',
        type: 'line',
        source: 'sewers-source',
        layout: { visibility: sewerVis },
        paint: {
          'line-color': '#ffffff',
          'line-width': 14,
          'line-opacity': 0.01,
        },
      });

      // 5. Synthetic storm hotspot overlay
      map.addSource('storm-hotspot-source', {
        type: 'geojson',
        data: latestHotspotRef.current,
      });

      map.addLayer({
        id: 'storm-hotspot-fill',
        type: 'fill',
        source: 'storm-hotspot-source',
        filter: ['==', ['get', 'kind'], 'ring'],
        paint: {
          'fill-color': '#f59e0b',
          'fill-opacity': 0.1,
        },
      });

      map.addLayer({
        id: 'storm-hotspot-ring',
        type: 'line',
        source: 'storm-hotspot-source',
        filter: ['==', ['get', 'kind'], 'ring'],
        paint: {
          'line-color': '#fbbf24',
          'line-width': 2,
          'line-dasharray': [3, 2],
        },
      });

      map.addLayer({
        id: 'storm-hotspot-centre',
        type: 'circle',
        source: 'storm-hotspot-source',
        filter: ['==', ['get', 'kind'], 'centre'],
        paint: {
          'circle-radius': 7,
          'circle-color': '#fbbf24',
          'circle-stroke-color': '#0f172a',
          'circle-stroke-width': 2,
        },
      });

      // 6. Contribution Tracing Overlays (GRO-14)
      map.addSource('trace-pipes-source', {
        type: 'geojson',
        data: latestTracePipesRef.current,
      });
      map.addLayer({
        id: 'trace-overloaded-pipes',
        type: 'line',
        source: 'trace-pipes-source',
        layout: { visibility: drainageVis, 'line-cap': 'round' },
        paint: {
          'line-color': [
            'interpolate',
            ['linear'],
            ['get', 'severity'],
            0,
            '#fb923c',
            0.5,
            '#f97316',
            1,
            '#ef4444',
          ],
          'line-width': ['interpolate', ['linear'], ['zoom'], 10, 2.2, 14, 4.2],
          'line-opacity': 0.92,
        },
      });

      map.addSource('trace-buildings-source', {
        type: 'geojson',
        data: latestTraceBuildingsRef.current,
      });
      map.addLayer({
        id: 'trace-exposed-buildings',
        type: 'circle',
        source: 'trace-buildings-source',
        layout: { visibility: drainageVis },
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 2.5, 14, 4.8],
          'circle-color': '#fbbf24',
          'circle-opacity': 0.82,
          'circle-stroke-color': '#78350f',
          'circle-stroke-width': 0.8,
        },
      });

      map.addSource('trace-roofs-source', {
        type: 'geojson',
        data: latestTraceRoofsRef.current,
      });
      map.addLayer({
        id: 'trace-top-roofs',
        type: 'circle',
        source: 'trace-roofs-source',
        layout: { visibility: drainageVis },
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 5.5, 14, 8.5],
          'circle-color': '#22d3ee',
          'circle-stroke-color': '#0f172a',
          'circle-stroke-width': 2,
          'circle-opacity': 0.95,
        },
      });

      loadedRef.current = true;
    });

    map.on('mousemove', (e) => {
      if (placingHotspotRef.current) {
        map.getCanvas().style.cursor = 'crosshair';
        return;
      }
      const queryLayers = showSewerOverlayRef.current
        ? ['sewers-hit', 'buildings-3d', 'streets-hit']
        : ['buildings-3d', 'streets-hit'];
      if (showDrainageAreasRef.current) {
        queryLayers.push('drainage-areas-fill');
      }
      const hits = map.queryRenderedFeatures(e.point, { layers: queryLayers });
      map.getCanvas().style.cursor = hits.length > 0 ? 'pointer' : '';
    });

    map.on('click', (e) => {
      if (placingHotspotRef.current) {
        const xy = lonLatToEpsg2952(e.lngLat.lng, e.lngLat.lat, manifestRef.current);
        onPlaceHotspotRef.current(xy);
        return;
      }
      if (showDrainageAreasRef.current && map.getZoom() < 13.0) {
        const areaHits = map.queryRenderedFeatures(e.point, { layers: ['drainage-areas-fill'] });
        if (areaHits.length > 0) {
          const aid = areaHits[0].properties?.area_id as string | undefined;
          if (aid) {
            onSelectAreaRef.current?.(aid);
            return;
          }
        }
      }
      if (showSewerOverlayRef.current) {
        const sewerHits = map.queryRenderedFeatures(e.point, { layers: ['sewers-hit'] });
        if (sewerHits.length > 0) {
          const pid = sewerHits[0].properties?.pipe_id as string | undefined;
          if (pid) {
            onSelectPipeRef.current(pid);
            return;
          }
        }
      }
      const bldgHits = map.queryRenderedFeatures(e.point, { layers: ['buildings-3d'] });
      if (bldgHits.length > 0) {
        const bId = bldgHits[0].properties?.bldg_id as string | undefined;
        if (bId) {
          onSelectBuildingRef.current(bId);
          return;
        }
      }
      const streetHits = map.queryRenderedFeatures(e.point, { layers: ['streets-hit'] });
      if (streetHits.length > 0) {
        const sId = streetHits[0].properties?.street_id_str as string | undefined;
        if (sId) {
          onSelectStreetRef.current(sId);
          return;
        }
      }
      if (showDrainageAreasRef.current) {
        const areaHits = map.queryRenderedFeatures(e.point, { layers: ['drainage-areas-fill'] });
        if (areaHits.length > 0) {
          const aid = areaHits[0].properties?.area_id as string | undefined;
          if (aid) {
            onSelectAreaRef.current?.(aid);
            return;
          }
        }
      }
      onSelectBuildingRef.current(null);
      onSelectStreetRef.current(null);
      onSelectPipeRef.current(null);
      onSelectAreaRef.current?.(null);
    });

    mapRef.current = map;

    return () => {
      loadedRef.current = false;
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Update buildings source data
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const source = map.getSource('buildings-source') as maplibregl.GeoJSONSource | undefined;
    if (source) {
      source.setData(enrichedBuildingsGeoJson as unknown as GeoJSON.FeatureCollection);
    }
  }, [enrichedBuildingsGeoJson]);

  // Update streets source data
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const source = map.getSource('streets-source') as maplibregl.GeoJSONSource | undefined;
    if (source) {
      source.setData(enrichedStreetsGeoJson as GeoJSON.FeatureCollection);
    }
  }, [enrichedStreetsGeoJson]);

  // Update sewers source data
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const source = map.getSource('sewers-source') as maplibregl.GeoJSONSource | undefined;
    if (source) {
      source.setData(enrichedSewersGeoJson as GeoJSON.FeatureCollection);
    }
  }, [enrichedSewersGeoJson]);

  // Toggle sewer overlay layer visibility
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const vis = showSewerOverlay ? 'visible' : 'none';
    for (const lid of [
      'sewers-tank-halo',
      'sewers-relief-halo',
      'sewers-combined-lines',
      'sewers-separate-lines',
      'sewers-selected',
      'sewers-hit',
    ]) {
      if (map.getLayer(lid)) {
        map.setLayoutProperty(lid, 'visibility', vis);
      }
    }
  }, [showSewerOverlay]);

  // GRO-14: Recreate flood depth canvas & offline basemap URLs when switching area bundles
  const activeBundleRef = useRef(manifest.area);
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    if (activeBundleRef.current === manifest.area) return;
    activeBundleRef.current = manifest.area;

    const demShape = manifest.summary?.dem?.shape;
    const c = document.createElement('canvas');
    c.width = demShape?.[1] ?? 453;
    c.height = demShape?.[0] ?? 291;
    floodCanvasRef.current = c;

    const [minLon, minLat, maxLon, maxLat] = manifest.lonlat_bbox;
    if (map.getLayer('flood-depth-layer')) map.removeLayer('flood-depth-layer');
    if (map.getSource('flood-depth-source')) map.removeSource('flood-depth-source');

    map.addSource('flood-depth-source', {
      type: 'canvas',
      canvas: c,
      animate: true,
      coordinates: [
        [minLon, maxLat],
        [maxLon, maxLat],
        [maxLon, minLat],
        [minLon, minLat],
      ],
    });
    map.addLayer(
      {
        id: 'flood-depth-layer',
        type: 'raster',
        source: 'flood-depth-source',
        paint: {
          'raster-opacity': 0.8,
          'raster-fade-duration': 0,
        },
      },
      'streets-base',
    );

    const parksSrc = map.getSource('local-parks') as maplibregl.GeoJSONSource | undefined;
    parksSrc?.setData(`/data/${manifest.area}/web/parks_4326.geojson`);
    const streetsSrc = map.getSource('local-streets') as maplibregl.GeoJSONSource | undefined;
    streetsSrc?.setData(`/data/${manifest.area}/web/streets_4326.geojson`);
    const sewersSrc = map.getSource('local-sewers') as maplibregl.GeoJSONSource | undefined;
    sewersSrc?.setData(`/data/${manifest.area}/web/sewers_4326.geojson`);
  }, [manifest]);

  // Sync base flood canvas and animate water waves over flooded pixels (~24 fps)
  useEffect(() => {
    const outCanvas = floodCanvasRef.current;
    const baseCanvas = baseFloodCanvas;
    if (!outCanvas) return;

    const ctx = outCanvas.getContext('2d');
    if (!ctx) return;

    const w = outCanvas.width;
    const h = outCanvas.height;

    if (!baseCanvas) {
      ctx.globalCompositeOperation = 'source-over';
      ctx.globalAlpha = 1;
      ctx.clearRect(0, 0, w, h);
      return;
    }

    const drawStatic = () => {
      ctx.globalCompositeOperation = 'source-over';
      ctx.globalAlpha = 1;
      ctx.clearRect(0, 0, w, h);
      ctx.drawImage(baseCanvas, 0, 0, w, h);
    };

    drawStatic();

    if (!weatherFxEnabled || viewMode === 'delta') {
      return;
    }

    const tile = waveTileRef.current;
    const pattern = tile ? ctx.createPattern(tile, 'repeat') : null;
    if (!pattern) return;

    let rafId = 0;
    let lastDraw = 0;

    const tick = (now: number) => {
      if (now - lastDraw >= 42) {
        lastDraw = now;
        const t = now * 0.001;

        ctx.globalCompositeOperation = 'source-over';
        ctx.globalAlpha = 1;
        ctx.clearRect(0, 0, w, h);
        ctx.drawImage(baseCanvas, 0, 0, w, h);

        // Clip animated wave crests strictly to flooded cells
        ctx.globalCompositeOperation = 'source-atop';
        ctx.fillStyle = pattern;

        const ox1 = (t * 16) % 128;
        const oy1 = (t * 9) % 128;
        ctx.save();
        ctx.globalAlpha = 0.42;
        ctx.translate(ox1, oy1);
        ctx.fillRect(-128, -128, w + 256, h + 256);
        ctx.restore();

        const ox2 = (-t * 11) % 128;
        const oy2 = (t * 13) % 128;
        ctx.save();
        ctx.globalAlpha = 0.3;
        ctx.translate(ox2, oy2);
        ctx.fillRect(-128, -128, w + 256, h + 256);
        ctx.restore();

        ctx.globalCompositeOperation = 'source-over';
        ctx.globalAlpha = 1;
      }
      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(rafId);
    };
  }, [baseFloodCanvas, weatherFxEnabled, viewMode, manifest.area]);

  // Update selection outline filters
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    if (map.getLayer('buildings-selected-outline')) {
      map.setFilter('buildings-selected-outline', [
        '==',
        ['get', 'bldg_id'],
        selectedBldgId ?? '__none__',
      ]);
    }
    if (map.getLayer('streets-selected')) {
      map.setFilter('streets-selected', [
        '==',
        ['get', 'street_id_str'],
        selectedStreetId ?? '__none__',
      ]);
    }
    if (map.getLayer('sewers-selected')) {
      map.setFilter('sewers-selected', ['==', ['get', 'pipe_id'], selectedPipeId ?? '__none__']);
    }
  }, [selectedBldgId, selectedStreetId, selectedPipeId]);

  // Update hotspot overlay
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const source = map.getSource('storm-hotspot-source') as maplibregl.GeoJSONSource | undefined;
    if (source) {
      source.setData(hotspotGeoJson);
    }
  }, [hotspotGeoJson]);

  // GRO-14: Update drainage areas GeoJSON, trace GeoJSON, visibility, color mode, and selection
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const source = map.getSource('drainage-areas-source') as maplibregl.GeoJSONSource | undefined;
    if (source) {
      source.setData(enrichedDrainageGeoJson as GeoJSON.FeatureCollection);
    }
  }, [enrichedDrainageGeoJson]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const pipesSrc = map.getSource('trace-pipes-source') as maplibregl.GeoJSONSource | undefined;
    if (pipesSrc) pipesSrc.setData(tracePipesGeoJson);
    const bldgsSrc = map.getSource('trace-buildings-source') as maplibregl.GeoJSONSource | undefined;
    if (bldgsSrc) bldgsSrc.setData(traceExposedBuildingsGeoJson);
    const roofsSrc = map.getSource('trace-roofs-source') as maplibregl.GeoJSONSource | undefined;
    if (roofsSrc) roofsSrc.setData(traceTopRoofsGeoJson);
  }, [tracePipesGeoJson, traceExposedBuildingsGeoJson, traceTopRoofsGeoJson]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const vis = showDrainageAreas ? 'visible' : 'none';
    for (const lid of [
      'drainage-areas-fill',
      'drainage-areas-outline',
      'drainage-areas-selected-outline',
      'trace-overloaded-pipes',
      'trace-exposed-buildings',
      'trace-top-roofs',
    ]) {
      if (map.getLayer(lid)) {
        map.setLayoutProperty(lid, 'visibility', vis);
      }
    }
  }, [showDrainageAreas]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    if (map.getLayer('drainage-areas-fill')) {
      map.setPaintProperty(
        'drainage-areas-fill',
        'fill-color',
        drainageColorMode === 'risk_score' ? DRAINAGE_RISK_COLOR_EXPR : DRAINAGE_SOURCE_COLOR_EXPR,
      );
    }
  }, [drainageColorMode]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    if (map.getLayer('drainage-areas-selected-outline')) {
      map.setFilter('drainage-areas-selected-outline', [
        '==',
        ['get', 'area_id'],
        selectedAreaId ?? '__none__',
      ]);
    }
  }, [selectedAreaId]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !cameraRequest) return;

    const move = () => {
      if (cameraRequest.kind === 'top3') {
        let minLon = Infinity;
        let minLat = Infinity;
        let maxLon = -Infinity;
        let maxLat = -Infinity;
        for (const f of drainageGeoJson?.features ?? []) {
          const b = computeFeatureLonLatBounds(f.geometry);
          if (b) {
            minLon = Math.min(minLon, b[0][0]);
            minLat = Math.min(minLat, b[0][1]);
            maxLon = Math.max(maxLon, b[1][0]);
            maxLat = Math.max(maxLat, b[1][1]);
          }
        }
        const bounds: [[number, number], [number, number]] = Number.isFinite(minLon)
          ? [
              [minLon, minLat],
              [maxLon, maxLat],
            ]
          : [
              [-79.56, 43.62],
              [-79.22, 43.78],
            ];
        map.fitBounds(bounds, {
          padding: { top: 90, bottom: 70, left: 370, right: 60 },
          pitch: 0,
          bearing: 0,
          duration: 950,
        });
        return;
      }
      if (cameraRequest.kind === 'bundle') {
        const [minLon, minLat, maxLon, maxLat] = manifest.lonlat_bbox;
        map.flyTo({
          center: [(minLon + maxLon) / 2, (minLat + maxLat) / 2],
          zoom: 14.2,
          pitch: 50,
          bearing: -18,
          duration: 1000,
        });
      }
    };

    if (loadedRef.current) move();
    else map.once('load', move);
  }, [cameraRequest, drainageGeoJson, manifest]);

  // GRO-8: switch between OpenStreetMap and the local offline basemap
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const vis = (on: boolean) => (on ? 'visible' : 'none');
    if (map.getLayer('osm-dark-layer')) map.setLayoutProperty('osm-dark-layer', 'visibility', vis(!offlineBasemap));
    for (const id of ['local-parks-fill', 'local-streets-line', 'local-sewers-line']) {
      if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', vis(offlineBasemap));
    }
  }, [offlineBasemap]);

  // GRO-4: data centre label and animated 3D steam plume
  const steamRef = useRef(steamIntensity);
  steamRef.current = steamIntensity;
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !gpuSite) return;
    let marker: maplibregl.Marker | null = null;
    let raf = 0;
    let cancelled = false;
    const start = () => {
      if (cancelled) return;
      const el = document.createElement('div');
      el.className = 'gpu-map-label';
      el.dataset.testid = 'gpu-map-label';
      el.textContent = gpuSite.label;
      marker = new maplibregl.Marker({ element: el, anchor: 'bottom', offset: [0, -28] })
        .setLngLat(gpuSite.lonLat)
        .addTo(map);
      if (!map.getSource('gpu-steam-source')) {
        map.addSource('gpu-steam-source', { type: 'geojson', data: EMPTY_FC });
        map.addLayer({
          id: 'gpu-steam-3d',
          type: 'fill-extrusion',
          source: 'gpu-steam-source',
          paint: {
            'fill-extrusion-color': ['get', 'color'],
            'fill-extrusion-base': ['get', 'base'],
            'fill-extrusion-height': ['get', 'top'],
            'fill-extrusion-opacity': 0.78,
          },
        });
      }
      const [lon0, lat0] = gpuSite.lonLat;
      const kx = 1 / (111320 * Math.cos((lat0 * Math.PI) / 180));
      const ky = 1 / 110540;
      const PUFFS = 24;
      const tick = (t: number) => {
        const k = steamRef.current;
        const feats: GeoJSON.Feature[] = [];
        if (k > 0) {
          for (let i = 0; i < PUFFS; i += 1) {
            const p = (t / 4200 + i / PUFFS) % 1; // phase of this puff in its rise
            const seed = Math.sin(i * 12.9898) * 43758.5453;
            const jitter = seed - Math.floor(seed);
            const rise = p * (60 + 220 * k); // metres above the roof, higher with deeper water
            const r = (14 + 22 * k) * (0.5 + 1.8 * p); // puffs widen as they rise
            const cx = lon0 + ((jitter - 0.5) * 50 + p * 60) * kx; // drift downwind
            const cy = lat0 + ((jitter - 0.5) * 30 + p * 15) * ky;
            const ring: [number, number][] = [];
            for (let a = 0; a <= 12; a += 1) {
              const th = (a / 12) * 2 * Math.PI;
              ring.push([cx + r * Math.cos(th) * kx, cy + r * Math.sin(th) * ky]);
            }
            const shade = Math.round(250 - 90 * p); // white near the roof, fading to grey
            feats.push({
              type: 'Feature',
              properties: {
                base: gpuSite.roofHeightM + rise,
                top: gpuSite.roofHeightM + rise + r * 0.8,
                color: `rgb(${shade},${shade + 2},${Math.min(255, shade + 6)})`,
              },
              geometry: { type: 'Polygon', coordinates: [ring] },
            });
          }
        }
        const src = map.getSource('gpu-steam-source') as maplibregl.GeoJSONSource | undefined;
        src?.setData({ type: 'FeatureCollection', features: feats });
        raf = requestAnimationFrame(tick);
      };
      raf = requestAnimationFrame(tick);
    };
    if (loadedRef.current) start();
    else map.once('load', start);
    return () => {
      cancelled = true;
      cancelAnimationFrame(raf);
      marker?.remove();
      try {
        if (map.getLayer('gpu-steam-3d')) map.removeLayer('gpu-steam-3d');
        if (map.getSource('gpu-steam-source')) map.removeSource('gpu-steam-source');
      } catch {
        // map already removed on unmount
      }
    };
  }, [gpuSite]);

  return (
    <div className="map-container">
      <div ref={containerRef} style={{ width: '100%', height: '100%' }} data-testid="map-canvas" />

      {placingHotspot && (
        <div className="placement-banner" data-testid="hotspot-placement-banner">
          Click anywhere on {manifest.name} to place the synthetic storm cell hotspot
        </div>
      )}

      <div className="glass-panel map-legend" data-testid="map-legend">
        <div className="section-label" style={{ marginBottom: 2 }}>
          <span>3D Building Triage</span>
          <span style={{ color: '#64748b', fontWeight: 500 }}>
            {manifest.area.toUpperCase()} · {buildingsGeoJson.features.length} bldgs
          </span>
        </div>
        <div className="legend-row">
          <span className="legend-swatch">
            <span className="swatch-dot" style={{ background: '#ef4444' }} /> Critical
          </span>
          <span className="legend-swatch">
            <span className="swatch-dot" style={{ background: '#f97316' }} /> High
          </span>
          <span className="legend-swatch">
            <span className="swatch-dot" style={{ background: '#eab308' }} /> Moderate
          </span>
          <span className="legend-swatch">
            <span className="swatch-dot" style={{ background: '#475569' }} /> Low
          </span>
        </div>

        <div style={{ marginTop: 2 }}>
          <div className="control-row" style={{ fontSize: 10, color: '#94a3b8', marginBottom: 3 }}>
            <span>
              {viewMode === 'delta'
                ? 'Δ Flood Depth Reduction (After − Baseline)'
                : 'Overland Flood Depth (m)'}
            </span>
            <span>{viewMode === 'delta' ? '0 → -0.25 m+' : '0.03 → 0.75 m+'}</span>
          </div>
          <div className={viewMode === 'delta' ? 'delta-ramp-bar' : 'depth-ramp-bar'} />
        </div>

        <div className="legend-row" style={{ marginTop: 1 }}>
          <span className="legend-swatch">
            <span
              className="swatch-dot"
              style={{ background: 'transparent', border: '2px solid #10b981' }}
            />
            Roof / Green Corridor
          </span>
          <span className="legend-swatch">
            <span
              className="swatch-dot"
              style={{ background: 'transparent', border: '2px dashed #2dd4bf' }}
            />
            Existing Green Roof
          </span>
        </div>

        {showSewerOverlay && (
          <div
            style={{
              marginTop: 4,
              paddingTop: 6,
              borderTop: '1px solid rgba(148, 163, 184, 0.18)',
            }}
            data-testid="sewer-legend"
          >
            <div className="section-label" style={{ marginBottom: 4 }}>
              <span>Sewer Overlay</span>
              <span style={{ color: '#94a3b8', fontWeight: 500 }}>Solid: Comb · Dashed: Storm</span>
            </div>
            <div className="legend-row">
              <span className="legend-swatch">
                <span className="swatch-dot" style={{ background: '#ef4444' }} /> Surcharged
              </span>
              <span className="legend-swatch">
                <span className="swatch-dot" style={{ background: '#f97316' }} /> Inlets Full
              </span>
              <span className="legend-swatch">
                <span className="swatch-dot" style={{ background: '#eab308' }} /> High
              </span>
              <span className="legend-swatch">
                <span className="swatch-dot" style={{ background: '#22c55e' }} /> OK
              </span>
              <span className="legend-swatch">
                <span className="swatch-dot" style={{ background: '#64748b' }} /> Sanitary
              </span>
            </div>
            <div className="legend-row" style={{ marginTop: 4 }}>
              <span className="legend-swatch">
                <span className="swatch-dot" style={{ background: '#a855f7' }} /> Underground Tank
              </span>
              <span className="legend-swatch">
                <span className="swatch-dot" style={{ background: '#38bdf8' }} /> Relief Pipe
              </span>
            </div>
          </div>
        )}

        {showDrainageAreas && (
          <div
            style={{
              marginTop: 4,
              paddingTop: 6,
              borderTop: '1px solid rgba(148, 163, 184, 0.18)',
            }}
            data-testid="drainage-legend"
          >
            <div className="section-label" style={{ marginBottom: 4 }}>
              <span>Top 3 Risk Areas</span>
              <span style={{ color: '#94a3b8', fontWeight: 500 }}>
                {drainageColorMode === 'risk_score' ? 'Risk Score' : 'Leading Source'}
              </span>
            </div>

            {drainageColorMode === 'leading_source' ? (
              <div className="legend-row">
                <span className="legend-swatch">
                  <span className="swatch-dot" style={{ background: '#38bdf8' }} /> Roofs
                </span>
                <span className="legend-swatch">
                  <span className="swatch-dot" style={{ background: '#f59e0b' }} /> Other paved
                </span>
                <span className="legend-swatch">
                  <span className="swatch-dot" style={{ background: '#a855f7' }} /> Roads
                </span>
                <span className="legend-swatch">
                  <span className="swatch-dot" style={{ background: '#22c55e' }} /> Unpaved
                </span>
              </div>
            ) : (
              <div>
                <div className="risk-ramp-bar" />
                <div className="control-row" style={{ fontSize: 10, color: '#94a3b8', marginTop: 2 }}>
                  <span>Lower risk</span>
                  <span>Higher risk (rank 1)</span>
                </div>
              </div>
            )}

            {traceResult && (
              <div className="legend-row" style={{ marginTop: 5 }}>
                <span className="legend-swatch">
                  <span className="swatch-dot" style={{ background: '#f97316' }} /> Overloaded pipe
                </span>
                <span className="legend-swatch">
                  <span className="swatch-dot" style={{ background: '#fbbf24' }} /> Exposed bldg
                </span>
                <span className="legend-swatch">
                  <span className="swatch-dot" style={{ background: '#22d3ee' }} /> Top roof
                </span>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
