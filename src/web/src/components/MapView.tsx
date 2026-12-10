import { useEffect, useMemo, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import type {
  AreaManifest,
  BuildingGeoJsonCollection,
  BuildingResult,
  DepthGridData,
  MeasureType,
  PipeResult,
  SewerGeoJsonCollection,
  StormCellConfig,
  StreetGeoJsonCollection,
  TraceResponse,
  ViewMode,
} from '../types/contract';
import type { ReplayMapState } from '../types/replay';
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
  /** Unique megaproject: Highview Park underground basin in Area 1 (da034) */
  highviewBasinEnabled?: boolean;
  /** GRO-14: /trace overlay and camera flight */
  traceResult?: TraceResponse | null;
  cameraRequest?: CameraRequest | null;
  /** Stage 1: the 282 drainage areas as a quiet background layer (risk_score, study, active in the properties) */
  cityAreas?: GeoJSON.FeatureCollection | null;
  onSelectArea?: (areaId: string) => void;
  /** What lies beyond the area: the trunk sewer it drains to (name from the area profile) and its id for the onward sewers */
  activeAreaId?: string | null;
  drainsTo?: string | null;
  /** Stage 2: buildings at risk at the replay step (null when the replay is off) */
  replay?: ReplayMapState | null;
  onSelectSensor?: (sensorId: string) => void;
}

export type CameraRequest =
  | { kind: 'bundle'; nonce: number }
  | { kind: 'city'; nonce: number; bounds: [number, number, number, number] }
  | { kind: 'point'; nonce: number; lonLat: [number, number] };

const EMPTY_FC: GeoJSON.FeatureCollection = {
  type: 'FeatureCollection',
  features: [],
};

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

function pipeMidpoint(
  geom: { type: 'LineString' | 'MultiLineString'; coordinates: number[][] | number[][][] } | null | undefined,
): [number, number] | null {
  if (!geom) return null;
  const coords =
    geom.type === 'LineString'
      ? (geom.coordinates as number[][])
      : geom.type === 'MultiLineString'
        ? (geom.coordinates as number[][][])[0]
        : null;
  if (!coords || coords.length === 0) return null;
  const mid = coords[Math.floor(coords.length / 2)];
  return [mid[0], mid[1]];
}

