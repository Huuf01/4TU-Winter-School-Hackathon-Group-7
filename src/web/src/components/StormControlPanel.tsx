import { useState, type ReactNode } from 'react';
import {
  Building2,
  ChevronLeft,
  ChevronRight,
  CloudRain,
  Crosshair,
  Database,
  Layers,
  Play,
  RotateCcw,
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
  estimateBasinCost,
  estimateRoofMeasureCost,
  estimateSewerReliefCost,
  estimateStreetCorridorCost,
  estimateTankCost,
  formatCad,
} from '../utils/costCatalog';

/** GRO-13: storm and intervention controls; overlays and modes live in the ModeMenu. */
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
  stagedMeasures: Record<string, MeasureType>;
  stagedStreetCorridors: Record<string, boolean>;
  stagedPipeTanks: Record<string, boolean>;
  stagedPipeReliefs: Record<string, boolean>;
  buildingsGeoJson: BuildingGeoJsonCollection;
  streetsGeoJson: StreetGeoJsonCollection | null;
  sewersGeoJson: SewerGeoJsonCollection | null;
  isRunning: boolean;
  collapsed: boolean;
  onToggleCollapsed: () => void;
  onChangeStormMode: (mode: 'historical' | 'synthetic') => void;
  onSelectPreset: (presetId: string) => void;
  onChangeSyntheticTotalMm: (val: number) => void;
  onChangeSyntheticDurationH: (val: number) => void;
  onChangeSyntheticHyetograph: (val: HyetographType) => void;
  onChangeSyntheticSpatialMode: (mode: 'uniform' | 'hotspot') => void;
  onChangeSyntheticRadiusM: (val: number) => void;
  onTogglePlacingHotspot: () => void;
  onApplyFlatRoofsPreset: () => void;
  onApplySewersPreset: () => void;
  onApplyDistrictPackagePreset: () => void;
  showHighviewBasinControl: boolean;
  highviewBasinEnabled: boolean;
  onToggleHighviewBasin: () => void;
  onClearMeasures: () => void;
  onRerunSimulation: () => void;
  drainagePanel?: ReactNode;
  /** Stage 2: the replay tab (only for areas with stored replays) */
  replayAvailable?: boolean;
  replayActive?: boolean;
  onStartReplay?: () => void;
  replayInfo?: ReactNode;
  /** name of the active area (tooltip of the panel title) */
  areaLabel?: string;
}

