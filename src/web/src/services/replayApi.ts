/**
 * Stage 2 replay (GRO-18): the stored replay of a recorded storm in 5-minute steps.
 * Live route first (POST /replay, GET /replay/sensors); if the API is not reachable the same
 * stored files are read from the /data mount (data/live_triage/<area>/). Nothing is computed here.
 */
import type { ReplayResponse, ReplayScenario, ReplaySensorsResponse } from '../types/replay';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim() || '';

function apiUrl(path: string): string {
  const clean = path.startsWith('/') ? path : `/${path}`;
  return API_BASE_URL ? `${API_BASE_URL}${clean}` : clean;
}

export const REPLAY_STORM = '2024-07-16';
export const REPLAY_STORM_LABEL = '16 July 2024';
/** Areas with stored replays (GET /replay/options: areas_with_stored_replays). */
export const REPLAY_BUNDLES = ['da036', 'da272'];
export const REPLAY_NOTE = 'Replay of recorded rain, not live data. Model estimates.';

export async function fetchReplay(
  bundle: string,
  scenario: ReplayScenario,
  signal?: AbortSignal,
): Promise<ReplayResponse> {
  try {
    const res = await fetch(apiUrl('/replay'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ area: bundle, storm: REPLAY_STORM, scenario, start: 'wet', ids: true }),
      signal,
    });
    if (res.ok) return (await res.json()) as ReplayResponse;
  } catch (err) {
    if (signal?.aborted) throw err;
    // fall through to the stored file
  }
  const res = await fetch(
    apiUrl(`/data/live_triage/${bundle}/replay_${scenario}_wet_${REPLAY_STORM}.json`),
    { signal },
  );
  if (!res.ok) throw new Error(`No stored replay for ${bundle} (${scenario})`);
  return (await res.json()) as ReplayResponse;
}

export async function fetchReplaySensors(
  bundle: string,
  signal?: AbortSignal,
): Promise<ReplaySensorsResponse | null> {
  try {
    const res = await fetch(apiUrl(`/replay/sensors?area=${bundle}&storm=${REPLAY_STORM}`), { signal });
    if (res.ok) return (await res.json()) as ReplaySensorsResponse;
  } catch (err) {
    if (signal?.aborted) throw err;
  }
  try {
    const res = await fetch(apiUrl(`/data/live_triage/${bundle}/sensors_${REPLAY_STORM}.json`), { signal });
    if (res.ok) return (await res.json()) as ReplaySensorsResponse;
  } catch {
    // no sensors for this area
  }
  return null;
}

/**
 * Synthetic sensor readings for the replay with roofs and street measures. Not part of the stage 2 data: computed
 * for the viewer copy with the functions of live_triage (src/web/scripts/build_sensors_with_measures.py).
 */
export async function fetchReplaySensorsWithMeasures(
  bundle: string,
  signal?: AbortSignal,
): Promise<ReplaySensorsResponse | null> {
  try {
    const res = await fetch(`/synthetic-sensors/sensors_${bundle}_passive_street_${REPLAY_STORM}.json`, { signal });
    if (res.ok) return (await res.json()) as ReplaySensorsResponse;
  } catch (err) {
    if (signal?.aborted) throw err;
  }
  return null;
}

/** "2024-07-16T11:05" -> "11:05" */
export function clock(t: string): string {
  return t.slice(11, 16);
}
