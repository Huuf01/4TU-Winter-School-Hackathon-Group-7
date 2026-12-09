import type { ReactNode } from 'react';
import {
  CloudLightning,
  CloudRain,
  Crosshair,
  Layers,
  Play,
  RotateCcw,
  Sparkles,
  Waves,
} from 'lucide-react';
import { HISTORICAL_PRESETS } from '../services/localSurrogateEngine';
import type {
  BuildingGeoJsonCollection,
  CostTier,
  HyetographType,
  MeasureType,
  SewerGeoJsonCollection,
  StreetGeoJsonCollection,
} from '../types/contract';
import {
  COST_TIER_META,
  DEFAULT_TANK_VOLUME_M3,
  ROOF_MEASURE_COST_META,
  estimateRoofMeasureCost,
  estimateSewerReliefCost,
  estimateStreetCorridorCost,
  estimateTankCost,
  formatCad,
} from '../utils/costCatalog';

interface StormControlPanelProps {
  stormMode: 'historical' | 'synthetic';
  selectedPresetId: string;
  syntheticTotalMm: number;
  syntheticDurationH: number;
  syntheticHyetograph: HyetographType;
  syntheticSpatialMode: 'uniform' | 'hotspot';
  syntheticHotspotXY: [number, number];
  syntheticRadiusM: number;
  placingHotspot: boolean;
  showSewerOverlay: boolean;
  weatherFxEnabled: boolean;
  overloadedPipeCount: number;
  surchargedPipeCount: number;
  stagedMeasures: Record<string, MeasureType>;
  stagedStreetCorridors: Record<string, boolean>;
  stagedPipeTanks: Record<string, boolean>;
  stagedPipeReliefs: Record<string, boolean>;
  buildingsGeoJson: BuildingGeoJsonCollection;
  streetsGeoJson: StreetGeoJsonCollection | null;
  sewersGeoJson: SewerGeoJsonCollection | null;
  isRunning: boolean;
  engineMode: 'local-surrogate' | 'live-api';
  runtimeMs: number;
  onChangeStormMode: (mode: 'historical' | 'synthetic') => void;
  onSelectPreset: (presetId: string) => void;
  onChangeSyntheticTotalMm: (val: number) => void;
  onChangeSyntheticDurationH: (val: number) => void;
  onChangeSyntheticHyetograph: (val: HyetographType) => void;
  onChangeSyntheticSpatialMode: (mode: 'uniform' | 'hotspot') => void;
  onChangeSyntheticRadiusM: (val: number) => void;
  onTogglePlacingHotspot: () => void;
  onToggleSewerOverlay: () => void;
  onToggleWeatherFx: () => void;
  onAutoSelectTopFlooded: () => void;
  onClearMeasures: () => void;
  onRerunSimulation: () => void;
  areaName?: string;
  drainagePanel?: ReactNode;
}

