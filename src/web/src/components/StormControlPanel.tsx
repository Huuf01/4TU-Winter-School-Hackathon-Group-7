import {
  CloudRain,
  Crosshair,
  Play,
  RotateCcw,
  Sparkles,
  Waves,
} from 'lucide-react';
import { HISTORICAL_PRESETS, MEASURE_CATALOG } from '../services/localSurrogateEngine';
import type { HyetographType, MeasureType } from '../types/contract';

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
  onAutoSelectTopFlooded: () => void;
  onClearMeasures: () => void;
  onRerunSimulation: () => void;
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
  stagedMeasures,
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
  onAutoSelectTopFlooded,
  onClearMeasures,
  onRerunSimulation,
}: StormControlPanelProps) {
  const stagedEntries = Object.entries(stagedMeasures);
  const countsByType = stagedEntries.reduce<Record<string, number>>((acc, [, t]) => {
    acc[t] = (acc[t] || 0) + 1;
    return acc;
  }, {});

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
        <p className="panel-subtitle">
          Area 1 — Downtown West (Liberty Village / King West / Fort York)
        </p>
      </div>

      <div className="panel-scroll">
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
              Historical Presets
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

        {/* Roof-Measure Sandbox */}
        <div>
          <div className="section-label">
            <span>2. Roof-Measure Sandbox</span>
            <span style={{ color: '#34d399' }} data-testid="staged-measure-count">
              {stagedEntries.length} selected
            </span>
          </div>
          <div className="sandbox-box">
            <p style={{ margin: 0, fontSize: 11, color: '#94a3b8' }}>
              Click any 3D building to inspect triage &amp; toggle roof measures, or batch-stage top
              at-risk roofs:
            </p>

            {stagedEntries.length > 0 && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                {Object.entries(countsByType).map(([type, count]) => (
                  <span
                    key={type}
                    style={{
                      fontSize: 10,
                      padding: '2px 7px',
                      borderRadius: 999,
                      background: 'rgba(16, 185, 129, 0.16)',
                      border: '1px solid rgba(16, 185, 129, 0.35)',
                      color: '#6ee7b7',
                    }}
                  >
                    {MEASURE_CATALOG[type as MeasureType]?.shortLabel ?? type}: {count}
                  </span>
                ))}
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

            {stagedEntries.length > 0 && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={onClearMeasures}
                data-testid="clear-measures-btn"
              >
                <RotateCcw size={13} />
                Clear Selected Measures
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