const shortLabel = (label: string) => label.split(' ').slice(1, 3).join(' '); // "16 July 2024 Cloudburst" -> "July 2024"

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
  stagedMeasures,
  stagedStreetCorridors,
  stagedPipeTanks,
  stagedPipeReliefs,
  buildingsGeoJson,
  streetsGeoJson,
  sewersGeoJson,
  isRunning,
  collapsed,
  onToggleCollapsed,
  onChangeStormMode,
  onSelectPreset,
  onChangeSyntheticTotalMm,
  onChangeSyntheticDurationH,
  onChangeSyntheticHyetograph,
  onChangeSyntheticSpatialMode,
  onChangeSyntheticRadiusM,
  onTogglePlacingHotspot,
  onApplyFlatRoofsPreset,
  onApplySewersPreset,
  onApplyDistrictPackagePreset,
  showHighviewBasinControl,
  highviewBasinEnabled,
  onToggleHighviewBasin,
  onClearMeasures,
  onRerunSimulation,
  drainagePanel,
  replayAvailable = false,
  replayActive = false,
  onStartReplay,
  replayInfo,
  areaLabel,
}: StormControlPanelProps) {
  const [stormOpen, setStormOpen] = useState(true);
  const [measuresOpen, setMeasuresOpen] = useState(true);

  // Group staged interventions + roof measures by cost tier ($ / $$ / $$$)
  const tierBuckets: Record<CostTier, { count: number; costCad: number }> = {
    low: { count: 0, costCad: 0 },
    medium: { count: 0, costCad: 0 },
    high: { count: 0, costCad: 0 },
  };
  const bldgAreaMap = new Map<string, number>();
  for (const f of buildingsGeoJson.features) {
    bldgAreaMap.set(f.properties.bldg_id, f.properties.footprint_area_m2);
  }
  const streetLenMap = new Map<string, number>();
  for (const f of streetsGeoJson?.features ?? []) {
    streetLenMap.set(String(f.properties.street_id), f.properties.length_m ?? 120);
  }
  const pipeLenMap = new Map<string, number>();
  for (const f of sewersGeoJson?.features ?? []) {
    pipeLenMap.set(f.properties.pipe_id, f.properties.length_m ?? 65);
  }
  for (const [bldgId, mType] of Object.entries(stagedMeasures)) {
    const tier = ROOF_MEASURE_COST_META[mType].tier;
    tierBuckets[tier].count += 1;
    tierBuckets[tier].costCad += estimateRoofMeasureCost(mType, bldgAreaMap.get(bldgId) ?? 200);
  }
  const corridorCount = Object.values(stagedStreetCorridors).filter(Boolean).length;
  for (const [sid, active] of Object.entries(stagedStreetCorridors)) {
    if (!active) continue;
    tierBuckets.medium.count += 1;
    tierBuckets.medium.costCad += estimateStreetCorridorCost(streetLenMap.get(sid) ?? 120);
  }
  const tankCount = Object.values(stagedPipeTanks).filter(Boolean).length;
  tierBuckets.high.count += tankCount;
  tierBuckets.high.costCad += tankCount * estimateTankCost(DEFAULT_TANK_VOLUME_M3);
  const reliefCount = Object.values(stagedPipeReliefs).filter(Boolean).length;
  for (const [pid, active] of Object.entries(stagedPipeReliefs)) {
    if (!active) continue;
    tierBuckets.high.count += 1;
    tierBuckets.high.costCad += estimateSewerReliefCost(pipeLenMap.get(pid) ?? 65);
  }
  if (showHighviewBasinControl && highviewBasinEnabled) {
    tierBuckets.high.count += 1;
    tierBuckets.high.costCad += estimateBasinCost();
  }
  const totalStagedCount = tierBuckets.low.count + tierBuckets.medium.count + tierBuckets.high.count;
  const totalStagedCost = tierBuckets.low.costCad + tierBuckets.medium.costCad + tierBuckets.high.costCad;

  const rerun = (
    <button
      type="button"
      className={`btn btn-primary ${collapsed ? 'btn-icon-only' : ''}`}
      disabled={isRunning}
      onClick={onRerunSimulation}
      title="Re-run the simulation with the staged measures"
      data-testid="rerun-simulation-btn"
    >
      <Play size={14} />
      {!collapsed && (isRunning ? 'Running…' : 'Re-run')}
    </button>
  );

  if (collapsed) {
    return (
      <aside className="glass-panel left-dock collapsed" data-testid="storm-control-panel">
        <button
          type="button"
          className="icon-btn"
          onClick={onToggleCollapsed}
          aria-label="Open the control panel"
          title="Open the control panel"
          data-testid="toggle-panel-btn"
        >
          <ChevronRight size={15} />
        </button>
        <CloudRain size={16} color="#38bdf8" />
        {totalStagedCount > 0 && (
          <span className="rail-count" title="Staged measures" data-testid="staged-measure-count">
            {totalStagedCount}
          </span>
        )}
        <div style={{ flex: 1 }} />
        {rerun}
      </aside>
    );
  }

  const activePreset = HISTORICAL_PRESETS.find((p) => p.id === selectedPresetId) ?? HISTORICAL_PRESETS[0];

  return (
    <aside className="glass-panel left-dock" data-testid="storm-control-panel">
      <div className="panel-header">
        <div className="panel-title-row">
          <div className="card-title" title={areaLabel}>
            <CloudRain size={17} color="#38bdf8" />
            <h1 className="panel-title">Cloudburst Sandbox</h1>
          </div>
          <div className="card-title">
            <button
              type="button"
              className="icon-btn"
              onClick={onToggleCollapsed}
              aria-label="Collapse the control panel"
              title="Collapse the panel"
              data-testid="toggle-panel-btn"
            >
              <ChevronLeft size={15} />
            </button>
          </div>
        </div>
      </div>

      <div className="panel-scroll">
        {drainagePanel}

        <details className="fold" open={stormOpen} onToggle={(e) => setStormOpen(e.currentTarget.open)}>
          <summary className="section-label">
            <span>Storm</span>
          </summary>
          <div className="segmented-tabs three">
            <button
              type="button"
              className={`seg-btn ${!replayActive && stormMode === 'historical' ? 'active' : ''}`}
              onClick={() => onChangeStormMode('historical')}
              data-testid="tab-historical"
            >
              Historical
            </button>
            <button
              type="button"
              className={`seg-btn ${!replayActive && stormMode === 'synthetic' ? 'active' : ''}`}
              onClick={() => onChangeStormMode('synthetic')}
              data-testid="tab-synthetic"
            >
              Synthetic
            </button>
            <button
              type="button"
              className={`seg-btn ${replayActive ? 'active' : ''}`}
              disabled={!replayAvailable}
              onClick={onStartReplay}
              title={
                replayAvailable
                  ? 'Stage 2: the storm of 16 July 2024 in 5-minute steps'
                  : 'No stored replay for this area (Briar Hill-Belgravia and Wychwood have one)'
              }
              data-testid="tab-replay"
            >
              Replay
            </button>
          </div>

          {replayActive ? (
            <div data-testid="replay-info">{replayInfo}</div>
          ) : stormMode === 'historical' ? (
            <div data-testid="historical-preset-list">
              <div className="chip-row">
                {HISTORICAL_PRESETS.map((preset) => (
                  <button
                    key={preset.id}
                    type="button"
                    className={`chip ${selectedPresetId === preset.id ? 'selected' : ''}`}
                    onClick={() => onSelectPreset(preset.id)}
                    title={`${preset.label}: ${preset.subtitle}. Source: ${preset.sourceNote}`}
                    data-testid={`preset-${preset.id}`}
                  >
                    {shortLabel(preset.label)}
                  </button>
                ))}
              </div>
              <div className="preset-line" title={`Source: ${activePreset.sourceNote}`}>
                {activePreset.subtitle}
              </div>
            </div>
          ) : (
            <div data-testid="synthetic-controls">
              <div className="control-group">
                <div className="control-row">
                  <span>Rain</span>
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
                  <span>Duration</span>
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
              <div className="control-group inline-row">
                <select
                  className="dark-select"
                  value={syntheticHyetograph}
                  onChange={(e) => onChangeSyntheticHyetograph(e.target.value as HyetographType)}
                  title="Rain intensity over time"
                  data-testid="synthetic-hyetograph-select"
                >
                  <option value="chicago">Chicago peak</option>
                  <option value="front">Front-loaded</option>
                  <option value="back">Back-loaded</option>
                  <option value="uniform">Uniform</option>
                </select>
                <div className="segmented-tabs" title="Rain everywhere, or a storm cell">
                  <button
                    type="button"
                    className={`seg-btn ${syntheticSpatialMode === 'uniform' ? 'active' : ''}`}
                    onClick={() => onChangeSyntheticSpatialMode('uniform')}
                    data-testid="spatial-uniform-btn"
                  >
                    Even
                  </button>
                  <button
                    type="button"
                    className={`seg-btn ${syntheticSpatialMode === 'hotspot' ? 'active' : ''}`}
                    onClick={() => onChangeSyntheticSpatialMode('hotspot')}
                    data-testid="spatial-hotspot-btn"
                  >
                    Cell
                  </button>
                </div>
              </div>
              {syntheticSpatialMode === 'hotspot' && (
                <div className="control-group" data-testid="hotspot-box">
                  <div className="control-row">
                    <button
                      type="button"
                      className={`btn-small ${placingHotspot ? 'active' : ''}`}
                      onClick={onTogglePlacingHotspot}
                      title={`Centre (EPSG:2952): ${Math.round(syntheticHotspotXY[0])}, ${Math.round(syntheticHotspotXY[1])}`}
                      data-testid="place-hotspot-btn"
                    >
                      <Crosshair size={12} />
                      {placingHotspot ? 'Click the map…' : 'Place cell'}
                    </button>
                    <span className="control-value">{syntheticRadiusM} m</span>
                  </div>
                  <input
                    type="range"
                    min={300}
                    max={2000}
                    step={50}
                    value={syntheticRadiusM}
                    onChange={(e) => onChangeSyntheticRadiusM(Number(e.target.value))}
                    aria-label="Cell radius"
                  />
                </div>
              )}
            </div>
          )}
        </details>

        <details
          className="fold"
          open={measuresOpen}
          onToggle={(e) => setMeasuresOpen(e.currentTarget.open)}
          style={replayActive ? { display: 'none' } : undefined}
        >
          <summary className="section-label">
            <span>Measures</span>
          </summary>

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
                    style={{ background: meta.bg, border: `1px solid ${meta.border}` }}
                  >
                    <span style={{ color: meta.color, fontWeight: 700 }}>
                      {meta.symbol} {meta.shortLabel} ({bucket.count})
                    </span>
                    <span style={{ color: '#f8fafc', fontWeight: 700 }}>~{formatCad(bucket.costCad)}</span>
                  </div>
                );
              })}
              <div
                className="control-row"
                style={{ fontSize: 11 }}
                title={`Roofs ${Object.keys(stagedMeasures).length} · corridors ${corridorCount} · tanks ${tankCount} · relief ${reliefCount}`}
              >
                <span style={{ color: '#94a3b8' }}>Total</span>
                <span style={{ color: '#fcd34d', fontWeight: 700 }}>~{formatCad(totalStagedCost)}</span>
              </div>
              {Object.keys(stagedMeasures).length > buildingsGeoJson.features.length / 2 && (
                <p className="hint" data-testid="all-roofs-upper-bound">
                  Roof storage on {Object.keys(stagedMeasures).length.toLocaleString()} roofs is an upper
                  bound: roof shape and load reserve are not in the data.
                </p>
              )}
            </div>
          )}

          <div className="control-row" style={{ gap: 6, justifyContent: 'flex-start', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn-small"
              disabled={isRunning}
              onClick={onApplyFlatRoofsPreset}
              title="Apply blue-green / blue / green roofs to every roof, whatever its size (an upper bound: roof shape is not in the data), and run"
              data-testid="preset-all-flat-roofs-btn"
            >
              <Building2 size={12} />
              All flat roofs
            </button>
            <button
              type="button"
              className="btn-small"
              disabled={isRunning}
              onClick={onApplySewersPreset}
              title="Apply underground tanks and relief sewers to overloaded pipes and run"
              data-testid="preset-sewers-btn"
            >
              <Waves size={12} />
              All Sewers
            </button>
            <button
              type="button"
              className="btn-small"
              disabled={isRunning}
              onClick={onApplyDistrictPackagePreset}
              title="Apply area-wide roofs, top 30 street infiltration corridors, and sewer tanks/relief on overloaded pipes and run"
              data-testid="preset-district-package-btn"
            >
              <Layers size={12} />
              Implement All Measures
            </button>
            {totalStagedCount > 0 && (
              <button
                type="button"
                className="btn-small"
                disabled={isRunning}
                onClick={onClearMeasures}
                title="Remove every staged measure and re-run"
                data-testid="clear-measures-btn"
              >
                <RotateCcw size={12} />
                Clear
              </button>
            )}
          </div>

          {showHighviewBasinControl && (
            <button
              type="button"
              className={`btn btn-compact ${highviewBasinEnabled ? 'btn-areas-active' : 'btn-secondary'}`}
              style={{ marginTop: 8 }}
              disabled={isRunning}
              onClick={onToggleHighviewBasin}
              title="40,000 m³ underground stormwater cavern under Highview Park (~$60M CAD), connected to surrounding sewers and overland flow"
              data-testid="toggle-highview-basin-btn"
            >
              <Database size={12} />
              Highview Park Basin (40,000 m³ · $60M): {highviewBasinEnabled ? 'ON' : 'OFF'}
            </button>
          )}
        </details>
      </div>

      {!replayActive && <div className="panel-footer">{rerun}</div>}
    </aside>
  );
}
