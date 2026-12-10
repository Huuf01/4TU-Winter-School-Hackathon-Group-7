import type { AreaManifest, DepthGridData } from '../types/contract';

/**
 * Linearly maps EPSG:4326 [lon, lat] to Area 1 EPSG:2952 [x, y] across manifest bounds.
 * Accurate to <0.1 m over the ~2.2 km Area 1 pilot extent.
 */
export function lonLatToEpsg2952(
  lon: number,
  lat: number,
  manifest: AreaManifest,
): [number, number] {
  const [minLon, minLat, maxLon, maxLat] = manifest.lonlat_bbox;
  const [minX, minY, maxX, maxY] = manifest.bbox;
  const tx = (lon - minLon) / (maxLon - minLon);
  const ty = (lat - minLat) / (maxLat - minLat);
  return [minX + tx * (maxX - minX), minY + ty * (maxY - minY)];
}

/**
 * Linearly maps EPSG:2952 [x, y] to EPSG:4326 [lon, lat] across manifest bounds.
 */
export function epsg2952ToLonLat(
  x: number,
  y: number,
  manifest: AreaManifest,
): [number, number] {
  const [minLon, minLat, maxLon, maxLat] = manifest.lonlat_bbox;
  const [minX, minY, maxX, maxY] = manifest.bbox;
  const tx = (x - minX) / (maxX - minX);
  const ty = (y - minY) / (maxY - minY);
  return [minLon + tx * (maxLon - minLon), minLat + ty * (maxLat - minLat)];
}

/**
 * Builds a GeoJSON Polygon circle in EPSG:4326 around a centre in EPSG:2952.
 */
export function buildHotspotCircleGeoJson(
  centreXY: [number, number],
  radiusM: number,
  manifest: AreaManifest,
  steps = 48,
): GeoJSON.FeatureCollection {
  const ring: [number, number][] = [];
  for (let i = 0; i <= steps; i++) {
    const theta = (i / steps) * Math.PI * 2;
    const px = centreXY[0] + Math.cos(theta) * radiusM;
    const py = centreXY[1] + Math.sin(theta) * radiusM;
    ring.push(epsg2952ToLonLat(px, py, manifest));
  }
  const centreLonLat = epsg2952ToLonLat(centreXY[0], centreXY[1], manifest);
  return {
    type: 'FeatureCollection',
    features: [
      {
        type: 'Feature',
        properties: { kind: 'ring' },
        geometry: { type: 'Polygon', coordinates: [ring] },
      },
      {
        type: 'Feature',
        properties: { kind: 'centre' },
        geometry: { type: 'Point', coordinates: centreLonLat },
      },
    ],
  };
}

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

const DEPTH_STOPS: Array<{ d: number; rgba: [number, number, number, number] }> = [
  { d: 0.03, rgba: [186, 230, 253, 65] },
  { d: 0.1, rgba: [56, 189, 248, 125] },
  { d: 0.25, rgba: [6, 182, 212, 175] },
  { d: 0.5, rgba: [37, 99, 235, 212] },
  { d: 0.9, rgba: [99, 102, 241, 232] },
  { d: 1.5, rgba: [192, 38, 211, 248] },
];

function depthToRgba(depthM: number): [number, number, number, number] {
  if (depthM < DEPTH_STOPS[0].d) return [0, 0, 0, 0];
  const last = DEPTH_STOPS[DEPTH_STOPS.length - 1];
  if (depthM >= last.d) return last.rgba;
  for (let i = 0; i < DEPTH_STOPS.length - 1; i += 1) {
    const a = DEPTH_STOPS[i];
    const b = DEPTH_STOPS[i + 1];
    if (depthM <= b.d) {
      const u = (depthM - a.d) / (b.d - a.d);
      return [
        Math.round(lerp(a.rgba[0], b.rgba[0], u)),
        Math.round(lerp(a.rgba[1], b.rgba[1], u)),
        Math.round(lerp(a.rgba[2], b.rgba[2], u)),
        Math.round(lerp(a.rgba[3], b.rgba[3], u)),
      ];
    }
  }
  return last.rgba;
}

