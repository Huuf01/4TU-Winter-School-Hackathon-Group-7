import { useEffect, useMemo, useRef } from 'react';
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
}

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
}: MapViewProps) {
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

  const latestBuildingsRef = useRef(enrichedBuildingsGeoJson);
  latestBuildingsRef.current = enrichedBuildingsGeoJson;
  const latestStreetsRef = useRef(enrichedStreetsGeoJson);
  latestStreetsRef.current = enrichedStreetsGeoJson;
  const latestSewersRef = useRef(enrichedSewersGeoJson);
  latestSewersRef.current = enrichedSewersGeoJson;
  baseFloodCanvasRef.current = baseFloodCanvas;
  const latestHotspotRef = useRef(hotspotGeoJson);
  latestHotspotRef.current = hotspotGeoJson;
  const latestSelectedIdRef = useRef(selectedBldgId);
  latestSelectedIdRef.current = selectedBldgId;
  const latestSelectedStreetIdRef = useRef(selectedStreetId);
  latestSelectedStreetIdRef.current = selectedStreetId;
  const latestSelectedPipeIdRef = useRef(selectedPipeId);
  latestSelectedPipeIdRef.current = selectedPipeId;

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
      const hits = map.queryRenderedFeatures(e.point, { layers: queryLayers });
      map.getCanvas().style.cursor = hits.length > 0 ? 'pointer' : '';
    });

    map.on('click', (e) => {
      if (placingHotspotRef.current) {
        const xy = lonLatToEpsg2952(e.lngLat.lng, e.lngLat.lat, manifestRef.current);
        onPlaceHotspotRef.current(xy);
        return;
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

  // Sync base flood canvas and animate water waves over flooded pixels (~24 fps)
  useEffect(() => {
    const outCanvas = floodCanvasRef.current;
    const baseCanvas = baseFloodCanvas;
    if (!outCanvas || !baseCanvas) return;

    const ctx = outCanvas.getContext('2d');
    if (!ctx) return;

    const w = outCanvas.width;
    const h = outCanvas.height;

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
  }, [baseFloodCanvas, weatherFxEnabled, viewMode]);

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

  // Update storm hotspot overlay
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const source = map.getSource('storm-hotspot-source') as maplibregl.GeoJSONSource | undefined;
    if (source) {
      source.setData(hotspotGeoJson);
    }
  }, [hotspotGeoJson]);

  return (
    <div className="map-container">
      <div ref={containerRef} style={{ width: '100%', height: '100%' }} data-testid="map-canvas" />

      {placingHotspot && (
        <div className="placement-banner" data-testid="hotspot-placement-banner">
          Click anywhere on Area 1 to place the synthetic storm cell hotspot
        </div>
      )}

      <div className="glass-panel map-legend" data-testid="map-legend">
        <div className="section-label" style={{ marginBottom: 2 }}>
          <span>3D Building Triage</span>
          <span style={{ color: '#64748b', fontWeight: 500 }}>
            Area 1 · {buildingsGeoJson.features.length} bldgs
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
      </div>
    </div>
  );
}
