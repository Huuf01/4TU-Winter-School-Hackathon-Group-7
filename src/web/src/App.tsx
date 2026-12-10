import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { BlackoutIndicator } from './components/BlackoutIndicator';
import { BuildingDetailCard } from './components/BuildingDetailCard';
import { DrainageAreaProfileCard } from './components/DrainageAreaProfileCard';
import {
  DrainageAreasPanel,
  TOP_3_AREA_IDS,
  bundleForAreaId,
} from './components/DrainageAreasPanel';
import { GpuDatacenterPanel } from './components/GpuDatacenterPanel';
import { KpiBar } from './components/KpiBar';
import { ModeMenu } from './components/ModeMenu';
import { MapView, type CameraRequest } from './components/MapView';
import { OfflineDataCard } from './components/OfflineDataCard';
import { ReplayActionCard } from './components/ReplayActionCard';
import { ReplaySensorCard } from './components/ReplaySensorCard';
import { ReplayTimeline } from './components/ReplayTimeline';
import { SewerDetailCard } from './components/SewerDetailCard';
import { StormControlPanel } from './components/StormControlPanel';
import { StreetDetailCard } from './components/StreetDetailCard';
import { WeatherOverlay } from './components/WeatherOverlay';
import { HISTORICAL_PRESETS } from './services/localSurrogateEngine';
import { featureCentroid, gpuBldgIdForArea, gpuDatacenterState } from './services/gpuDatacenter';
import {
  fetchDrainageAreasGeoJson,
  fetchDrainageAreasMeta,
  fetchDrainageProfiles,
  runDrainageTrace,
} from './services/drainageAreasApi';
import {
  REPLAY_BUNDLES,
  REPLAY_STORM_LABEL,
  clock,
  fetchReplay,
  fetchReplaySensors,
  fetchReplaySensorsWithMeasures,
} from './services/replayApi';
import { fetchAreaLayer, runSimulation } from './services/simulationApi';
import { HIGHVIEW_BASIN_VOLUME_M3, HIGHVIEW_PARK_ID } from './utils/costCatalog';
import type {
  AreaManifest,
  BuildingGeoJsonCollection,
  BuildingResult,
  DrainageAreaGeoJsonCollection,
  DrainageAreaProfile,
  DrainageAreasMeta,
  DrainageReference,
  HyetographType,
  MeasureType,
  PipeResult,
  SelectedIntervention,
  SewerGeoJsonCollection,
  SimulateRequest,
  SimulationBundleResult,
  StormConfig,
  StreetGeoJsonCollection,
  TraceResponse,
  ViewMode,
} from './types/contract';
import type {
  ReplayMapState,
  ReplayResponse,
  ReplayScenario,
  ReplaySensorsResponse,
} from './types/replay';

// Stage 2: stable empty inputs for the map while the replay runs
const NO_BUILDING_RESULTS = new Map<string, BuildingResult>();
const NO_STAGED_MEASURES: Record<string, MeasureType> = {};
const REPLAY_SCENARIO_LABEL: Partial<Record<ReplayScenario, string>> = {
  none: 'No measures',
  passive_street: 'Passive roofs + street measures',
};
const REPLAY_STEP_MS = 700;

