import type {
  DrainageAreaGeoJsonCollection,
  DrainageAreasMeta,
  DrainageProfilesResponse,
  StormConfig,
  TraceRequest,
  TraceResponse,
} from '../types/contract';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim() || '';

function apiUrl(path: string): string {
  const clean = path.startsWith('/') ? path : `/${path}`;
  return API_BASE_URL ? `${API_BASE_URL}${clean}` : clean;
}

const DEFAULT_META: DrainageAreasMeta = {
  count: 282,
  geojson_url: 'data/citywide/areas/areas_4326.geojson',
  profiles_url: 'drainage-areas/profiles',
  id_field: 'area_id',
  storms: [
    '2010-06-27',
    '2011-08-09',
    '2012-07-15',
    '2012-07-31',
    '2012-08-10',
    '2013-05-29',
    '2013-07-07',
    '2014-06-25',
    '2017-05-05',
    '2018-08-07',
    '2019-07-17',
    '2024-07-16',
    '2024-08-17',
    '2026-09-02',
  ],
  design_storm: { total_mm: 80.0, duration_min: 120.0 },
};

export async function fetchDrainageAreasMeta(): Promise<DrainageAreasMeta> {
  try {
    const res = await fetch(apiUrl('/drainage-areas'));
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return (await res.json()) as DrainageAreasMeta;
  } catch {
    return DEFAULT_META;
  }
}

export async function fetchDrainageProfiles(): Promise<DrainageProfilesResponse> {
  try {
    const res = await fetch(apiUrl('/drainage-areas/profiles'));
    if (res.ok) {
      return (await res.json()) as DrainageProfilesResponse;
    }
  } catch {
    // Fall back to static JSON mounted under /data/citywide/areas/
  }
  const fallbackRes = await fetch(apiUrl('/data/citywide/areas/profiles.json'));
  if (!fallbackRes.ok) {
    throw new Error(`Failed to load drainage area profiles (HTTP ${fallbackRes.status})`);
  }
  return (await fallbackRes.json()) as DrainageProfilesResponse;
}

export async function fetchDrainageAreasGeoJson(
  geojsonUrl = DEFAULT_META.geojson_url,
): Promise<DrainageAreaGeoJsonCollection> {
  const path = geojsonUrl.startsWith('/') ? geojsonUrl : `/${geojsonUrl}`;
  const res = await fetch(apiUrl(path));
  if (!res.ok) {
    throw new Error(`Failed to load drainage area boundaries (HTTP ${res.status})`);
  }
  return (await res.json()) as DrainageAreaGeoJsonCollection;
}

export function buildTraceStormPayload(
  storm: StormConfig,
  availableStorms: string[],
): TraceRequest['storm'] {
  if (storm.preset_id?.startsWith('hist-')) {
    const rawDay = storm.preset_id.slice('hist-'.length);
    const mappedDay = rawDay === '2013-07-08' ? '2013-07-07' : rawDay;
    if (availableStorms.includes(mappedDay)) {
      return { historic: mappedDay };
    }
  }
  return {
    total_mm: storm.total_mm ?? 80,
    duration_h: storm.duration_h ?? 2,
    ...(storm.cell ? { cell: storm.cell } : {}),
  };
}

export async function runDrainageTrace(
  areaId: string,
  storm: StormConfig,
  availableStorms: string[],
  signal?: AbortSignal,
): Promise<TraceResponse> {
  const payload: TraceRequest = {
    storm: buildTraceStormPayload(storm, availableStorms),
    receivers: { area_id: areaId },
    top_roofs: 50,
    max_items: 1000,
  };

  const res = await fetch(apiUrl('/trace'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  });

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body?.detail) detail = body.detail;
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(`Contribution trace failed: ${detail}`);
  }

  return (await res.json()) as TraceResponse;
}
