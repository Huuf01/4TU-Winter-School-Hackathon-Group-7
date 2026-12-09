import { useCallback, useEffect, useMemo, useState } from 'react';
import { BlackoutIndicator } from './components/BlackoutIndicator';
import { BuildingDetailCard } from './components/BuildingDetailCard';
import { FloodPowerPanel } from './components/FloodPowerPanel';
import { GpuDatacenterPanel } from './components/GpuDatacenterPanel';
import { KpiBar } from './components/KpiBar';
import { MapView } from './components/MapView';
import { StormControlPanel } from './components/StormControlPanel';
import { HISTORICAL_PRESETS } from './services/localSurrogateEngine';
import { floodPowerFor } from './services/floodPower';
import { GPU_DC, featureCentroid, gpuDatacenterState } from './services/gpuDatacenter';
import { runSimulation } from './services/simulationApi';
import type {
  AreaManifest,
  BuildingGeoJsonCollection,
  BuildingResult,
  HyetographType,
  MeasureType,
  SimulateRequest,
  SimulationBundleResult,
  StormConfig,
  ViewMode,
} from './types/contract';

export default function App() {
  const [manifest, setManifest] = useState<AreaManifest | null>(null);
  const [buildingsGeoJson, setBuildingsGeoJson] = useState<BuildingGeoJsonCollection | null>(null);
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

  // Roof measures & simulation state
  const [stagedMeasures, setStagedMeasures] = useState<Record<string, MeasureType>>({});
  const [appliedMeasuresCount, setAppliedMeasuresCount] = useState<number>(0);
  const [simResult, setSimResult] = useState<SimulationBundleResult | null>(null);
  const [runStorm, setRunStorm] = useState<StormConfig | null>(null); // storm of the shown result
  const [isRunning, setIsRunning] = useState<boolean>(false);
  const [viewMode, setViewMode] = useState<ViewMode>('baseline');
  const [selectedBldgId, setSelectedBldgId] = useState<string | null>(null);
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

  // Load Area 1 bundle assets on mount
  useEffect(() => {
    let cancelled = false;
    async function loadAssets() {
      try {
        const [manifestRes, buildingsRes] = await Promise.all([
          fetch('/data/area1/manifest.json'),
          fetch('/data/area1/web/buildings_4326.geojson'),
        ]);
        if (!manifestRes.ok || !buildingsRes.ok) {
          throw new Error('Failed to load Area 1 geospatial bundle');
        }
        const manifestData = (await manifestRes.json()) as AreaManifest;
        const buildingsData = (await buildingsRes.json()) as BuildingGeoJsonCollection;
        if (!cancelled) {
          setManifest(manifestData);
          setBuildingsGeoJson(buildingsData);
        }
      } catch (err) {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : 'Unknown asset loading error');
        }
      }
    }
    loadAssets();
    return () => {
      cancelled = true;
    };
  }, []);

  const buildStormConfig = useCallback((): StormConfig => {
    if (stormMode === 'historical') {
      const preset =
        HISTORICAL_PRESETS.find((p) => p.id === selectedPresetId) ?? HISTORICAL_PRESETS[0];
      return {
        preset_id: preset.id,
        total_mm: preset.total_mm,
        duration_h: preset.duration_h,
        hyetograph: preset.hyetograph,
        cell: preset.hotspot ? { ...preset.hotspot } : undefined,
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
    syntheticTotalMm,
    syntheticDurationH,
    syntheticHyetograph,
    syntheticSpatialMode,
    syntheticHotspotXY,
    syntheticRadiusM,
  ]);

  const executeSimulation = useCallback(
    async (
      stormOverride?: StormConfig,
      measuresOverride?: Record<string, MeasureType>,
      switchToWithMeasures = false,
      gpuOverride?: boolean,
    ) => {
      if (!manifest || !buildingsGeoJson) return;
      setIsRunning(true);
      try {
        const activeMeasures = measuresOverride ?? stagedMeasures;
        const measureArray = Object.entries(activeMeasures).map(([bldg_id, type]) => ({
          bldg_id,
          type,
        }));
        const req: SimulateRequest = {
          area: manifest.area,
          storm: stormOverride ?? buildStormConfig(),
          measures: measureArray,
          options: {
            sewer_capacity: true,
            return_grid: true,
            ...((gpuOverride ?? gpuMode) ? { gpu_datacenter: true } : {}),
          },
        };
        const res = await runSimulation(req, manifest, buildingsGeoJson.features);
        setSimResult(res);
        setRunStorm(req.storm);
        setAppliedMeasuresCount(measureArray.length);
        if (measureArray.length === 0) {
          setViewMode('baseline');
        } else if (switchToWithMeasures) {
          setViewMode('with_measures');
        }
      } finally {
        setIsRunning(false);
      }
    },
    [manifest, buildingsGeoJson, stagedMeasures, buildStormConfig, gpuMode],
  );

  // Run initial baseline simulation as soon as Area 1 data is loaded
  useEffect(() => {
    if (manifest && buildingsGeoJson && !simResult) {
      void executeSimulation(undefined, {}, false);
    }
  }, [manifest, buildingsGeoJson, simResult, executeSimulation]);

  const handleSelectPreset = (presetId: string) => {
    setSelectedPresetId(presetId);
    const preset = HISTORICAL_PRESETS.find((p) => p.id === presetId);
    if (preset) {
      void executeSimulation(
        {
          preset_id: preset.id,
          total_mm: preset.total_mm,
          duration_h: preset.duration_h,
          hyetograph: preset.hyetograph,
          cell: preset.hotspot ? { ...preset.hotspot } : undefined,
        },
        stagedMeasures,
        appliedMeasuresCount > 0,
      );
    }
  };

  const handleChangeStormMode = (mode: 'historical' | 'synthetic') => {
    setStormMode(mode);
    setPlacingHotspot(false);
    if (mode === 'historical') {
      const preset =
        HISTORICAL_PRESETS.find((p) => p.id === selectedPresetId) ?? HISTORICAL_PRESETS[0];
      void executeSimulation(
        {
          preset_id: preset.id,
          total_mm: preset.total_mm,
          duration_h: preset.duration_h,
          hyetograph: preset.hyetograph,
          cell: preset.hotspot ? { ...preset.hotspot } : undefined,
        },
        stagedMeasures,
        appliedMeasuresCount > 0,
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
        appliedMeasuresCount > 0,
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
      appliedMeasuresCount > 0,
    );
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

  const handleAutoSelectTopFlooded = () => {
    if (!simResult) return;
    // Pick top 25 highest-depth eligible buildings for blue_green_roof (or cistern fallback)
    const candidates = [...simResult.baselineResponse.buildings]
      .filter((b) => b.depth_max_m > 0.05 && b.eligible_measures.length > 0)
      .sort((a, b) => b.depth_max_m - a.depth_max_m)
      .slice(0, 25);

    setStagedMeasures((prev) => {
      const next = { ...prev };
      for (const c of candidates) {
        if (c.eligible_measures.includes('blue_green_roof')) {
          next[c.bldg_id] = 'blue_green_roof';
        } else if (c.eligible_measures.includes('blue_roof')) {
          next[c.bldg_id] = 'blue_roof';
        } else {
          next[c.bldg_id] = c.eligible_measures[0];
        }
      }
      return next;
    });
  };

  const handleClearMeasures = () => {
    setStagedMeasures({});
    void executeSimulation(undefined, {}, false);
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
    viewMode === 'baseline' || appliedMeasuresCount === 0
      ? baselineBuildingMap
      : currentBuildingMap;

  const selectedFeature = useMemo(() => {
    if (!selectedBldgId || !buildingsGeoJson) return null;
    return buildingsGeoJson.features.find((f) => f.properties.bldg_id === selectedBldgId) ?? null;
  }, [selectedBldgId, buildingsGeoJson]);

  const selectedBuildingResult = selectedBldgId
    ? currentBuildingMap.get(selectedBldgId) ?? baselineBuildingMap.get(selectedBldgId) ?? null
    : null;

  // GRO-4: GPU data centre state for the view being shown
  const activeResponse =
    simResult &&
    (viewMode === 'baseline' || appliedMeasuresCount === 0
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
    const f = buildingsGeoJson.features.find((x) => x.properties.bldg_id === GPU_DC.bldgId);
    if (!f) return null;
    return {
      lonLat: featureCentroid(f),
      roofHeightM: f.properties.height_avg_m ?? 10,
      label: 'GPU Data Center · Critical Compute',
    };
  }, [gpuMode, buildingsGeoJson]);

  const handleToggleGpu = () => {
    const next = !gpuMode;
    setGpuMode(next);
    if (next && buildingsGeoJson) setSelectedBldgId(GPU_DC.bldgId);
    if (!next && selectedBldgId === GPU_DC.bldgId) setSelectedBldgId(null);
    void executeSimulation(undefined, stagedMeasures, appliedMeasuresCount > 0, next);
  };

  const handleApplyGpuRecommendation = () => {
    const rec = gpuState?.recommendation;
    if (!rec) return;
    const next = { ...stagedMeasures };
    for (const m of rec.measures) next[m.bldg_id] = m.type;
    setStagedMeasures(next);
    void executeSimulation(undefined, next, true);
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
          <h2>Failed to load Area 1 Geospatial Bundle</h2>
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
        Loading Area 1 3D buildings &amp; terrain bundle...
      </div>
    );
  }

  return (
    <main className="app-shell">
      <MapView
        manifest={manifest}
        buildingsGeoJson={buildingsGeoJson}
        activeBuildingResults={activeBuildingResults}
        baselineGrid={simResult?.baselineGrid ?? null}
        currentGrid={simResult?.currentGrid ?? null}
        deltaGrid={simResult?.deltaGrid ?? null}
        viewMode={viewMode}
        stagedMeasures={stagedMeasures}
        selectedBldgId={selectedBldgId}
        placingHotspot={placingHotspot}
        syntheticHotspot={
          stormMode === 'synthetic' && syntheticSpatialMode === 'hotspot'
            ? { centre_xy: syntheticHotspotXY, radius_m: syntheticRadiusM }
            : null
        }
        onSelectBuilding={setSelectedBldgId}
        onPlaceHotspot={handlePlaceHotspot}
        gpuSite={gpuSite}
        steamIntensity={gpuState?.steam_intensity ?? 0}
        offlineBasemap={offline}
      />

      <button
        type="button"
        className={`blackout-toggle ${offline ? 'on' : ''}`}
        onClick={() => setBlackoutMode((b) => !b)}
        aria-pressed={offline}
        data-testid="blackout-toggle"
        title="Simulate an Internet blackout: local basemap, local engine, local data"
      >
        {offline ? 'Blackout mode: ON' : 'Blackout mode'}
      </button>
      {offline && (
        <BlackoutIndicator
          browserOnline={browserOnline}
          engineMode={simResult?.engineMode ?? 'local-surrogate'}
        />
      )}

      <button
        type="button"
        className={`gpu-toggle ${gpuMode ? 'on' : ''}`}
        onClick={handleToggleGpu}
        aria-pressed={gpuMode}
        data-testid="gpu-toggle"
        title="Easter egg: a GPU data centre in Liberty Village"
      >
        {gpuMode ? 'GPU mode: ON' : 'GPU mode'}
      </button>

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
        stagedMeasures={stagedMeasures}
        isRunning={isRunning}
        engineMode={simResult?.engineMode ?? 'local-surrogate'}
        runtimeMs={simResult?.runtimeMs ?? 0}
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
        onAutoSelectTopFlooded={handleAutoSelectTopFlooded}
        onClearMeasures={handleClearMeasures}
        onRerunSimulation={() =>
          void executeSimulation(undefined, stagedMeasures, Object.keys(stagedMeasures).length > 0)
        }
      />

      <KpiBar
        baselineResponse={simResult?.baselineResponse ?? null}
        currentResponse={simResult?.currentResponse ?? null}
        hasMeasuresApplied={appliedMeasuresCount > 0}
        viewMode={viewMode}
        onChangeViewMode={setViewMode}
      />

      {selectedFeature && selectedBuildingResult && (
        <BuildingDetailCard
          buildingProps={selectedFeature.properties}
          currentResult={selectedBuildingResult}
          baselineResult={
            appliedMeasuresCount > 0
              ? baselineBuildingMap.get(selectedFeature.properties.bldg_id)
              : undefined
          }
          stagedMeasure={stagedMeasures[selectedFeature.properties.bldg_id] ?? null}
          onSelectMeasure={handleSelectBuildingMeasure}
          onClose={() => setSelectedBldgId(null)}
          extra={
            <>
              {gpuState && selectedFeature.properties.bldg_id === GPU_DC.bldgId && (
                <GpuDatacenterPanel
                  state={gpuState}
                  onApplyRecommendation={handleApplyGpuRecommendation}
                />
              )}
              <FloodPowerPanel
                power={floodPowerFor(
                  selectedFeature.properties,
                  selectedBuildingResult,
                  (runStorm ?? buildStormConfig()).total_mm ?? 0,
                )}
              />
            </>
          }
        />
      )}
    </main>
  );
}