export default function App() {
  const [manifest, setManifest] = useState<AreaManifest | null>(null);
  const [buildingsGeoJson, setBuildingsGeoJson] = useState<BuildingGeoJsonCollection | null>(null);
  const [streetsGeoJson, setStreetsGeoJson] = useState<StreetGeoJsonCollection | null>(null);
  const [sewersGeoJson, setSewersGeoJson] = useState<SewerGeoJsonCollection | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Storm controls
  const [stormMode, setStormMode] = useState<'historical' | 'synthetic'>('historical');
  const [selectedPresetId, setSelectedPresetId] = useState<string>('hist-2024-07-16');
  const [syntheticTotalMm, setSyntheticTotalMm] = useState<number>(95);
  const [syntheticDurationH, setSyntheticDurationH] = useState<number>(2.0);
  const [syntheticHyetograph, setSyntheticHyetograph] = useState<HyetographType>('chicago');
  const [syntheticSpatialMode, setSyntheticSpatialMode] = useState<'uniform' | 'hotspot'>(
    'uniform',
  );
  const [syntheticHotspotXY, setSyntheticHotspotXY] = useState<[number, number]>([
    311700, 4833300,
  ]);
  const [syntheticRadiusM, setSyntheticRadiusM] = useState<number>(850);
  const [placingHotspot, setPlacingHotspot] = useState<boolean>(false);

  // Overlay & interventions state
  const [showSewerOverlay, setShowSewerOverlay] = useState<boolean>(false);
  const [weatherFxEnabled, setWeatherFxEnabled] = useState<boolean>(true);
  const [panelCollapsed, setPanelCollapsed] = useState<boolean>(false); // GRO-13
  const [stagedMeasures, setStagedMeasures] = useState<Record<string, MeasureType>>({});
  const [stagedStreetCorridors, setStagedStreetCorridors] = useState<Record<string, boolean>>({});
  const [stagedPipeTanks, setStagedPipeTanks] = useState<Record<string, boolean>>({});
  const [stagedPipeReliefs, setStagedPipeReliefs] = useState<Record<string, boolean>>({});
  const [highviewBasinEnabled, setHighviewBasinEnabled] = useState<boolean>(false);
  const [appliedActionsCount, setAppliedActionsCount] = useState<number>(0);

  const [simResult, setSimResult] = useState<SimulationBundleResult | null>(null);
  const [, setRunStorm] = useState<StormConfig | null>(null); // storm of the shown result
  const [isRunning, setIsRunning] = useState<boolean>(false);
  const [viewMode, setViewMode] = useState<ViewMode>('baseline');
  // GRO-4 Easter egg: GPU data centre mode, off by default
  const [gpuMode, setGpuMode] = useState<boolean>(false);
  // GRO-8: blackout mode (manual) and the browser's own online state
  const [blackoutMode, setBlackoutMode] = useState<boolean>(
    () => typeof localStorage !== 'undefined' && localStorage.getItem('blackoutMode') === '1',
  );
  useEffect(() => {
    localStorage.setItem('blackoutMode', blackoutMode ? '1' : '0');
  }, [blackoutMode]);
  const [browserOnline, setBrowserOnline] = useState<boolean>(
    typeof navigator === 'undefined' ? true : navigator.onLine,
  );
  useEffect(() => {
    const up = () => setBrowserOnline(true);
    const down = () => setBrowserOnline(false);
    window.addEventListener('online', up);
    window.addEventListener('offline', down);
    return () => {
      window.removeEventListener('online', up);
      window.removeEventListener('offline', down);
    };
  }, []);
  const offline = blackoutMode || !browserOnline;

  // Map selection state (mutually exclusive cards)
  const [selectedBldgId, setSelectedBldgId] = useState<string | null>(null);
  const [selectedStreetId, setSelectedStreetId] = useState<string | null>(null);
  const [selectedPipeId, setSelectedPipeId] = useState<string | null>(null);

  // GRO-14: Top 3 most affected drainage areas, source profiles & /trace
  const [activeAreaId, setActiveAreaId] = useState<string>(TOP_3_AREA_IDS[0]);
  const activeBundle = bundleForAreaId(activeAreaId);
  const [showAreaProfileCard, setShowAreaProfileCard] = useState<boolean>(true);
  const [showOfflineCard, setShowOfflineCard] = useState<boolean>(false);
  const [drainageMeta, setDrainageMeta] = useState<DrainageAreasMeta | null>(null);
  const [drainageProfiles, setDrainageProfiles] = useState<DrainageAreaProfile[]>([]);
  const [drainageReference, setDrainageReference] = useState<DrainageReference | null>(null);
  const [drainageLoading, setDrainageLoading] = useState<boolean>(false);
  const [drainageError, setDrainageError] = useState<string | null>(null);
  const [traceResult, setTraceResult] = useState<TraceResponse | null>(null);
  const [isTracing, setIsTracing] = useState<boolean>(false);
  const [traceError, setTraceError] = useState<string | null>(null);
  const [cameraRequest, setCameraRequest] = useState<CameraRequest | null>(null);
  // Stage 1: outlines of the 282 drainage areas, for the background layer
  const [cityAreasRaw, setCityAreasRaw] = useState<DrainageAreaGeoJsonCollection | null>(null);
  useEffect(() => {
    let cancelled = false;
    fetchDrainageAreasGeoJson()
      .then((g) => {
        if (!cancelled) setCityAreasRaw(g);
      })
      .catch(() => undefined); // the layer is optional
    return () => {
      cancelled = true;
    };
  }, []);

  // Stage 2 (GRO-18): replay of the recorded storm in 5-minute steps
  const [replayOn, setReplayOn] = useState<boolean>(false);
  const [replayScenario, setReplayScenario] = useState<ReplayScenario>('none');
  const [replayRuns, setReplayRuns] = useState<Partial<Record<ReplayScenario, ReplayResponse>>>({});
  const [replayIndex, setReplayIndex] = useState<number>(0);
  const [replayPlaying, setReplayPlaying] = useState<boolean>(false);
  const [replayError, setReplayError] = useState<string | null>(null);
  const [showReplayCard, setShowReplayCard] = useState<boolean>(true);
  const [replaySensorsNone, setReplaySensorsNone] = useState<ReplaySensorsResponse | null>(null);
  const [replaySensorsStreet, setReplaySensorsStreet] = useState<ReplaySensorsResponse | null>(null);
  const [selectedSensorId, setSelectedSensorId] = useState<string | null>(null);
  const replayAvailable = REPLAY_BUNDLES.includes(activeBundle);
  const sewerOverlayBeforeReplay = useRef<boolean | null>(null);
  // leaving the replay puts the sewer overlay back as it was before
  useEffect(() => {
    if (!replayOn && sewerOverlayBeforeReplay.current !== null) {
      setShowSewerOverlay(sewerOverlayBeforeReplay.current);
      sewerOverlayBeforeReplay.current = null;
    }
  }, [replayOn]);

  // the replay belongs to one area: leave it when the area changes
  useEffect(() => {
    setReplayOn(false);
    setReplayPlaying(false);
    setReplayRuns({});
    setReplayIndex(0);
    setReplayError(null);
    setReplaySensorsNone(null);
    setReplaySensorsStreet(null);
    setSelectedSensorId(null);
  }, [activeBundle]);

  // load the stored replays of the area once the tab is opened: without measures and the solution
  useEffect(() => {
    if (!replayOn || !replayAvailable) return;
    const controller = new AbortController();
    setReplayError(null);
    Promise.all([
      fetchReplay(activeBundle, 'none', controller.signal),
      fetchReplay(activeBundle, 'passive_street', controller.signal),
    ])
      .then(([none, passiveStreet]) => {
        if (!controller.signal.aborted) setReplayRuns({ none, passive_street: passiveStreet });
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setReplayError(err instanceof Error ? err.message : 'The replay could not be loaded');
        }
      });
    fetchReplaySensors(activeBundle, controller.signal)
      .then((s) => {
        if (!controller.signal.aborted) setReplaySensorsNone(s);
      })
      .catch(() => undefined);
    fetchReplaySensorsWithMeasures(activeBundle, controller.signal)
      .then((s) => {
        if (!controller.signal.aborted) setReplaySensorsStreet(s);
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [replayOn, replayAvailable, activeBundle]);

  const replayRun = replayOn ? replayRuns[replayScenario] ?? null : null;
  // the sensor readings that belong to the scenario shown
  const replaySensors = replayScenario === 'none' ? replaySensorsNone : replaySensorsStreet;
  const replayStepCount = replayRun?.steps.length ?? 0;
  const replayStep = replayRun?.steps[Math.min(replayIndex, replayStepCount - 1)] ?? null;
  const replayBaseStep = replayOn ? replayRuns.none?.steps[replayIndex] ?? null : null;

  useEffect(() => {
    if (!replayPlaying || replayStepCount === 0) return;
    const id = window.setInterval(() => {
      setReplayIndex((i) => {
        if (i >= replayStepCount - 1) {
          setReplayPlaying(false);
          return i;
        }
        return i + 1;
      });
    }, REPLAY_STEP_MS);
    return () => window.clearInterval(id);
  }, [replayPlaying, replayStepCount]);

  // Load active area bundle assets + street/sewer layers whenever activeAreaId changes
  useEffect(() => {
    let cancelled = false;
    setLoadError(null);
    async function loadAssets() {
      try {
        const [manifestRes, buildingsRes, streetsRes, sewersRes] = await Promise.all([
          fetch(`/data/${activeBundle}/manifest.json`),
          fetch(`/data/${activeBundle}/web/buildings_4326.geojson`),
          fetchAreaLayer<StreetGeoJsonCollection>(activeBundle, 'streets'),
          fetchAreaLayer<SewerGeoJsonCollection>(activeBundle, 'sewers'),
        ]);
        if (!manifestRes.ok || !buildingsRes.ok) {
          throw new Error(`Failed to load ${activeBundle} geospatial bundle`);
        }
        const manifestData = (await manifestRes.json()) as AreaManifest;
        const buildingsData = (await buildingsRes.json()) as BuildingGeoJsonCollection;
        if (!cancelled) {
          setManifest(manifestData);
          setBuildingsGeoJson(buildingsData);
          setStreetsGeoJson(streetsRes);
          setSewersGeoJson(sewersRes);
          setSimResult(null);
          setStagedMeasures({});
          setStagedStreetCorridors({});
          setStagedPipeTanks({});
          setStagedPipeReliefs({});
          setHighviewBasinEnabled(false);
          setAppliedActionsCount(0);
          setSelectedBldgId(null);
          setSelectedStreetId(null);
          setSelectedPipeId(null);
          setViewMode('baseline');
          const [minX, minY, maxX, maxY] = manifestData.bbox;
          setSyntheticHotspotXY([(minX + maxX) / 2, (minY + maxY) / 2]);
          setCameraRequest({ kind: 'bundle', nonce: Date.now() });
        }
      } catch (err) {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : 'Unknown asset loading error');
        }
      }
    }
    void loadAssets();
    return () => {
      cancelled = true;
    };
  }, [activeBundle]);

  const buildStormConfig = useCallback((): StormConfig => {
    if (stormMode === 'historical') {
      const preset =
        HISTORICAL_PRESETS.find((p) => p.id === selectedPresetId) ?? HISTORICAL_PRESETS[0];
      return {
        preset_id: preset.id === 'hist-2005-08-19' ? undefined : preset.id,
        total_mm: preset.total_mm,
        duration_h: preset.duration_h,
        hyetograph: preset.hyetograph,
        cell: activeBundle === 'area1' && preset.hotspot ? { ...preset.hotspot } : undefined,
      };
    }
    return {
      total_mm: syntheticTotalMm,
      duration_h: syntheticDurationH,
      hyetograph: syntheticHyetograph,
      cell:
        syntheticSpatialMode === 'hotspot'
          ? { centre_xy: syntheticHotspotXY, radius_m: syntheticRadiusM }
          : undefined,
    };
  }, [
    stormMode,
    selectedPresetId,
    activeBundle,
    syntheticTotalMm,
    syntheticDurationH,
    syntheticHyetograph,
    syntheticSpatialMode,
    syntheticHotspotXY,
    syntheticRadiusM,
  ]);

  const buildInterventionsArray = useCallback(
    (
      corridors: Record<string, boolean>,
      tanks: Record<string, boolean>,
      reliefs: Record<string, boolean>,
      basinOn: boolean,
    ): SelectedIntervention[] => {
      const list: SelectedIntervention[] = [];
      for (const [sid, active] of Object.entries(corridors)) {
        if (active) list.push({ type: 'green_infiltration_corridor', street_id: sid });
      }
      for (const [pid, active] of Object.entries(tanks)) {
        if (active) list.push({ type: 'underground_tank', pipe_id: pid });
      }
      for (const [pid, active] of Object.entries(reliefs)) {
        if (active) list.push({ type: 'sewer_relief', pipe_id: pid });
      }
      if (basinOn && activeBundle === 'da034') {
        list.push({
          type: 'underground_basin',
          park_id: HIGHVIEW_PARK_ID,
          volume_m3: HIGHVIEW_BASIN_VOLUME_M3,
        });
      }
      return list;
    },
    [activeBundle],
  );

  const executeSimulation = useCallback(
    async (
      stormOverride?: StormConfig,
      measuresOverride?: Record<string, MeasureType>,
      corridorsOverride?: Record<string, boolean>,
      tanksOverride?: Record<string, boolean>,
      reliefsOverride?: Record<string, boolean>,
      switchToWithMeasures = false,
      gpuOverride?: boolean,
      basinOverride?: boolean,
    ) => {
      if (!manifest || !buildingsGeoJson) return;
      setIsRunning(true);
      try {
        const activeMeasures = measuresOverride ?? stagedMeasures;
        const activeCorridors = corridorsOverride ?? stagedStreetCorridors;
        const activeTanks = tanksOverride ?? stagedPipeTanks;
        const activeReliefs = reliefsOverride ?? stagedPipeReliefs;
        const activeBasin = basinOverride ?? highviewBasinEnabled;

        const measureArray = Object.entries(activeMeasures).map(([bldg_id, type]) => ({
          bldg_id,
          type,
        }));
        const interventionArray = buildInterventionsArray(
          activeCorridors,
          activeTanks,
          activeReliefs,
          activeBasin,
        );
        const totalActions = measureArray.length + interventionArray.length;

        const req: SimulateRequest = {
          area: manifest.area,
          storm: stormOverride ?? buildStormConfig(),
          measures: measureArray,
          interventions: interventionArray,
          options: {
            sewer_capacity: true,
            return_grid: true,
            ...((gpuOverride ?? gpuMode) ? { gpu_datacenter: true } : {}),
          },
        };
        const res = await runSimulation(req, manifest, buildingsGeoJson.features);
        setSimResult(res);
        setRunStorm(req.storm);
        setAppliedActionsCount(totalActions);
        if (totalActions === 0) {
          setViewMode('baseline');
        } else if (switchToWithMeasures) {
          setViewMode('with_measures');
        }
      } finally {
        setIsRunning(false);
      }
    },
    [
      manifest,
      buildingsGeoJson,
      stagedMeasures,
      stagedStreetCorridors,
      stagedPipeTanks,
      stagedPipeReliefs,
      highviewBasinEnabled,
      buildStormConfig,
      buildInterventionsArray,
      gpuMode,
    ],
  );

  // Run initial baseline simulation as soon as the active bundle is loaded
  useEffect(() => {
    if (manifest && buildingsGeoJson && manifest.area === activeBundle && !simResult) {
      void executeSimulation(undefined, {}, {}, {}, {}, false);
    }
  }, [manifest, buildingsGeoJson, activeBundle, simResult, executeSimulation]);

  // the page title names the active area
  useEffect(() => {
    if (manifest?.name) document.title = `Toronto Cloudburst Resilience Sandbox — ${manifest.name}`;
  }, [manifest]);

  const handleStartReplay = () => {
    if (!replayAvailable) return;
    setReplayOn(true);
    setReplayPlaying(false);
    setPlacingHotspot(false);
    setSelectedBldgId(null);
    setSelectedStreetId(null);
    setSelectedPipeId(null);
    setShowAreaProfileCard(false);
    setShowOfflineCard(false);
    setShowReplayCard(true);
    if (!replayOn) sewerOverlayBeforeReplay.current = showSewerOverlay;
    setShowSewerOverlay(true);
  };

  const handleSelectPreset = (presetId: string) => {
    setSelectedPresetId(presetId);
    const preset = HISTORICAL_PRESETS.find((p) => p.id === presetId);
    if (preset) {
      void executeSimulation(
        {
          preset_id: preset.id === 'hist-2005-08-19' ? undefined : preset.id,
          total_mm: preset.total_mm,
          duration_h: preset.duration_h,
          hyetograph: preset.hyetograph,
          cell: activeBundle === 'area1' && preset.hotspot ? { ...preset.hotspot } : undefined,
        },
        stagedMeasures,
        stagedStreetCorridors,
        stagedPipeTanks,
        stagedPipeReliefs,
        appliedActionsCount > 0,
      );
    }
  };

  const handleChangeStormMode = (mode: 'historical' | 'synthetic') => {
    setReplayOn(false);
    setReplayPlaying(false);
    setStormMode(mode);
    setPlacingHotspot(false);
    if (mode === 'historical') {
      const preset =
        HISTORICAL_PRESETS.find((p) => p.id === selectedPresetId) ?? HISTORICAL_PRESETS[0];
      void executeSimulation(
        {
          preset_id: preset.id === 'hist-2005-08-19' ? undefined : preset.id,
          total_mm: preset.total_mm,
          duration_h: preset.duration_h,
          hyetograph: preset.hyetograph,
          cell: activeBundle === 'area1' && preset.hotspot ? { ...preset.hotspot } : undefined,
        },
        stagedMeasures,
        stagedStreetCorridors,
        stagedPipeTanks,
        stagedPipeReliefs,
        appliedActionsCount > 0,
      );
    } else {
      void executeSimulation(
        {
          total_mm: syntheticTotalMm,
          duration_h: syntheticDurationH,
          hyetograph: syntheticHyetograph,
          cell:
            syntheticSpatialMode === 'hotspot'
              ? { centre_xy: syntheticHotspotXY, radius_m: syntheticRadiusM }
              : undefined,
        },
        stagedMeasures,
        stagedStreetCorridors,
        stagedPipeTanks,
        stagedPipeReliefs,
        appliedActionsCount > 0,
      );
    }
  };

  const handlePlaceHotspot = (centreXY: [number, number]) => {
    setSyntheticHotspotXY(centreXY);
    setPlacingHotspot(false);
    setSyntheticSpatialMode('hotspot');
    setStormMode('synthetic');
    void executeSimulation(
      {
        total_mm: syntheticTotalMm,
        duration_h: syntheticDurationH,
        hyetograph: syntheticHyetograph,
        cell: { centre_xy: centreXY, radius_m: syntheticRadiusM },
      },
      stagedMeasures,
      stagedStreetCorridors,
      stagedPipeTanks,
      stagedPipeReliefs,
      appliedActionsCount > 0,
    );
  };

  const handleSelectBuilding = (bldgId: string | null) => {
    setSelectedBldgId(bldgId);
    if (bldgId) {
      setSelectedSensorId(null);
      setSelectedStreetId(null);
      setSelectedPipeId(null);
      setShowAreaProfileCard(false);
      setShowOfflineCard(false);
    }
  };

  const handleSelectStreet = (streetId: string | null) => {
    setSelectedStreetId(streetId);
    if (streetId) {
      setSelectedSensorId(null);
      setSelectedBldgId(null);
      setSelectedPipeId(null);
      setShowAreaProfileCard(false);
      setShowOfflineCard(false);
    }
  };

  const handleSelectPipe = (pipeId: string | null) => {
    setSelectedPipeId(pipeId);
    if (pipeId) {
      setSelectedSensorId(null);
      setSelectedBldgId(null);
      setSelectedStreetId(null);
      setShowAreaProfileCard(false);
      setShowOfflineCard(false);
    }
  };

  const handleSelectTopArea = useCallback(
    (areaId: string | null) => {
      if (!areaId || !TOP_3_AREA_IDS.includes(areaId)) return;
      setSelectedBldgId(null);
      setSelectedStreetId(null);
      setSelectedPipeId(null);
      setShowOfflineCard(false);
      setShowAreaProfileCard(true);
      if (areaId === activeAreaId) {
        setCameraRequest({ kind: 'bundle', nonce: Date.now() });
      } else {
        setActiveAreaId(areaId);
      }
    },
    [activeAreaId],
  );

  // Load Top 3 drainage profiles once on mount
  useEffect(() => {
    let cancelled = false;
    setDrainageLoading(true);
    setDrainageError(null);

    async function loadDrainageData() {
      try {
        const [meta, profilesRes] = await Promise.all([
          fetchDrainageAreasMeta(),
          fetchDrainageProfiles(),
        ]);
        if (!cancelled) {
          setDrainageMeta(meta);
          setDrainageProfiles(profilesRes.areas);
          setDrainageReference(profilesRes.reference);
        }
      } catch (err) {
        if (!cancelled) {
          setDrainageError(
            err instanceof Error ? err.message : 'Failed to load drainage area profiles',
          );
        }
      } finally {
        if (!cancelled) {
          setDrainageLoading(false);
        }
      }
    }

    void loadDrainageData();
    return () => {
      cancelled = true;
    };
  }, []);

  // Run POST /trace whenever activeAreaId or active storm changes
  const activeTraceStorm = useMemo(() => buildStormConfig(), [buildStormConfig]);
  useEffect(() => {
    const controller = new AbortController();
    setIsTracing(true);
    setTraceError(null);

    runDrainageTrace(
      activeAreaId,
      activeTraceStorm,
      drainageMeta?.storms ?? [],
      controller.signal,
    )
      .then((res) => {
        if (!controller.signal.aborted) {
          setTraceResult(res);
          setIsTracing(false);
        }
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setTraceError(err instanceof Error ? err.message : 'Trace request failed');
          setIsTracing(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, [activeAreaId, activeTraceStorm, drainageMeta]);

  const drainageProfileMap = useMemo(() => {
    const map = new Map<string, DrainageAreaProfile>();
    for (const area of drainageProfiles) {
      map.set(area.area_id, area);
    }
    return map;
  }, [drainageProfiles]);

  const activeAreaProfile = drainageProfileMap.get(activeAreaId) ?? null;

  // Stage 1: the outlines joined to the profiles' risk score; study areas and the active one marked
  const cityAreas = useMemo<GeoJSON.FeatureCollection | null>(() => {
    if (!cityAreasRaw) return null;
    return {
      type: 'FeatureCollection',
      features: cityAreasRaw.features.map((f) => ({
        type: 'Feature' as const,
        geometry: f.geometry as GeoJSON.Geometry,
        properties: {
          area_id: f.properties.area_id,
          name: f.properties.name,
          risk_score: drainageProfileMap.get(f.properties.area_id)?.risk_score ?? null,
          study: TOP_3_AREA_IDS.includes(f.properties.area_id),
          active: f.properties.area_id === activeAreaId,
        },
      })),
    };
  }, [cityAreasRaw, drainageProfileMap, activeAreaId]);

  // name of the trunk sewer (or 'outfall') the active area drains to, from the areas file
  const activeDrainsTo = useMemo(
    () => cityAreasRaw?.features.find((f) => f.properties.area_id === activeAreaId)?.properties.drains_to ?? null,
    [cityAreasRaw, activeAreaId],
  );

  const handleShowCity = () => {
    const pts = drainageProfiles.filter((a) => a.lon != null && a.lat != null);
    if (pts.length === 0) return;
    setCameraRequest({
      kind: 'city',
      nonce: Date.now(),
      bounds: [
        Math.min(...pts.map((a) => a.lon)),
        Math.min(...pts.map((a) => a.lat)),
        Math.max(...pts.map((a) => a.lon)),
        Math.max(...pts.map((a) => a.lat)),
      ],
    });
  };

  const handleSelectBuildingMeasure = (bldgId: string, measure: MeasureType | null) => {
    setStagedMeasures((prev) => {
      const next = { ...prev };
      if (measure === null) {
        delete next[bldgId];
      } else {
        next[bldgId] = measure;
      }
      return next;
    });
  };

  const handleToggleStreetCorridor = (streetId: string) => {
    setStagedStreetCorridors((prev) => ({ ...prev, [streetId]: !prev[streetId] }));
  };

  const handleTogglePipeTank = (pipeId: string) => {
    setStagedPipeTanks((prev) => ({ ...prev, [pipeId]: !prev[pipeId] }));
  };

  const handleTogglePipeRelief = (pipeId: string) => {
    setStagedPipeReliefs((prev) => ({ ...prev, [pipeId]: !prev[pipeId] }));
  };

  const pickRoofMeasures = (includeCisterns: boolean): Record<string, MeasureType> => {
    if (!simResult) return {};
    const pref: MeasureType[] = includeCisterns
      ? ['blue_green_roof', 'blue_roof', 'extensive_green_roof', 'cistern_disconnection']
      : ['blue_green_roof', 'blue_roof', 'extensive_green_roof'];
    const next: Record<string, MeasureType> = {};
    for (const b of simResult.baselineResponse.buildings) {
      const m = pref.find((t) => b.eligible_measures.includes(t));
      if (m) next[b.bldg_id] = m;
    }
    return next;
  };

  const pickOverloadedSewerInterventions = (): {
    tanks: Record<string, boolean>;
    reliefs: Record<string, boolean>;
  } => {
    const tanks: Record<string, boolean> = {};
    const reliefs: Record<string, boolean> = {};
    const statusPriority: Record<string, number> = {
      surcharged: 3,
      inlets_full: 2,
      high: 1,
      ok: 0,
    };
    const topPipes = (simResult?.baselineResponse.pipes ?? [])
      .filter((p) => p.status !== 'not_modelled')
      .sort((a, b) => {
        const pDiff = (statusPriority[b.status] ?? 0) - (statusPriority[a.status] ?? 0);
        if (pDiff !== 0) return pDiff;
        return (
          Math.max(b.load_ratio ?? 0, b.inlet_ratio ?? 0) -
          Math.max(a.load_ratio ?? 0, a.inlet_ratio ?? 0)
        );
      })
      .slice(0, 25);
    for (const p of topPipes) {
      tanks[p.pipe_id] = true;
      reliefs[p.pipe_id] = true;
    }
    return { tanks, reliefs };
  };

  const handleApplyFlatRoofsPreset = () => {
    if (!simResult) return;
    const nextMeasures = pickRoofMeasures(false);
    setStagedMeasures(nextMeasures);
    setStagedStreetCorridors({});
    setStagedPipeTanks({});
    setStagedPipeReliefs({});
    setHighviewBasinEnabled(false);
    void executeSimulation(undefined, nextMeasures, {}, {}, {}, true, undefined, false);
  };

  const handleApplySewersPreset = () => {
    if (!simResult) return;
    const { tanks, reliefs } = pickOverloadedSewerInterventions();
    setStagedMeasures({});
    setStagedStreetCorridors({});
    setStagedPipeTanks(tanks);
    setStagedPipeReliefs(reliefs);
    setHighviewBasinEnabled(false);
    setShowSewerOverlay(true);
    void executeSimulation(undefined, {}, {}, tanks, reliefs, true, undefined, false);
  };

  const handleApplyDistrictPackagePreset = () => {
    if (!simResult) return;
    const nextMeasures = pickRoofMeasures(true);

    const nextCorridors: Record<string, boolean> = {};
    const topStreets = [...(streetsGeoJson?.features ?? [])]
      .sort((a, b) => (b.properties.length_m ?? 0) - (a.properties.length_m ?? 0))
      .slice(0, 30);
    for (const f of topStreets) {
      nextCorridors[String(f.properties.street_id)] = true;
    }

    const { tanks, reliefs } = pickOverloadedSewerInterventions();
    const enableBasin = activeBundle === 'da034';

    setStagedMeasures(nextMeasures);
    setStagedStreetCorridors(nextCorridors);
    setStagedPipeTanks(tanks);
    setStagedPipeReliefs(reliefs);
    setHighviewBasinEnabled(enableBasin);
    void executeSimulation(
      undefined,
      nextMeasures,
      nextCorridors,
      tanks,
      reliefs,
      true,
      undefined,
      enableBasin,
    );
  };

  const handleToggleHighviewBasin = () => {
    const next = !highviewBasinEnabled;
    setHighviewBasinEnabled(next);
    if (next) setShowSewerOverlay(true);
    void executeSimulation(
      undefined,
      stagedMeasures,
      stagedStreetCorridors,
      stagedPipeTanks,
      stagedPipeReliefs,
      next,
      undefined,
      next,
    );
  };

  const handleClearMeasures = () => {
    setStagedMeasures({});
    setStagedStreetCorridors({});
    setStagedPipeTanks({});
    setStagedPipeReliefs({});
    setHighviewBasinEnabled(false);
    void executeSimulation(undefined, {}, {}, {}, {}, false, undefined, false);
  };

  // Lookup maps for active & baseline building results
  const baselineBuildingMap = useMemo(() => {
    const map = new Map<string, BuildingResult>();
    if (simResult) {
      for (const b of simResult.baselineResponse.buildings) {
        map.set(b.bldg_id, b);
      }
    }
    return map;
  }, [simResult]);

  const currentBuildingMap = useMemo(() => {
    const map = new Map<string, BuildingResult>();
    if (simResult) {
      for (const b of simResult.currentResponse.buildings) {
        map.set(b.bldg_id, b);
      }
    }
    return map;
  }, [simResult]);

  const activeBuildingResults =
    viewMode === 'baseline' || appliedActionsCount === 0
      ? baselineBuildingMap
      : currentBuildingMap;

  // Lookup maps for active & baseline pipe results
  const baselinePipeMap = useMemo(() => {
    const map = new Map<string, PipeResult>();
    if (simResult?.baselineResponse.pipes) {
      for (const p of simResult.baselineResponse.pipes) {
        map.set(p.pipe_id, p);
      }
    }
    return map;
  }, [simResult]);

  const currentPipeMap = useMemo(() => {
    const map = new Map<string, PipeResult>();
    if (simResult?.currentResponse.pipes) {
      for (const p of simResult.currentResponse.pipes) {
        map.set(p.pipe_id, p);
      }
    }
    return map;
  }, [simResult]);

  const activePipeResults =
    viewMode === 'baseline' || appliedActionsCount === 0 ? baselinePipeMap : currentPipeMap;

  // Stage 2: what the map shows at the replay step. Pipes over capacity now use the overlay's
  // "surcharged" colour, pipes whose street inlets are full ("clear first") the "inlets full" colour.
  const replayMapState = useMemo<ReplayMapState | null>(() => {
    if (!replayOn) return null;
    // the synthetic sensors were generated from the replay without measures: shown with it only
    const sensorStep = replayStep ? replaySensors?.steps[replayIndex] : undefined;
    return {
      atRiskNow: new Set(replayStep?.ids?.at_risk_now ?? []),
      atRiskWithinHour: new Set(replayStep?.ids?.at_risk_within_hour ?? []),
      sensors: sensorStep
        ? (replaySensors?.sensors ?? []).map((s) => ({
            id: s.id,
            lonLat: [s.lon, s.lat] as [number, number],
            level: sensorStep.readings[s.id] ?? null,
            alert: Boolean(s.alert_at && sensorStep.t >= s.alert_at),
          }))
        : [],
    };
  }, [replayOn, replayStep, replaySensors, replayIndex]);

  const replayPipeResults = useMemo(() => {
    const map = new Map<string, PipeResult>();
    if (!replayOn || !replayStep) return map;
    const over = new Set(replayStep.ids?.pipes_over_capacity ?? []);
    const inlets = new Map(
      replayStep.actions.inlets_to_clear_first.map((p) => [p.pipe_id, p.pipe_load_ratio]),
    );
    for (const f of sewersGeoJson?.features ?? []) {
      const pid = f.properties.pipe_id;
      const base = baselinePipeMap.get(pid);
      const isOver = over.has(pid);
      const inletLoad = inlets.get(pid);
      if (!base && !isOver && inletLoad === undefined) continue;
      map.set(pid, {
        pipe_id: pid,
        flow_type: base?.flow_type ?? f.properties.flow_type ?? null,
        combined_sewer: base?.combined_sewer ?? f.properties.flow_type === 'Combined',
        capacity_m3s: base?.capacity_m3s ?? 0,
        status: isOver
          ? 'surcharged'
          : inletLoad !== undefined
            ? 'inlets_full'
            : base?.status === 'not_modelled'
              ? 'not_modelled'
              : 'ok',
        load_ratio: !isOver && inletLoad !== undefined ? inletLoad : null,
        inlet_ratio: null,
      });
    }
    return map;
  }, [replayOn, replayStep, sewersGeoJson, baselinePipeMap]);

  const replayStreetMeasures = useMemo(() => {
    const corridors: Record<string, boolean> = {};
    const tanks: Record<string, boolean> = {};
    const reliefs: Record<string, boolean> = {};
    for (const m of replayRun?.street_measures ?? []) {
      if (m.type === 'green_infiltration_corridor' && m.street_id != null) corridors[String(m.street_id)] = true;
      if (m.type === 'underground_tank' && m.pipe_id) tanks[m.pipe_id] = true;
      if (m.type === 'sewer_relief' && m.pipe_id) reliefs[m.pipe_id] = true;
    }
    return { corridors, tanks, reliefs };
  }, [replayRun]);

  const activeKpis =
    viewMode === 'baseline' || appliedActionsCount === 0
      ? simResult?.baselineResponse.kpis
      : simResult?.currentResponse.kpis;

  const selectedFeature = useMemo(() => {
    if (!selectedBldgId || !buildingsGeoJson) return null;
    return buildingsGeoJson.features.find((f) => f.properties.bldg_id === selectedBldgId) ?? null;
  }, [selectedBldgId, buildingsGeoJson]);

  const selectedStreetFeature = useMemo(() => {
    if (!selectedStreetId || !streetsGeoJson) return null;
    return (
      streetsGeoJson.features.find((f) => String(f.properties.street_id) === selectedStreetId) ??
      null
    );
  }, [selectedStreetId, streetsGeoJson]);

  const selectedPipeFeature = useMemo(() => {
    if (!selectedPipeId || !sewersGeoJson) return null;
    return sewersGeoJson.features.find((f) => f.properties.pipe_id === selectedPipeId) ?? null;
  }, [selectedPipeId, sewersGeoJson]);

  const selectedBuildingResult = selectedBldgId
    ? currentBuildingMap.get(selectedBldgId) ?? baselineBuildingMap.get(selectedBldgId) ?? null
    : null;

  const totalStagedNow =
    Object.keys(stagedMeasures).length +
    Object.values(stagedStreetCorridors).filter(Boolean).length +
    Object.values(stagedPipeTanks).filter(Boolean).length +
    Object.values(stagedPipeReliefs).filter(Boolean).length +
    (highviewBasinEnabled && activeBundle === 'da034' ? 1 : 0);

  const activePreset =
    HISTORICAL_PRESETS.find((p) => p.id === selectedPresetId) ?? HISTORICAL_PRESETS[0];
  const activeStormRainMm = stormMode === 'historical' ? activePreset.total_mm : syntheticTotalMm;
  const activeStormDurationH =
    stormMode === 'historical' ? activePreset.duration_h : syntheticDurationH;

  // GRO-4: GPU data centre state for the view being shown
  const activeGpuBldgId = gpuBldgIdForArea(manifest?.area ?? activeBundle);
  const activeResponse =
    simResult &&
    (viewMode === 'baseline' || appliedActionsCount === 0
      ? simResult.baselineResponse
      : simResult.currentResponse);
  const gpuState = useMemo(
    () =>
      gpuDatacenterState(
        gpuMode,
        activeResponse,
        buildingsGeoJson?.features ?? [],
        buildStormConfig().duration_h ?? 1,
      ),
    [gpuMode, activeResponse, buildingsGeoJson, buildStormConfig],
  );
  const gpuSite = useMemo(() => {
    if (!gpuMode || !buildingsGeoJson) return null;
    const f = buildingsGeoJson.features.find((x) => x.properties.bldg_id === activeGpuBldgId);
    if (!f) return null;
    return {
      lonLat: featureCentroid(f),
      roofHeightM: f.properties.height_avg_m ?? 10,
      label: 'GPU Data Center · Critical Compute',
    };
  }, [gpuMode, buildingsGeoJson, activeGpuBldgId]);

  const handleToggleGpu = () => {
    const next = !gpuMode;
    setGpuMode(next);
    if (next && buildingsGeoJson) {
      setSelectedBldgId(activeGpuBldgId);
      setSelectedStreetId(null);
      setSelectedPipeId(null);
      setShowAreaProfileCard(false);
      setShowOfflineCard(false);
    }
    if (!next && selectedBldgId === activeGpuBldgId) setSelectedBldgId(null);
    void executeSimulation(
      undefined,
      stagedMeasures,
      stagedStreetCorridors,
      stagedPipeTanks,
      stagedPipeReliefs,
      appliedActionsCount > 0,
      next,
    );
  };

  const handleApplyGpuRecommendation = () => {
    const rec = gpuState?.recommendation;
    if (!rec) return;
    const next = { ...stagedMeasures };
    for (const m of rec.measures) next[m.bldg_id] = m.type;
    setStagedMeasures(next);
    void executeSimulation(
      undefined,
      next,
      stagedStreetCorridors,
      stagedPipeTanks,
      stagedPipeReliefs,
      true,
    );
  };

  if (loadError) {
    return (
      <div
        style={{
          height: '100vh',
          display: 'grid',
          placeItems: 'center',
          color: '#fca5a5',
          padding: 24,
        }}
      >
        <div>
          <h2>Failed to load the area bundle ({activeBundle})</h2>
          <p>{loadError}</p>
        </div>
      </div>
    );
  }

  if (!manifest || !buildingsGeoJson) {
    return (
      <div
        style={{
          height: '100vh',
          display: 'grid',
          placeItems: 'center',
          color: '#94a3b8',
        }}
      >
        Loading 3D buildings &amp; terrain of the area…
      </div>
    );
  }

  return (
    <main className={`app-shell ${panelCollapsed ? 'panel-collapsed' : ''} ${replayOn ? 'replay-on' : ''}`}>
      <MapView
        manifest={manifest}
        buildingsGeoJson={buildingsGeoJson}
        streetsGeoJson={streetsGeoJson}
        sewersGeoJson={sewersGeoJson}
        activeBuildingResults={replayOn ? NO_BUILDING_RESULTS : activeBuildingResults}
        activePipeResults={replayOn ? replayPipeResults : activePipeResults}
        baselineGrid={replayOn ? null : simResult?.baselineGrid ?? null}
        currentGrid={replayOn ? null : simResult?.currentGrid ?? null}
        deltaGrid={replayOn ? null : simResult?.deltaGrid ?? null}
        viewMode={replayOn ? 'baseline' : viewMode}
        showSewerOverlay={showSewerOverlay}
        weatherFxEnabled={weatherFxEnabled}
        stagedMeasures={replayOn ? NO_STAGED_MEASURES : stagedMeasures}
        stagedStreetCorridors={replayOn ? replayStreetMeasures.corridors : stagedStreetCorridors}
        stagedPipeTanks={replayOn ? replayStreetMeasures.tanks : stagedPipeTanks}
        stagedPipeReliefs={replayOn ? replayStreetMeasures.reliefs : stagedPipeReliefs}
        replay={replayMapState}
        cityAreas={cityAreas}
        activeAreaId={activeAreaId}
        drainsTo={activeDrainsTo}
        onSelectArea={handleSelectTopArea}
        onSelectSensor={(id) => {
          setSelectedBldgId(null);
          setSelectedStreetId(null);
          setSelectedPipeId(null);
          setShowAreaProfileCard(false);
          setSelectedSensorId(id);
        }}
        selectedBldgId={selectedBldgId}
        selectedStreetId={selectedStreetId}
        selectedPipeId={selectedPipeId}
        placingHotspot={placingHotspot}
        syntheticHotspot={
          stormMode === 'synthetic' && syntheticSpatialMode === 'hotspot'
            ? { centre_xy: syntheticHotspotXY, radius_m: syntheticRadiusM }
            : null
        }
        onSelectBuilding={handleSelectBuilding}
        onSelectStreet={handleSelectStreet}
        onSelectPipe={handleSelectPipe}
        onPlaceHotspot={handlePlaceHotspot}
        gpuSite={gpuSite}
        steamIntensity={
          replayOn && !replayMapState?.atRiskNow.has(activeGpuBldgId)
            ? 0 // replay: steam only while the data centre is at risk at this step
            : gpuState?.steam_intensity ?? 0
        }
        offlineBasemap={offline}
        highviewBasinEnabled={highviewBasinEnabled && manifest.area === 'da034'}
        traceResult={replayOn ? null : traceResult}
        cameraRequest={cameraRequest}
      />

      <WeatherOverlay
        enabled={weatherFxEnabled}
        rainfallMm={replayOn ? (replayStep?.rain_mm ?? 0) * 12 : activeStormRainMm}
        durationH={replayOn ? 1 : activeStormDurationH}
      />

      <StormControlPanel
        stormMode={stormMode}
        selectedPresetId={selectedPresetId}
        syntheticTotalMm={syntheticTotalMm}
        syntheticDurationH={syntheticDurationH}
        syntheticHyetograph={syntheticHyetograph}
        syntheticSpatialMode={syntheticSpatialMode}
        syntheticHotspotXY={syntheticHotspotXY}
        syntheticRadiusM={syntheticRadiusM}
        placingHotspot={placingHotspot}
        collapsed={panelCollapsed}
        onToggleCollapsed={() => setPanelCollapsed((c) => !c)}
        stagedMeasures={stagedMeasures}
        stagedStreetCorridors={stagedStreetCorridors}
        stagedPipeTanks={stagedPipeTanks}
        stagedPipeReliefs={stagedPipeReliefs}
        buildingsGeoJson={buildingsGeoJson}
        streetsGeoJson={streetsGeoJson}
        sewersGeoJson={sewersGeoJson}
        isRunning={isRunning}
        onChangeStormMode={handleChangeStormMode}
        onSelectPreset={handleSelectPreset}
        onChangeSyntheticTotalMm={setSyntheticTotalMm}
        onChangeSyntheticDurationH={setSyntheticDurationH}
        onChangeSyntheticHyetograph={setSyntheticHyetograph}
        onChangeSyntheticSpatialMode={(m) => {
          setSyntheticSpatialMode(m);
          if (m === 'uniform') setPlacingHotspot(false);
        }}
        onChangeSyntheticRadiusM={setSyntheticRadiusM}
        onTogglePlacingHotspot={() => setPlacingHotspot((p) => !p)}
        onApplyFlatRoofsPreset={handleApplyFlatRoofsPreset}
        onApplySewersPreset={handleApplySewersPreset}
        onApplyDistrictPackagePreset={handleApplyDistrictPackagePreset}
        showHighviewBasinControl={activeBundle === 'da034'}
        highviewBasinEnabled={highviewBasinEnabled}
        onToggleHighviewBasin={handleToggleHighviewBasin}
        onClearMeasures={handleClearMeasures}
        onRerunSimulation={() =>
          void executeSimulation(
            undefined,
            stagedMeasures,
            stagedStreetCorridors,
            stagedPipeTanks,
            stagedPipeReliefs,
            totalStagedNow > 0,
          )
        }
        areaLabel={manifest.name}
        replayAvailable={replayAvailable}
        replayActive={replayOn}
        onStartReplay={handleStartReplay}
        replayInfo={
          <>
            <div className="preset-line">
              Storm of {REPLAY_STORM_LABEL}
              {replayRun
                ? ` · ${replayRun.rain_total_mm.toFixed(1)} mm · ${clock(replayRun.window[0])}–${clock(replayRun.window[1])}`
                : ''}
            </div>
          </>
        }
        drainagePanel={
          <DrainageAreasPanel
            activeAreaId={activeAreaId}
            areas={drainageProfiles}
            showAreaProfileCard={showAreaProfileCard}
            isLoading={drainageLoading}
            loadError={drainageError}
            onSelectTopArea={handleSelectTopArea}
            onShowCity={handleShowCity}
            onShowArea={(a) => setCameraRequest({ kind: 'point', nonce: Date.now(), lonLat: [a.lon, a.lat] })}
            onToggleProfileCard={() => {
              setSelectedBldgId(null);
              setSelectedStreetId(null);
              setSelectedPipeId(null);
              setShowOfflineCard(false);
              setShowAreaProfileCard((v) => !v);
            }}
          />
        }
      />

      <KpiBar
        baselineResponse={simResult?.baselineResponse ?? null}
        currentResponse={simResult?.currentResponse ?? null}
        hasMeasuresApplied={appliedActionsCount > 0}
        viewMode={viewMode}
        onChangeViewMode={setViewMode}
        replay={
          replayOn
            ? {
                scenario: replayScenario,
                onChangeScenario: setReplayScenario,
                step: replayStep,
                baseStep: replayBaseStep,
              }
            : null
        }
      >
        <ModeMenu
          showSewerOverlay={showSewerOverlay}
          surchargedPipeCount={
            replayOn ? replayStep?.sewers.pipes_over_capacity ?? 0 : activeKpis?.sewer_surcharged_pipes ?? 0
          }
          overloadedPipeCount={
            replayOn
              ? replayStep?.actions.inlets_to_clear_first.length ?? 0
              : activeKpis?.sewer_overloaded_pipes ?? 0
          }
          weatherFxEnabled={weatherFxEnabled}
          gpuMode={gpuMode}
          offline={offline}
          onToggleSewerOverlay={() => setShowSewerOverlay((v) => !v)}
          onToggleWeatherFx={() => setWeatherFxEnabled((v) => !v)}
          onToggleGpu={handleToggleGpu}
          onToggleBlackout={() => {
            const next = !blackoutMode;
            setBlackoutMode(next);
            if (next) {
              setSelectedBldgId(null);
              setSelectedStreetId(null);
              setSelectedPipeId(null);
              setShowAreaProfileCard(false);
              setShowOfflineCard(true);
            } else {
              setShowOfflineCard(false);
            }
          }}
        />
        {offline && (
          <BlackoutIndicator
            browserOnline={browserOnline}
            engineMode={simResult?.engineMode ?? 'local-surrogate'}
          />
        )}
      </KpiBar>

      {selectedFeature && selectedBuildingResult && (
        <BuildingDetailCard
          buildingProps={selectedFeature.properties}
          currentResult={selectedBuildingResult}
          baselineResult={
            appliedActionsCount > 0
              ? baselineBuildingMap.get(selectedFeature.properties.bldg_id)
              : undefined
          }
          stagedMeasure={stagedMeasures[selectedFeature.properties.bldg_id] ?? null}
          onSelectMeasure={handleSelectBuildingMeasure}
          onClose={() => setSelectedBldgId(null)}
          extra={
            <>
              {replayOn && replayStep && (
                <div className="area-interlock-note" data-testid="replay-building-note">
                  Replay {clock(replayStep.t)}:{' '}
                  {replayMapState?.atRiskNow.has(selectedFeature.properties.bldg_id)
                    ? 'at risk now.'
                    : replayMapState?.atRiskWithinHour.has(selectedFeature.properties.bldg_id)
                      ? 'at risk within the hour.'
                      : 'not at risk at this step.'}
                </div>
              )}
              {gpuState && selectedFeature.properties.bldg_id === activeGpuBldgId && (
                <GpuDatacenterPanel
                  state={gpuState}
                  onApplyRecommendation={handleApplyGpuRecommendation}
                />
              )}
            </>
          }
        />
      )}

      {selectedStreetFeature && (
        <StreetDetailCard
          streetProps={selectedStreetFeature.properties}
          hasCorridor={Boolean(stagedStreetCorridors[String(selectedStreetFeature.properties.street_id)])}
          onToggleCorridor={handleToggleStreetCorridor}
          onClose={() => setSelectedStreetId(null)}
        />
      )}

      {replayOn && (
        <ReplayTimeline
          steps={replayRun?.steps ?? []}
          index={Math.min(replayIndex, Math.max(0, replayStepCount - 1))}
          playing={replayPlaying}
          loading={!replayRun && !replayError}
          error={replayError}
          outage={(replaySensors?.steps ?? []).flatMap((s, i) => (s.internet ? [] : [i]))}
          onChangeIndex={(i) => {
            setReplayPlaying(false);
            setReplayIndex(i);
          }}
          onTogglePlay={() => {
            if (!replayPlaying && replayIndex >= replayStepCount - 1) setReplayIndex(0);
            setReplayPlaying((p) => !p);
          }}
        />
      )}

      {replayOn &&
        replaySensors &&
        selectedSensorId &&
        !showAreaProfileCard &&
        !(offline && showOfflineCard) && (
        <ReplaySensorCard
          data={replaySensors}
          sensorId={selectedSensorId}
          index={replayIndex}
          onClose={() => setSelectedSensorId(null)}
        />
      )}

      {replayOn &&
        replayStep &&
        showReplayCard &&
        !selectedSensorId &&
        !showAreaProfileCard &&
        !(offline && showOfflineCard) &&
        !selectedFeature &&
        !selectedStreetFeature &&
        !selectedPipeFeature && (
          <ReplayActionCard
            step={replayStep}
            scenarioLabel={REPLAY_SCENARIO_LABEL[replayScenario] ?? replayScenario}
            onSelectBuilding={handleSelectBuilding}
            onSelectPipe={handleSelectPipe}
            onClose={() => setShowReplayCard(false)}
          />
        )}

      {showAreaProfileCard && activeAreaProfile && (
        <DrainageAreaProfileCard
          area={activeAreaProfile}
          reference={drainageReference}
          traceResult={traceResult}
          isTracing={isTracing}
          traceError={traceError}
          onClose={() => setShowAreaProfileCard(false)}
        />
      )}

      {offline && showOfflineCard && (
        <OfflineDataCard
          browserOnline={browserOnline}
          engineMode={simResult?.engineMode ?? 'local-surrogate'}
          onClose={() => setShowOfflineCard(false)}
        />
      )}

      {selectedPipeFeature && (
        <SewerDetailCard
          sewerProps={selectedPipeFeature.properties}
          currentPipe={(replayOn ? replayPipeResults : activePipeResults).get(
            selectedPipeFeature.properties.pipe_id,
          )}
          baselinePipe={
            appliedActionsCount > 0
              ? baselinePipeMap.get(selectedPipeFeature.properties.pipe_id)
              : undefined
          }
          hasTank={Boolean(stagedPipeTanks[selectedPipeFeature.properties.pipe_id])}
          hasRelief={Boolean(stagedPipeReliefs[selectedPipeFeature.properties.pipe_id])}
          onToggleTank={handleTogglePipeTank}
          onToggleRelief={handleTogglePipeRelief}
          onClose={() => setSelectedPipeId(null)}
        />
      )}
    </main>
  );
}
