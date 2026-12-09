import { useEffect, useMemo, useRef } from 'react';
import maplibregl from 'maplibre-gl';
import type {
  AreaManifest,
  BuildingGeoJsonCollection,
  BuildingResult,
  DepthGridData,
  MeasureType,
  StormCellConfig,
  ViewMode,
} from '../types/contract';
import {
  buildHotspotCircleGeoJson,
  lonLatToEpsg2952,
  renderGridToDataUrl,
} from '../utils/depthOverlay';

interface MapViewProps {
  manifest: AreaManifest;
  buildingsGeoJson: BuildingGeoJsonCollection;
  activeBuildingResults: Map<string, BuildingResult>;
  baselineGrid: DepthGridData | null;
  currentGrid: DepthGridData | null;
  deltaGrid: DepthGridData | null;
  viewMode: ViewMode;
  stagedMeasures: Record<string, MeasureType>;
  selectedBldgId: string | null;
  placingHotspot: boolean;
  syntheticHotspot: StormCellConfig | null;
  onSelectBuilding: (bldgId: string | null) => void;
  onPlaceHotspot: (centreXY: [number, number]) => void;
  /** GRO-4: the GPU data centre site (null when the mode is off) and its steam strength 0..1 */
  gpuSite?: { lonLat: [number, number]; roofHeightM: number; label: string } | null;
  steamIntensity?: number;
  /** GRO-8: draw the basemap from the local Area 1 layers instead of OpenStreetMap (no Internet use) */
  offlineBasemap?: boolean;
}

const EMPTY_FC: GeoJSON.FeatureCollection = {
  type: 'FeatureCollection',
  features: [],
};

export function MapView({
  manifest,
  buildingsGeoJson,
  activeBuildingResults,
  baselineGrid,
  currentGrid,
  deltaGrid,
  viewMode,
  stagedMeasures,
  selectedBldgId,
  placingHotspot,
  syntheticHotspot,
  onSelectBuilding,
  onPlaceHotspot,
  gpuSite = null,
  steamIntensity = 0,
  offlineBasemap = false,
}: MapViewProps) {
  const offlineRef = useRef(offlineBasemap);
  offlineRef.current = offlineBasemap;
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const loadedRef = useRef(false);

  const placingHotspotRef = useRef(placingHotspot);
  placingHotspotRef.current = placingHotspot;
  const onSelectBuildingRef = useRef(onSelectBuilding);
  onSelectBuildingRef.current = onSelectBuilding;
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

  // Compute active raster image URL for flood depth / delta overlay
  const overlayImageUrl = useMemo(() => {
    if (viewMode === 'delta' && deltaGrid) {
      return renderGridToDataUrl(deltaGrid, 'delta');
    }
    if (viewMode === 'with_measures' && currentGrid) {
      return renderGridToDataUrl(currentGrid, 'depth');
    }
    if (baselineGrid) {
      return renderGridToDataUrl(baselineGrid, 'depth');
    }
    return '';
  }, [viewMode, baselineGrid, currentGrid, deltaGrid]);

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
  const latestOverlayUrlRef = useRef(overlayImageUrl);
  latestOverlayUrlRef.current = overlayImageUrl;
  const latestHotspotRef = useRef(hotspotGeoJson);
  latestHotspotRef.current = hotspotGeoJson;
  const latestSelectedIdRef = useRef(selectedBldgId);
  latestSelectedIdRef.current = selectedBldgId;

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
      map.addSource('local-parks', { type: 'geojson', data: '/data/area1/web/parks_4326.geojson' });
      map.addSource('local-streets', { type: 'geojson', data: '/data/area1/web/streets_4326.geojson' });
      map.addSource('local-sewers', { type: 'geojson', data: '/data/area1/web/sewers_4326.geojson' });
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

      // 1. Flood depth image overlay draped over Area 1 bbox
      map.addSource('flood-depth-source', {
        type: 'image',
        url:
          latestOverlayUrlRef.current ||
          'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
        coordinates: [
          [minLon, maxLat], // top-left
          [maxLon, maxLat], // top-right
          [maxLon, minLat], // bottom-right
          [minLon, minLat], // bottom-left
        ],
      });

      map.addLayer({
        id: 'flood-depth-layer',
        type: 'raster',
        source: 'flood-depth-source',
        paint: {
          'raster-opacity': 0.78,
          'raster-fade-duration': 150,
        },
      });

      // 2. 3D Extruded buildings coloured by triage tier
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
          'fill-extrusion-opacity': 0.9,
        },
      });

      // 3. Staged roof measure outline (emerald)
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

      // 4. Existing green roof subtle outline (teal)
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

      // 5. Selected building highlight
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

      // 6. Synthetic storm hotspot overlay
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
      const hits = map.queryRenderedFeatures(e.point, { layers: ['buildings-3d'] });
      map.getCanvas().style.cursor = hits.length > 0 ? 'pointer' : '';
    });

    map.on('click', (e) => {
      if (placingHotspotRef.current) {
        const xy = lonLatToEpsg2952(e.lngLat.lng, e.lngLat.lat, manifestRef.current);
        onPlaceHotspotRef.current(xy);
        return;
      }
      const hits = map.queryRenderedFeatures(e.point, { layers: ['buildings-3d'] });
      if (hits.length > 0) {
        const bId = hits[0].properties?.bldg_id as string | undefined;
        if (bId) {
          onSelectBuildingRef.current(bId);
          return;
        }
      }
      onSelectBuildingRef.current(null);
    });

    mapRef.current = map;

    return () => {
      loadedRef.current = false;
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Update buildings source data when triage results or measures change
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const source = map.getSource('buildings-source') as maplibregl.GeoJSONSource | undefined;
    if (source) {
      source.setData(enrichedBuildingsGeoJson as unknown as GeoJSON.FeatureCollection);
    }
  }, [enrichedBuildingsGeoJson]);

  // Update flood depth image overlay when simulation or view mode changes
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current || !overlayImageUrl) return;
    const source = map.getSource('flood-depth-source') as maplibregl.ImageSource | undefined;
    if (source) {
      const [minLon, minLat, maxLon, maxLat] = manifest.lonlat_bbox;
      source.updateImage({
        url: overlayImageUrl,
        coordinates: [
          [minLon, maxLat],
          [maxLon, maxLat],
          [maxLon, minLat],
          [minLon, minLat],
        ],
      });
    }
  }, [overlayImageUrl, manifest]);

  // Update selected building outline filter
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
  }, [selectedBldgId]);

  // Update storm hotspot overlay
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const source = map.getSource('storm-hotspot-source') as maplibregl.GeoJSONSource | undefined;
    if (source) {
      source.setData(hotspotGeoJson);
    }
  }, [hotspotGeoJson]);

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
          Click anywhere on Area 1 to place the synthetic storm cell hotspot
        </div>
      )}

      <div className="glass-panel map-legend" data-testid="map-legend">
        <div className="section-label" style={{ marginBottom: 2 }}>
          <span>3D Building Triage</span>
          <span style={{ color: '#64748b', fontWeight: 500 }}>Area 1 · {buildingsGeoJson.features.length} bldgs</span>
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
            Staged Measure
          </span>
          <span className="legend-swatch">
            <span
              className="swatch-dot"
              style={{ background: 'transparent', border: '2px dashed #2dd4bf' }}
            />
            Existing Green Roof
          </span>
        </div>
      </div>
    </div>
  );
}
