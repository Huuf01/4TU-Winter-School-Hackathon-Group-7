import type {
  AreaManifest,
  BuildingGeoJsonFeature,
  DepthGridData,
  SimulateRequest,
  SimulateResponse,
  SimulationBundleResult,
} from '../types/contract';
import { runLocalSurrogate } from './localSurrogateEngine';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim() || '';

function apiUrl(path: string): string {
  const clean = path.startsWith('/') ? path : `/${path}`;
  return API_BASE_URL ? `${API_BASE_URL}${clean}` : clean;
}

async function fetchBinaryGrid(
  binUrl: string | null | undefined,
  shape: [number, number] | undefined,
): Promise<DepthGridData | null> {
  if (!binUrl || !shape || shape.length !== 2) return null;
  const [height, width] = shape;
  const res = await fetch(apiUrl(binUrl));
  if (!res.ok) return null;
  const buf = await res.arrayBuffer();
  const values = new Float32Array(buf);
  if (values.length !== width * height) return null;
  return { width, height, values };
}

export async function fetchAreaLayer<T>(
  area: string,
  layer: 'streets' | 'sewers',
): Promise<T | null> {
  try {
    const res = await fetch(apiUrl(`/areas/${area}/layers/${layer}`));
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  }
}

export async function runSimulation(
  request: SimulateRequest,
  manifest: AreaManifest,
  features: BuildingGeoJsonFeature[],
  preferLiveApi = true,
): Promise<SimulationBundleResult> {
  if (preferLiveApi) {
    try {
      const t0 = performance.now();
      const hasAnyAction =
        (request.measures?.length ?? 0) > 0 || (request.interventions?.length ?? 0) > 0;

      const baseReq: SimulateRequest = {
        ...request,
        measures: [],
        interventions: [],
      };
      const basePromise = fetch(apiUrl('/simulate'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(baseReq),
      });

      const curPromise = hasAnyAction
        ? fetch(apiUrl('/simulate'), {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(request),
          })
        : null;

      const baseRes = await basePromise;
      if (!baseRes.ok) throw new Error(`API ${baseRes.status}`);
      const baselineResponse = (await baseRes.json()) as SimulateResponse;

      let currentResponse = baselineResponse;
      if (curPromise) {
        const curRes = await curPromise;
        if (!curRes.ok) throw new Error(`API ${curRes.status}`);
        currentResponse = (await curRes.json()) as SimulateResponse;
      }

      const [liveBaseGrid, liveCurGrid, liveDeltaGrid] = await Promise.all([
        fetchBinaryGrid(baselineResponse.grid.max_depth_bin_url, baselineResponse.grid.shape),
        hasAnyAction
          ? fetchBinaryGrid(currentResponse.grid.max_depth_bin_url, currentResponse.grid.shape)
          : Promise.resolve(null),
        hasAnyAction
          ? fetchBinaryGrid(currentResponse.grid.delta_depth_bin_url, currentResponse.grid.shape)
          : Promise.resolve(null),
      ]);

      if (liveBaseGrid) {
        return {
          baselineResponse,
          currentResponse,
          baselineGrid: liveBaseGrid,
          currentGrid: liveCurGrid ?? liveBaseGrid,
          deltaGrid: liveDeltaGrid,
          engineMode: 'live-api',
          runtimeMs: Math.round(performance.now() - t0),
        };
      }

      // Fallback grid only if binary endpoint wasn't returned
      const surrogate = runLocalSurrogate(request, manifest, features);
      return {
        baselineResponse,
        currentResponse,
        baselineGrid: surrogate.baselineGrid,
        currentGrid: surrogate.currentGrid,
        deltaGrid: surrogate.deltaGrid,
        engineMode: 'live-api',
        runtimeMs: Math.round(performance.now() - t0),
      };
    } catch {
      // Fallback cleanly to deterministic in-browser surrogate
    }
  }

  return runLocalSurrogate(request, manifest, features);
}