export function StormControlPanel({
  stormMode,
  selectedPresetId,
  syntheticTotalMm,
  syntheticDurationH,
  syntheticHyetograph,
  syntheticSpatialMode,
  syntheticHotspotXY,
  syntheticRadiusM,
  placingHotspot,
  showSewerOverlay,
  weatherFxEnabled,
  overloadedPipeCount,
  surchargedPipeCount,
  stagedMeasures,
  stagedStreetCorridors,
  stagedPipeTanks,
  stagedPipeReliefs,
  buildingsGeoJson,
  streetsGeoJson,
  sewersGeoJson,
  isRunning,
  engineMode,
  runtimeMs,
  onChangeStormMode,
  onSelectPreset,
  onChangeSyntheticTotalMm,
  onChangeSyntheticDurationH,
  onChangeSyntheticHyetograph,
  onChangeSyntheticSpatialMode,
  onChangeSyntheticRadiusM,
  onTogglePlacingHotspot,
  onToggleSewerOverlay,
  onToggleWeatherFx,
  onAutoSelectTopFlooded,
  onClearMeasures,
  onRerunSimulation,
  areaName,
  drainagePanel,
}: StormControlPanelProps) {
  // Group staged interventions + roof measures by Cost Tier ($ / $$ / $$$)
  const tierBuckets: Record<CostTier, { count: number; costCad: number; items: string[] }> = {
    low: { count: 0, costCad: 0, items: [] },
    medium: { count: 0, costCad: 0, items: [] },
    high: { count: 0, costCad: 0, items: [] },
  };

  const bldgAreaMap = new Map<string, number>();
  for (const f of buildingsGeoJson.features) {
    bldgAreaMap.set(f.properties.bldg_id, f.properties.footprint_area_m2);
  }
  const streetLenMap = new Map<string, number>();
  if (streetsGeoJson) {
    for (const f of streetsGeoJson.features) {
      streetLenMap.set(String(f.properties.street_id), f.properties.length_m ?? 120);
    }
  }
  const pipeLenMap = new Map<string, number>();
  if (sewersGeoJson) {
    for (const f of sewersGeoJson.features) {
      pipeLenMap.set(f.properties.pipe_id, f.properties.length_m ?? 65);
    }
  }

  for (const [bldgId, mType] of Object.entries(stagedMeasures)) {
    const tier = ROOF_MEASURE_COST_META[mType].tier;
    const cost = estimateRoofMeasureCost(mType, bldgAreaMap.get(bldgId) ?? 200);
    tierBuckets[tier].count += 1;
    tierBuckets[tier].costCad += cost;
  }

  const corridorCount = Object.values(stagedStreetCorridors).filter(Boolean).length;
  for (const [sid, active] of Object.entries(stagedStreetCorridors)) {
    if (!active) continue;
    tierBuckets.medium.count += 1;
    tierBuckets.medium.costCad += estimateStreetCorridorCost(streetLenMap.get(sid) ?? 120);
  }

  const tankCount = Object.values(stagedPipeTanks).filter(Boolean).length;
  for (const [, active] of Object.entries(stagedPipeTanks)) {
    if (!active) continue;
    tierBuckets.high.count += 1;
    tierBuckets.high.costCad += estimateTankCost(DEFAULT_TANK_VOLUME_M3);
  }

  const reliefCount = Object.values(stagedPipeReliefs).filter(Boolean).length;
  for (const [pid, active] of Object.entries(stagedPipeReliefs)) {
    if (!active) continue;
    tierBuckets.high.count += 1;
    tierBuckets.high.costCad += estimateSewerReliefCost(pipeLenMap.get(pid) ?? 65);
  }

  const totalStagedCount =
    tierBuckets.low.count + tierBuckets.medium.count + tierBuckets.high.count;
  const totalStagedCost =
    tierBuckets.low.costCad + tierBuckets.medium.costCad + tierBuckets.high.costCad;

  return (
    <aside className="glass-panel left-dock" data-testid="storm-control-panel">
      <div className="panel-header">
        <div className="panel-title-row">
          <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
            <CloudRain size={17} color="#38bdf8" />
            <h1 className="panel-title">Toronto Cloudburst Sandbox</h1>
          </div>
          <span className="engine-pill" title="Simulation engine backend">
            <Waves size={11} />
            {engineMode === 'live-api' ? 'Live API' : 'Local Engine'} · {runtimeMs} ms
          </span>
        </div>
        <p className="panel-subtitle" data-testid="active-area-subtitle">
          {areaName ?? 'Loading area...'}
        </p>
      </div>

      <div className="panel-scroll">
        {drainagePanel}

        {/* Storm Scenario Mode */}
        <div>
          <div className="section-label">
            <span>1. Cloudburst Scenario</span>
          </div>
          <div className="segmented-tabs">
            <button
              type="button"
              className={`seg-btn ${stormMode === 'historical' ? 'active' : ''}`}
              onClick={() => onChangeStormMode('historical')}
              data-testid="tab-historical"
            >
              Historical Storms
            </button>
            <button
              type="button"
              className={`seg-btn ${stormMode === 'synthetic' ? 'active' : ''}`}
              onClick={() => onChangeStormMode('synthetic')}
              data-testid="tab-synthetic"
            >
              Synthetic Storm
            </button>
          </div>
        </div>

        {stormMode === 'historical' ? (
          <div className="preset-list" data-testid="historical-preset-list">
            {HISTORICAL_PRESETS.map((preset) => {
              const selected = selectedPresetId === preset.id;
              return (
                <button
                  key={preset.id}
                  type="button"
                  className={`preset-card ${selected ? 'selected' : ''}`}
                  onClick={() => onSelectPreset(preset.id)}
                  data-testid={`preset-${preset.id}`}
                >
                  <div className="preset-title">{preset.label}</div>
                  <div className="preset-sub">{preset.subtitle}</div>
                  <div className="preset-note">{preset.sourceNote}</div>
                </button>
              );
            })}
          </div>
        ) : (
          <div data-testid="synthetic-controls">
            <div className="control-group">
              <div className="control-row">
                <span>Rainfall Total</span>
                <span className="control-value" data-testid="synthetic-total-val">
                  {syntheticTotalMm} mm
                </span>
              </div>
              <input
                type="range"
                min={20}
                max={160}
                step={5}
                value={syntheticTotalMm}
                onChange={(e) => onChangeSyntheticTotalMm(Number(e.target.value))}
                data-testid="synthetic-total-slider"
              />
            </div>

            <div className="control-group">
              <div className="control-row">
                <span>Storm Duration</span>
                <span className="control-value">{syntheticDurationH.toFixed(1)} h</span>
              </div>
              <input
                type="range"
                min={0.5}
                max={6.0}
                step={0.5}
                value={syntheticDurationH}
                onChange={(e) => onChangeSyntheticDurationH(Number(e.target.value))}
                data-testid="synthetic-duration-slider"
              />
            </div>

            <div className="control-group">
              <div className="control-row">
                <span>Hyetograph Profile</span>
              </div>
              <select
                className="dark-select"
                value={syntheticHyetograph}
                onChange={(e) => onChangeSyntheticHyetograph(e.target.value as HyetographType)}
                data-testid="synthetic-hyetograph-select"
              >
                <option value="chicago">Chicago Design Peak</option>
                <option value="front">Front-Loaded</option>
                <option value="back">Back-Loaded</option>
                <option value="uniform">Uniform Intensity</option>
              </select>
            </div>

            <div className="control-group">
              <div className="control-row" style={{ marginBottom: 4 }}>
                <span>Spatial Rainfall Pattern</span>
              </div>
              <div className="segmented-tabs">
                <button
                  type="button"
                  className={`seg-btn ${syntheticSpatialMode === 'uniform' ? 'active' : ''}`}
                  onClick={() => onChangeSyntheticSpatialMode('uniform')}
                  data-testid="spatial-uniform-btn"
                >
                  Uniform
                </button>
                <button
                  type="button"
                  className={`seg-btn ${syntheticSpatialMode === 'hotspot' ? 'active' : ''}`}
                  onClick={() => onChangeSyntheticSpatialMode('hotspot')}
                  data-testid="spatial-hotspot-btn"
                >
                  Spatial Hotspot
                </button>
              </div>
            </div>

            {syntheticSpatialMode === 'hotspot' && (
              <div className="sandbox-box" data-testid="hotspot-box">
                <button
                  type="button"
                  className={`btn ${placingHotspot ? 'btn-hotspot-active' : 'btn-secondary'}`}
                  onClick={onTogglePlacingHotspot}
                  data-testid="place-hotspot-btn"
                >
                  <Crosshair size={14} />
                  {placingHotspot ? 'Click Map Now...' : 'Click Map to Place Hotspot'}
                </button>
                <div className="control-row" style={{ fontSize: 11, color: '#94a3b8' }}>
                  <span>EPSG:2952 Centre</span>
                  <span style={{ fontVariantNumeric: 'tabular-nums', color: '#fde68a' }}>
                    {Math.round(syntheticHotspotXY[0])}, {Math.round(syntheticHotspotXY[1])}
                  </span>
                </div>
                <div className="control-group" style={{ marginBottom: 0 }}>
                  <div className="control-row" style={{ fontSize: 11 }}>
                    <span>Cell Radius</span>
                    <span className="control-value">{syntheticRadiusM} m</span>
                  </div>
                  <input
                    type="range"
                    min={300}
                    max={2000}
                    step={50}
                    value={syntheticRadiusM}
                    onChange={(e) => onChangeSyntheticRadiusM(Number(e.target.value))}
                  />
                </div>
              </div>
            )}
          </div>
        )}

        {/* Sewer Network / Surcharge Overlay */}
        <div>
          <div className="section-label">
            <span>2. Sewer Network Overlay</span>
            <span style={{ color: '#fda4af' }}>
              {surchargedPipeCount} surcharged · {overloadedPipeCount} full
            </span>
          </div>
          <div className="sandbox-box">
            <button
              type="button"
              className={`btn ${showSewerOverlay ? 'btn-sewer-active' : 'btn-secondary'}`}
              onClick={onToggleSewerOverlay}
              data-testid="toggle-sewer-overlay-btn"
            >
              <Layers size={14} />
              {showSewerOverlay ? 'Sewer Overlay: ON' : 'Show Sewer Surcharge Overlay'}
            </button>
            <button
              type="button"
              className={`btn ${weatherFxEnabled ? 'btn-weather-active' : 'btn-secondary'}`}
              onClick={onToggleWeatherFx}
              data-testid="toggle-weather-fx-btn"
            >
              <CloudLightning size={14} />
              {weatherFxEnabled ? 'Storm Clouds, Rain & Waves: ON' : 'Storm & Water FX: OFF'}
            </button>
            <p style={{ margin: 0, fontSize: 11, color: '#94a3b8' }}>
              {showSewerOverlay
                ? 'Click any sewer pipe on the map to inspect load & stage Underground Tanks ($$$) or Sewer Relief ($$$).'
                : 'Toggle on to inspect combined vs. separate pipes and place sewer-linked grey infrastructure.'}
            </p>
          </div>
        </div>

        {/* Interventions & Cost Tiers */}
        <div>
          <div className="section-label">
            <span>3. Interventions by Cost Tier</span>
            <span style={{ color: '#34d399' }} data-testid="staged-measure-count">
              {totalStagedCount} staged
            </span>
          </div>
          <div className="sandbox-box">
            <p style={{ margin: 0, fontSize: 11, color: '#94a3b8' }}>
              Click <strong>buildings</strong> for roof measures (<code>$</code>/<code>$$</code>),{' '}
              <strong>streets</strong> for Green Infiltration Corridors (<code>$$</code>), or{' '}
              <strong>pipes</strong> for grey infrastructure (<code>$$$</code>).
            </p>

            {totalStagedCount > 0 && (
              <div className="tier-summary-list" data-testid="cost-tier-summary">
                {(['low', 'medium', 'high'] as CostTier[]).map((tier) => {
                  const meta = COST_TIER_META[tier];
                  const bucket = tierBuckets[tier];
                  if (bucket.count === 0) return null;
                  return (
                    <div
                      key={tier}
                      className="tier-summary-row"
                      style={{
                        background: meta.bg,
                        border: `1px solid ${meta.border}`,
                      }}
                    >
                      <span style={{ color: meta.color, fontWeight: 700 }}>
                        {meta.symbol} {meta.shortLabel} ({bucket.count})
                      </span>
                      <span style={{ color: '#f8fafc', fontWeight: 700 }}>
                        ~{formatCad(bucket.costCad)}
                      </span>
                    </div>
                  );
                })}
                <div className="control-row" style={{ fontSize: 11, paddingTop: 2 }}>
                  <span style={{ color: '#94a3b8' }}>
                    Roofs: {Object.keys(stagedMeasures).length} · Corridors: {corridorCount} ·
                    Tanks: {tankCount} · Relief: {reliefCount}
                  </span>
                  <span style={{ color: '#fcd34d', fontWeight: 700 }}>
                    ~{formatCad(totalStagedCost)}
                  </span>
                </div>
              </div>
            )}

            <button
              type="button"
              className="btn btn-emerald"
              onClick={onAutoSelectTopFlooded}
              data-testid="auto-select-roofs-btn"
            >
              <Sparkles size={14} />
              Stage Top 25 At-Risk Roofs (Blue-Green)
            </button>

            {totalStagedCount > 0 && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={onClearMeasures}
                data-testid="clear-measures-btn"
              >
                <RotateCcw size={13} />
                Clear All Interventions
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="panel-footer">
        <button
          type="button"
          className="btn btn-primary"
          disabled={isRunning}
          onClick={onRerunSimulation}
          data-testid="rerun-simulation-btn"
        >
          <Play size={14} />
          {isRunning ? 'Running Simulation...' : 'Re-run Simulation'}
        </button>
      </div>
    </aside>
  );
}