function deltaToRgba(deltaM: number): [number, number, number, number] {
  if (Math.abs(deltaM) < 0.004) return [0, 0, 0, 0];
  if (deltaM < 0) {
    // Flood reduction -> emerald / teal
    const t = Math.min(1, Math.abs(deltaM) / 0.25);
    return [
      Math.round(lerp(52, 16, t)),
      Math.round(lerp(211, 185, t)),
      Math.round(lerp(153, 129, t)),
      Math.round(lerp(100, 220, t)),
    ];
  }
  // Depth increase -> rose / red
  const t = Math.min(1, deltaM / 0.25);
  return [244, 63, 94, Math.round(lerp(90, 210, t))];
}

/**
 * Renders a depth or delta grid (row 0 = north/top, col 0 = west/left) into an offscreen HTMLCanvasElement.
 */
export function renderGridToCanvas(
  grid: DepthGridData,
  mode: 'depth' | 'delta',
): HTMLCanvasElement {
  const canvas = document.createElement('canvas');
  canvas.width = grid.width;
  canvas.height = grid.height;
  const ctx = canvas.getContext('2d');
  if (!ctx) return canvas;

  const img = ctx.createImageData(grid.width, grid.height);
  const { data } = img;
  const { values } = grid;

  for (let i = 0; i < values.length; i++) {
    const [r, g, b, a] =
      mode === 'delta' ? deltaToRgba(values[i]) : depthToRgba(values[i]);
    const idx = i * 4;
    data[idx] = r;
    data[idx + 1] = g;
    data[idx + 2] = b;
    data[idx + 3] = a;
  }

  ctx.putImageData(img, 0, 0);
  return canvas;
}

/**
 * Creates a seamless 128x128 translucent wave/caustic crest tile for animated floodwater shimmer.
 */
export function createWaveTileCanvas(): HTMLCanvasElement {
  const size = 128;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  if (!ctx) return canvas;

  ctx.clearRect(0, 0, size, size);
  ctx.lineCap = 'round';

  // Crisp diagonal wave crests + specular highlights (wraps seamlessly at 128px)
  const strokes = [
    { x0: -16, y0: 24, x1: 48, y1: 10, w: 2.6, alpha: 0.75 },
    { x0: 44, y0: 46, x1: 112, y1: 30, w: 2.4, alpha: 0.7 },
    { x0: 104, y0: 24, x1: 168, y1: 10, w: 2.6, alpha: 0.75 },
    { x0: 10, y0: 84, x1: 74, y1: 72, w: 2.8, alpha: 0.78 },
    { x0: 76, y0: 106, x1: 142, y1: 92, w: 2.4, alpha: 0.7 },
    { x0: -52, y0: 106, x1: 14, y1: 92, w: 2.4, alpha: 0.7 },
  ];

  for (const s of strokes) {
    ctx.strokeStyle = `rgba(240, 249, 255, ${s.alpha})`;
    ctx.lineWidth = s.w;
    ctx.beginPath();
    ctx.moveTo(s.x0, s.y0);
    ctx.quadraticCurveTo((s.x0 + s.x1) * 0.5, s.y0 - 8, s.x1, s.y1);
    ctx.stroke();
  }

  const sparkles = [
    [22, 54, 11],
    [88, 18, 10],
    [106, 74, 12],
    [48, 114, 10],
  ];
  for (const [cx, cy, r] of sparkles) {
    const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
    g.addColorStop(0, 'rgba(224, 242, 254, 0.55)');
    g.addColorStop(1, 'rgba(186, 230, 253, 0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fill();
  }

  return canvas;
}

/**
 * Renders a depth or delta grid (row 0 = north/top, col 0 = west/left) into a PNG data URL
 * suitable for a MapLibre `image` source.
 */
export function renderGridToDataUrl(
  grid: DepthGridData,
  mode: 'depth' | 'delta',
): string {
  return renderGridToCanvas(grid, mode).toDataURL('image/png');
}
