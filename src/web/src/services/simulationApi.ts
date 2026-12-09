import type {
  AreaManifest,
  BuildingGeoJsonFeature,
  SimulateRequest,
  SimulateResponse,
  SimulationBundleResult,
} from '../types/contract';
import { runLocalSurrogate } from './localSurrogateEngine';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim() || '';

export async function runSimulation(
  request: SimulateRequest,
  manifest: AreaManifest,
  features: BuildingGeoJsonFeature[],
  preferLiveApi = Boolean(API_BASE_URL),
): Promise<SimulationBundleResult> {
  if (preferLiveApi && API_BASE_URL) {
    try {
      const t0 = performance.now();
      const basePromise = fetch(`${API_BASE_URL}/simulate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...request, measures: [] }),
      });
      const curPromise =
        request.measures && request.measures.length > 0
          ? fetch(`${API_BASE_URL}/simulate`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(request),
            })
          : null;

      const baseRes = await basePromise;
      if (!baseRes.ok) throw new Error(`API ${baseRes.status}`);
      const baselineResponse = (await baseRes.json()) as SimulateResponse;
      const currentResponse = curPromise
        ? ((await (await curPromise).json()) as SimulateResponse)
        : baselineResponse;

      // Also build grids via surrogate if live GeoTIFF decoding isn't wired yet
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