function approxMetresBetween(a: [number, number], b: [number, number]): number {
  const kx = 111320 * Math.cos((a[1] * Math.PI) / 180);
  return Math.hypot((a[0] - b[0]) * kx, (a[1] - b[1]) * 110540);
}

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
  highviewBasinEnabled = false,
  traceResult = null,
  cameraRequest = null,
  replay = null,
  onSelectSensor,
  cityAreas = null,
  onSelectArea,
  activeAreaId = null,
  drainsTo = null,
}: MapViewProps) {
  // counts up when the map style has loaded, so layers whose data arrived earlier are still added
  const [mapEpoch, setMapEpoch] = useState(0);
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
  const onSelectBuildingRef = useRef(onSelectBuilding);
  onSelectBuildingRef.current = onSelectBuilding;
  const onSelectStreetRef = useRef(onSelectStreet);
  onSelectStreetRef.current = onSelectStreet;
  const onSelectPipeRef = useRef(onSelectPipe);
  onSelectPipeRef.current = onSelectPipe;
  const onPlaceHotspotRef = useRef(onPlaceHotspot);
  onPlaceHotspotRef.current = onPlaceHotspot;
  const manifestRef = useRef(manifest);
  manifestRef.current = manifest;
  const onSelectSensorRef = useRef(onSelectSensor);
  onSelectSensorRef.current = onSelectSensor;
  const onSelectAreaRef = useRef(onSelectArea);
  onSelectAreaRef.current = onSelectArea;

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

  const latestBuildingsRef = useRef(enrichedBuildingsGeoJson);
  latestBuildingsRef.current = enrichedBuildingsGeoJson;
  const latestStreetsRef = useRef(enrichedStreetsGeoJson);
  latestStreetsRef.current = enrichedStreetsGeoJson;
  const latestSewersRef = useRef(enrichedSewersGeoJson);
  latestSewersRef.current = enrichedSewersGeoJson;
  const latestTracePipesRef = useRef(tracePipesGeoJson);
  latestTracePipesRef.current = tracePipesGeoJson;
  baseFloodCanvasRef.current = baseFloodCanvas;
  const latestHotspotRef = useRef(hotspotGeoJson);
  latestHotspotRef.current = hotspotGeoJson;
  const latestSelectedIdRef = useRef(selectedBldgId);
  latestSelectedIdRef.current = selectedBldgId;
  const latestSelectedStreetIdRef = useRef(selectedStreetId);
  latestSelectedStreetIdRef.current = selectedStreetId;
  const latestSelectedPipeIdRef = useRef(selectedPipeId);
  latestSelectedPipeIdRef.current = selectedPipeId;

  // Top up to 5 well-spaced high-pressure sewer spout locations for FX mode
  const sewerSpoutSites = useMemo(() => {
    if (!sewersGeoJson || activePipeResults.size === 0) return [];
    const candidates: Array<{
      lonLat: [number, number];
      surcharged: boolean;
      load: number;
      pressure: number;
    }> = [];
    for (const f of sewersGeoJson.features) {
      const res = activePipeResults.get(f.properties.pipe_id);
      if (!res || (res.status !== 'surcharged' && res.status !== 'inlets_full')) continue;
      const lonLat = pipeMidpoint(f.geometry);
      if (!lonLat) continue;
      const load = Math.max(res.load_ratio ?? 0, res.inlet_ratio ?? 0);
      candidates.push({
        lonLat,
        surcharged: res.status === 'surcharged',
        load,
        pressure: Math.min(1, Math.max(0.35, load / 2)),
      });
    }
    candidates.sort((a, b) => {
      if (a.surcharged !== b.surcharged) return a.surcharged ? -1 : 1;
      return b.load - a.load;
    });
    const picked: Array<{ lonLat: [number, number]; pressure: number }> = [];
    for (const c of candidates) {
      if (picked.some((p) => approxMetresBetween(p.lonLat, c.lonLat) < 100)) continue;
      picked.push({ lonLat: c.lonLat, pressure: c.pressure });
      if (picked.length >= 5) break;
    }
    return picked;
  }, [sewersGeoJson, activePipeResults]);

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
        promoteId: 'bldg_id', // stage 2: the replay colours buildings by feature state
      });

      map.addLayer({
        id: 'buildings-3d',
        type: 'fill-extrusion',
        source: 'buildings-source',
        paint: {
          'fill-extrusion-color': [
            'case',
            ['==', ['feature-state', 'replay'], 'now'],
            '#ef4444',
            ['==', ['feature-state', 'replay'], 'soon'],
            '#fbbf24',
            [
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
        layout: { visibility: 'visible', 'line-cap': 'round' },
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

      loadedRef.current = true;
      setMapEpoch((n) => n + 1);
    });

    map.on('mousemove', (e) => {
      if (placingHotspotRef.current) {
        map.getCanvas().style.cursor = 'crosshair';
        return;
      }
      const queryLayers = showSewerOverlayRef.current
        ? ['sewers-hit', 'buildings-3d', 'streets-hit']
        : ['buildings-3d', 'streets-hit'];
      const hits = map.queryRenderedFeatures(e.point, { layers: queryLayers });
      map.getCanvas().style.cursor = hits.length > 0 ? 'pointer' : '';
    });

    map.on('click', (e) => {
      if (placingHotspotRef.current) {
        const xy = lonLatToEpsg2952(e.lngLat.lng, e.lngLat.lat, manifestRef.current);
        onPlaceHotspotRef.current(xy);
        return;
      }
      // a click on a sensor gauge (a marker above the map) is handled by the gauge itself
      if ((e.originalEvent.target as HTMLElement | null)?.closest?.('.sensor-gauge')) return;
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
      if (map.getLayer('city-areas-fill')) {
        const areaHit = map
          .queryRenderedFeatures(e.point, { layers: ['city-areas-fill'] })
          .find((f) => f.properties?.study === true && f.properties?.active !== true);
        const areaId = areaHit?.properties?.area_id as string | undefined;
        if (areaId) {
          onSelectAreaRef.current?.(areaId);
          return;
        }
      }
      onSelectBuildingRef.current(null);
      onSelectStreetRef.current(null);
      onSelectPipeRef.current(null);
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

  // Stage 2: colour the buildings at risk at the replay step (feature state: only changes are sent)
  const replayAppliedRef = useRef<Map<string, 'now' | 'soon'>>(new Map());
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current || !map.getSource('buildings-source')) return;
    const next = new Map<string, 'now' | 'soon'>();
    if (replay) {
      for (const id of replay.atRiskWithinHour) next.set(id, 'soon');
      for (const id of replay.atRiskNow) next.set(id, 'now');
    }
    const prev = replayAppliedRef.current;
    for (const id of prev.keys()) {
      if (!next.has(id)) map.removeFeatureState({ source: 'buildings-source', id }, 'replay');
    }
    for (const [id, v] of next) {
      if (prev.get(id) !== v) map.setFeatureState({ source: 'buildings-source', id }, { replay: v });
    }
    replayAppliedRef.current = next;
  }, [replay]);

  // Stage 1: the drainage areas of the city behind everything else; the fill fades out when zoomed in
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current || !cityAreas) return;
    const src = map.getSource('city-areas') as maplibregl.GeoJSONSource | undefined;
    if (src) {
      src.setData(cityAreas);
      return;
    }
    const before = map.getLayer('streets-base') ? 'streets-base' : undefined;
    map.addSource('city-areas', { type: 'geojson', data: cityAreas });
    map.addLayer(
      {
        id: 'city-areas-fill',
        type: 'fill',
        source: 'city-areas',
        paint: {
          'fill-color': [
            'interpolate',
            ['linear'],
            ['coalesce', ['get', 'risk_score'], 0],
            0,
            '#1e293b',
            0.5,
            '#a16207',
            1,
            '#ef4444',
          ],
          // the active area keeps its own colours; its neighbours stay faintly tinted when zoomed in
          'fill-opacity': [
            'interpolate',
            ['linear'],
            ['zoom'],
            11.5,
            ['case', ['==', ['get', 'active'], true], 0.12, 0.45],
            14,
            ['case', ['==', ['get', 'active'], true], 0, 0.16],
          ],
        },
      },
      before,
    );
    map.addLayer(
      {
        id: 'city-areas-line',
        type: 'line',
        source: 'city-areas',
        paint: {
          'line-color': '#94a3b8',
          'line-width': 0.6,
          'line-opacity': ['interpolate', ['linear'], ['zoom'], 11.5, 0.6, 14, 0.45],
        },
      },
      before,
    );
    map.addLayer(
      {
        id: 'city-areas-study-line',
        type: 'line',
        source: 'city-areas',
        filter: ['==', ['get', 'study'], true],
        paint: {
          'line-color': ['case', ['==', ['get', 'active'], true], '#f8fafc', '#38bdf8'],
          'line-width': ['case', ['==', ['get', 'active'], true], 2, 1.6],
          'line-opacity': 0.8,
        },
      },
      before,
    );
  }, [cityAreas, mapEpoch]);

  // Beyond the area: the City's trunk sewers, the one this area drains to, and street sewers that carry its water on
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    if (!map.getSource('connections')) {
      const before = map.getLayer('streets-base') ? 'streets-base' : undefined;
      map.addSource('connections', { type: 'geojson', data: '/citywide/connections_4326.geojson' });
      map.addLayer(
        {
          id: 'conn-trunk',
          type: 'line',
          source: 'connections',
          filter: ['==', ['get', 'kind'], 'trunk'],
          layout: { 'line-cap': 'round', 'line-join': 'round' },
          paint: { 'line-color': '#5eead4', 'line-opacity': 0.4, 'line-width': 1.4 },
        },
        before,
      );
      map.addLayer(
        {
          id: 'conn-active',
          type: 'line',
          source: 'connections',
          filter: ['==', ['get', 'kind'], '__none__'],
          layout: { 'line-cap': 'round', 'line-join': 'round' },
          paint: {
            'line-color': '#22d3ee',
            'line-opacity': 0.95,
            'line-width': ['interpolate', ['linear'], ['zoom'], 11, 2.4, 15, 5],
          },
        },
        before,
      );
      map.addLayer(
        {
          id: 'conn-ends',
          type: 'circle',
          source: 'connections',
          filter: ['==', ['get', 'kind'], '__none__'],
          paint: {
            'circle-radius': 4,
            'circle-color': '#0b1220',
            'circle-stroke-color': '#22d3ee',
            'circle-stroke-width': 2,
          },
        },
        before,
      );
    }
    map.setFilter('conn-active', [
      'any',
      ['all', ['==', ['get', 'kind'], 'trunk'], ['==', ['get', 'name'], drainsTo ?? '__none__']],
      ['all', ['==', ['get', 'kind'], 'onward'], ['==', ['get', 'area_id'], activeAreaId ?? '__none__']],
    ]);
    map.setFilter('conn-ends', [
      'all',
      ['==', ['get', 'kind'], 'end'],
      ['==', ['get', 'area_id'], activeAreaId ?? '__none__'],
    ]);
  }, [activeAreaId, drainsTo, mapEpoch]);

  // Stage 2: synthetic sewer sensors as small gauges standing on the map: the tube fills with the
  // water level at the step, radio rings spread once the sensor alerts
  const sensorDots = replay?.sensors;
  const sensorMarkersRef = useRef<Map<string, { marker: maplibregl.Marker; el: HTMLDivElement }>>(new Map());
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const markers = sensorMarkersRef.current;
    const dots = sensorDots ?? [];
    const keep = new Set(dots.map((d) => d.id));
    for (const [id, m] of markers) {
      if (!keep.has(id)) {
        m.marker.remove();
        markers.delete(id);
      }
    }
    for (const d of dots) {
      let m = markers.get(d.id);
      if (!m) {
        const el = document.createElement('div');
        el.className = 'sensor-gauge';
        el.dataset.testid = `sensor-gauge-${d.id}`;
        el.innerHTML =
          '<span class="sensor-rings"><i></i><i></i></span><span class="sensor-tube"><span class="sensor-fill"></span></span>';
        const id = d.id;
        el.addEventListener('click', (ev) => {
          ev.stopPropagation();
          onSelectSensorRef.current?.(id);
        });
        const marker = new maplibregl.Marker({ element: el, anchor: 'bottom' }).setLngLat(d.lonLat).addTo(map);
        m = { marker, el };
        markers.set(d.id, m);
      }
      m.el.classList.toggle('alert', d.alert);
      m.el.classList.toggle('lost', d.level == null);
      const fill = m.el.querySelector('.sensor-fill') as HTMLElement | null;
      if (fill) fill.style.height = `${Math.round(Math.max(0, Math.min(1, d.level ?? 0)) * 100)}%`;
    }
  }, [sensorDots, mapEpoch]);

  // Stage 2: in the replay the map shows only what is wrong. Overloaded pipes in water colour (all other
  // pipes hidden), a red glow around the buildings at risk now, no roof outlines, no area outline.
  const replayOn = replay != null;
  const atRiskNow = replay?.atRiskNow;
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current || !map.getLayer('sewers-combined-lines')) return;
    const vis = (on: boolean) => (on ? 'visible' : 'none');
    if (replayOn) {
      const overloaded: maplibregl.FilterSpecification = ['==', ['get', 'pipe_status'], 'surcharged'];
      map.setFilter('sewers-combined-lines', overloaded);
      map.setFilter('sewers-hit', overloaded);
      // water colour, so the pipes read apart from the red buildings
      map.setPaintProperty('sewers-combined-lines', 'line-color', '#67e8f9');
    } else {
      map.setFilter('sewers-combined-lines', ['==', ['get', 'combined_sewer'], true]);
      map.setFilter('sewers-hit', null);
      map.setPaintProperty('sewers-combined-lines', 'line-color', PIPE_STATUS_COLOR_EXPR);
      map.setPaintProperty('sewers-combined-lines', 'line-width', 3.4);
    }
    map.setLayoutProperty('sewers-separate-lines', 'visibility', vis(showSewerOverlay && !replayOn));
    for (const lid of ['buildings-measured-outline', 'buildings-green-roof-outline', 'city-areas-study-line']) {
      if (map.getLayer(lid)) map.setLayoutProperty(lid, 'visibility', vis(!replayOn));
    }
  }, [replayOn, showSewerOverlay, mapEpoch]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current || !map.getLayer('buildings-3d')) return;
    const data: GeoJSON.FeatureCollection = {
      type: 'FeatureCollection',
      features: atRiskNow
        ? (buildingsGeoJson.features.filter((f) => atRiskNow.has(f.properties.bldg_id)) as unknown as GeoJSON.Feature[])
        : [],
    };
    const src = map.getSource('replay-now') as maplibregl.GeoJSONSource | undefined;
    if (src) {
      src.setData(data);
      return;
    }
    if (data.features.length === 0) return;
    map.addSource('replay-now', { type: 'geojson', data });
    map.addLayer(
      {
        id: 'replay-now-glow',
        type: 'line',
        source: 'replay-now',
        layout: { 'line-join': 'round' },
        paint: { 'line-color': '#ef4444', 'line-width': 5, 'line-blur': 5, 'line-opacity': 0.6 },
      },
      'buildings-3d',
    );
  }, [atRiskNow, buildingsGeoJson, mapEpoch]);

  // slow pulse of the glow and of the overloaded pipes (constant paint values: cheap to change)
  useEffect(() => {
    if (!replayOn) return;
    let raf = 0;
    let last = 0;
    const tick = (now: number) => {
      raf = requestAnimationFrame(tick);
      if (now - last < 50) return;
      last = now;
      const map = mapRef.current;
      if (!map || !loadedRef.current) return;
      const p = 0.5 + 0.5 * Math.sin((now / 1700) * 2 * Math.PI);
      if (map.getLayer('replay-now-glow')) {
        map.setPaintProperty('replay-now-glow', 'line-width', 3 + 7 * p);
        map.setPaintProperty('replay-now-glow', 'line-opacity', 0.25 + 0.6 * p);
      }
      if (map.getLayer('sewers-combined-lines')) {
        map.setPaintProperty('sewers-combined-lines', 'line-width', 4 + 4 * p);
      }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [replayOn]);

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
        map.setLayoutProperty(lid, 'visibility', lid === 'sewers-separate-lines' && replay ? 'none' : vis);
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

  // GRO-14: Update trace GeoJSON and bundle camera flight
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const pipesSrc = map.getSource('trace-pipes-source') as maplibregl.GeoJSONSource | undefined;
    if (pipesSrc) pipesSrc.setData(tracePipesGeoJson);
  }, [tracePipesGeoJson]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !cameraRequest) return;

    const move = () => {
      if (cameraRequest.kind === 'city') {
        const [w, s, e, n] = cameraRequest.bounds;
        map.fitBounds(
          [
            [w, s],
            [e, n],
          ],
          { padding: { left: 400, right: 460, top: 110, bottom: 40 }, pitch: 0, bearing: 0, duration: 1200 },
        );
      } else if (cameraRequest.kind === 'point') {
        map.flyTo({ center: cameraRequest.lonLat, zoom: 13.2, pitch: 0, bearing: 0, duration: 1200 });
      } else if (cameraRequest.kind === 'bundle') {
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
  }, [cameraRequest, manifest]);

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

  // Pressurized sewer water spouts at top overloaded manholes/pipes when FX is on
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !weatherFxEnabled || sewerSpoutSites.length === 0) return;

    let raf = 0;
    let lastDraw = 0;
    let cancelled = false;

    const circlePoly = (
      cx: number,
      cy: number,
      radiusM: number,
      kx: number,
      ky: number,
      sides = 10,
    ): [number, number][] => {
      const ring: [number, number][] = [];
      for (let a = 0; a <= sides; a += 1) {
        const th = (a / sides) * 2 * Math.PI;
        ring.push([cx + radiusM * Math.cos(th) * kx, cy + radiusM * Math.sin(th) * ky]);
      }
      return ring;
    };

    const start = () => {
      if (cancelled) return;
      if (!map.getSource('sewer-spouts-source')) {
        map.addSource('sewer-spouts-source', { type: 'geojson', data: EMPTY_FC });
        map.addLayer({
          id: 'sewer-spouts-3d',
          type: 'fill-extrusion',
          source: 'sewer-spouts-source',
          paint: {
            'fill-extrusion-color': ['get', 'color'],
            'fill-extrusion-base': ['get', 'base'],
            'fill-extrusion-height': ['get', 'top'],
            'fill-extrusion-opacity': 0.84,
          },
        });
      }

      const tick = (t: number) => {
        if (t - lastDraw >= 36) {
          lastDraw = t;
          const feats: GeoJSON.Feature[] = [];
          sewerSpoutSites.forEach((site, sIdx) => {
            const [lon0, lat0] = site.lonLat;
            const kx = 1 / (111320 * Math.cos((lat0 * Math.PI) / 180));
            const ky = 1 / 110540;
            const maxH = 14 + 18 * site.pressure;
            const pulse = 0.88 + 0.12 * Math.sin(t * 0.008 + sIdx * 1.7);

            // Base splash collar
            feats.push({
              type: 'Feature',
              properties: { base: 0.2, top: 1.4, color: '#bae6fd' },
              geometry: {
                type: 'Polygon',
                coordinates: [circlePoly(lon0, lat0, 4.5 + 2.5 * site.pressure * pulse, kx, ky, 12)],
              },
            });

            // Central water jet column
            feats.push({
              type: 'Feature',
              properties: { base: 0, top: maxH * pulse, color: '#7dd3fc' },
              geometry: {
                type: 'Polygon',
                coordinates: [circlePoly(lon0, lat0, 2.2, kx, ky, 10)],
              },
            });

            // 8 arcing spray droplets around the jet
            const DROPS = 8;
            for (let i = 0; i < DROPS; i += 1) {
              const p = (t / 1150 + i / DROPS + sIdx * 0.19) % 1;
              const angle = (i / DROPS) * Math.PI * 2 + sIdx * 0.7;
              const spread = (3.5 + 11 * site.pressure) * p;
              const rise = maxH * 4 * p * (1 - p);
              const dx = Math.cos(angle) * spread * kx;
              const dy = Math.sin(angle) * spread * ky;
              const dropH = 2.4 + 1.8 * (1 - Math.abs(p - 0.5) * 2);
              const color = p > 0.3 && p < 0.7 ? '#e0f2fe' : '#38bdf8';
              feats.push({
                type: 'Feature',
                properties: {
                  base: Math.max(0.2, rise),
                  top: Math.max(0.8, rise + dropH),
                  color,
                },
                geometry: {
                  type: 'Polygon',
                  coordinates: [circlePoly(lon0 + dx, lat0 + dy, 1.45, kx, ky, 8)],
                },
              });
            }
          });

          const src = map.getSource('sewer-spouts-source') as maplibregl.GeoJSONSource | undefined;
          src?.setData({ type: 'FeatureCollection', features: feats });
        }
        raf = requestAnimationFrame(tick);
      };

      raf = requestAnimationFrame(tick);
    };

    if (loadedRef.current) start();
    else map.once('load', start);

    return () => {
      cancelled = true;
      cancelAnimationFrame(raf);
      try {
        if (map.getLayer('sewer-spouts-3d')) map.removeLayer('sewer-spouts-3d');
        if (map.getSource('sewer-spouts-source')) map.removeSource('sewer-spouts-source');
      } catch {
        // map already removed on unmount
      }
    };
  }, [weatherFxEnabled, sewerSpoutSites]);

  // Highview Park 40,000 m3 underground basin footprint + label in Area 1 (da034)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !highviewBasinEnabled || manifest.area !== 'da034') return;

    let cancelled = false;
    let marker: maplibregl.Marker | null = null;

    const mountBasin = async () => {
      try {
        const res = await fetch('/data/da034/web/parks_4326.geojson');
        if (!res.ok || cancelled) return;
        const fc = (await res.json()) as GeoJSON.FeatureCollection;
        const highviewFeatures = fc.features.filter(
          (f) => String(f.properties?.park_id) === '41004',
        );
        if (highviewFeatures.length === 0 || cancelled) return;

        const basinFc: GeoJSON.FeatureCollection = {
          type: 'FeatureCollection',
          features: highviewFeatures,
        };

        const addToMap = () => {
          if (cancelled) return;
          if (!map.getSource('highview-basin-source')) {
            map.addSource('highview-basin-source', { type: 'geojson', data: basinFc });
            map.addLayer(
              {
                id: 'highview-basin-fill',
                type: 'fill',
                source: 'highview-basin-source',
                paint: {
                  'fill-color': '#6366f1',
                  'fill-opacity': 0.42,
                },
              },
              'buildings-3d',
            );
            map.addLayer(
              {
                id: 'highview-basin-outline',
                type: 'line',
                source: 'highview-basin-source',
                paint: {
                  'line-color': '#38bdf8',
                  'line-width': 3,
                  'line-dasharray': [3, 2],
                },
              },
              'buildings-3d',
            );
          }

          const g = highviewFeatures[0].geometry as GeoJSON.Polygon | GeoJSON.MultiPolygon;
          const ring = g.type === 'Polygon' ? g.coordinates[0] : g.coordinates[0][0];
          if (ring && ring.length > 0) {
            let sx = 0;
            let sy = 0;
            for (const [lon, lat] of ring) {
              sx += lon;
              sy += lat;
            }
            const el = document.createElement('div');
            el.className = 'gpu-map-label';
            el.dataset.testid = 'highview-basin-label';
            el.textContent = 'Highview Park Underground Basin · 40,000 m³';
            marker = new maplibregl.Marker({ element: el, anchor: 'bottom', offset: [0, -8] })
              .setLngLat([sx / ring.length, sy / ring.length])
              .addTo(map);
          }
        };

        if (loadedRef.current) addToMap();
        else map.once('load', addToMap);
      } catch {
        // Ignore if parks layer unavailable
      }
    };

    void mountBasin();

    return () => {
      cancelled = true;
      marker?.remove();
      try {
        if (map.getLayer('highview-basin-outline')) map.removeLayer('highview-basin-outline');
        if (map.getLayer('highview-basin-fill')) map.removeLayer('highview-basin-fill');
        if (map.getSource('highview-basin-source')) map.removeSource('highview-basin-source');
      } catch {
        // map already removed on unmount
      }
    };
  }, [highviewBasinEnabled, manifest.area]);

  return (
    <div className="map-container" data-spout-sites={weatherFxEnabled ? sewerSpoutSites.length : 0}>
      <div ref={containerRef} style={{ width: '100%', height: '100%' }} data-testid="map-canvas" />

      {placingHotspot && (
        <div className="placement-banner" data-testid="hotspot-placement-banner">
          Click anywhere on {manifest.name} to place the synthetic storm cell hotspot
        </div>
      )}

      {!replay && (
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
            <span>{viewMode === 'delta' ? '0 → -0.25 m+' : '0.03 → 1.50 m+'}</span>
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

        {traceResult && (
          <div
            style={{
              marginTop: 4,
              paddingTop: 6,
              borderTop: '1px solid rgba(148, 163, 184, 0.18)',
            }}
            data-testid="drainage-legend"
          >
            <div className="section-label" style={{ marginBottom: 4 }}>
              <span>Contribution Trace</span>
            </div>
            <div className="legend-row">
              <span className="legend-swatch">
                <span className="swatch-dot" style={{ background: '#f97316' }} /> Overloaded pipe
              </span>
            </div>
          </div>
        )}
      </div>
      )}
    </div>
  );
}
