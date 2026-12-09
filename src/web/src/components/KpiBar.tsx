import { useEffect, useRef, type ReactNode } from 'react';
import type { SimulateResponse, ViewMode } from '../types/contract';
import { formatCad } from '../utils/costCatalog';

interface KpiBarProps {
  baselineResponse: SimulateResponse | null;
  currentResponse: SimulateResponse | null;
  hasMeasuresApplied: boolean;
  viewMode: ViewMode;
  onChangeViewMode: (mode: ViewMode) => void;
  /** GRO-13: the overlay and mode toggles, at the end of the bar */
  children?: ReactNode;
}

function formatDelta(val: number | undefined, suffix = ''): string | null {
  if (val === undefined || val === 0) return null;
  const sign = val > 0 ? '+' : '';
  return `${sign}${val.toLocaleString()}${suffix}`;
}

export function KpiBar({
  baselineResponse,
  currentResponse,
  hasMeasuresApplied,
  viewMode,
  onChangeViewMode,
  children,
}: KpiBarProps) {
  // GRO-13: publish the bar's bottom edge so the cards below it never overlap it when it wraps
  const barRef = useRef<HTMLElement>(null);
  useEffect(() => {
    const el = barRef.current;
    if (!el) return;
    const set = () =>
      el.parentElement?.style.setProperty('--kpi-bottom', `${Math.round(el.getBoundingClientRect().bottom)}px`);
    set();
    const ro = new ResizeObserver(set);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const activeResponse =
    viewMode === 'baseline' || !hasMeasuresApplied ? baselineResponse : currentResponse;

  const kpis = activeResponse?.kpis;
  const delta = hasMeasuresApplied ? currentResponse?.kpis.delta_vs_baseline : null;

  const critHighCount = kpis
    ? (kpis.buildings_by_tier.Critical ?? 0) + (kpis.buildings_by_tier.High ?? 0)
    : 0;
  const floodedHa = kpis ? (kpis.flooded_area_m2 / 10000).toFixed(1) : '0.0';

  const deltaFloodedHa =
    delta?.flooded_area_m2 !== undefined && delta.flooded_area_m2 !== 0
      ? `${delta.flooded_area_m2 > 0 ? '+' : ''}${(delta.flooded_area_m2 / 10000).toFixed(2)} ha`
      : null;

  const deltaHighCrit = formatDelta(delta?.buildings_high_or_critical);
  const deltaDisplaced = formatDelta(delta?.people_displaced_est);
  const deltaPipes = formatDelta(delta?.sewer_overloaded_pipes);

  const totalRetainedM3 = Math.round(
    (kpis?.runoff_retained_m3 ?? 0) +
      (kpis?.intervention_storage_m3 ?? 0) +
      (kpis?.relief_sewer_m3 ?? 0),
  );
  const totalCostCad = kpis?.total_cost_cad ?? kpis?.cost_summary?.total_cost_cad ?? 0;
  const costPerM3 = kpis?.cost_summary?.cost_per_m3_retained_cad;

  return (
    <header ref={barRef} className="glass-panel top-kpi-bar" data-testid="top-kpi-bar">
      <div className="view-mode-switcher" role="group" aria-label="Comparison view mode">
        <button
          type="button"
          className={`view-mode-btn ${viewMode === 'baseline' ? 'active' : ''}`}
          onClick={() => onChangeViewMode('baseline')}
          data-testid="view-mode-baseline"
        >
          Baseline
        </button>
        <button
          type="button"
          className={`view-mode-btn ${viewMode === 'with_measures' ? 'active' : ''}`}
          disabled={!hasMeasuresApplied}
          onClick={() => onChangeViewMode('with_measures')}
          data-testid="view-mode-with-measures"
        >
          With measures
        </button>
        <button
          type="button"
          className={`view-mode-btn ${viewMode === 'delta' ? 'active-delta' : ''}`}
          disabled={!hasMeasuresApplied}
          onClick={() => onChangeViewMode('delta')}
          data-testid="view-mode-delta"
        >
          Δ depth
        </button>
      </div>

      <div className="kpi-grid">
        <div className="kpi-item">
          <span className="kpi-label">Critical + High</span>
          <div className="kpi-value-row">
            <span className="kpi-value" data-testid="kpi-high-critical">
              {critHighCount}
            </span>
            {deltaHighCrit && (
              <span
                className={
                  (delta?.buildings_high_or_critical ?? 0) <= 0
                    ? 'kpi-delta-good'
                    : 'kpi-delta-bad'
                }
                data-testid="kpi-delta-high-critical"
              >
                {deltaHighCrit}
              </span>
            )}
          </div>
        </div>

        <div className="kpi-item">
          <span className="kpi-label">Flooded</span>
          <div className="kpi-value-row">
            <span className="kpi-value" data-testid="kpi-flooded-area">
              {floodedHa} ha
            </span>
            {deltaFloodedHa && (
              <span
                className={
                  (delta?.flooded_area_m2 ?? 0) <= 0 ? 'kpi-delta-good' : 'kpi-delta-bad'
                }
                data-testid="kpi-delta-flooded-area"
              >
                {deltaFloodedHa}
              </span>
            )}
          </div>
        </div>

        <div className="kpi-item">
          <span className="kpi-label">Displaced</span>
          <div className="kpi-value-row">
            <span className="kpi-value" data-testid="kpi-people-displaced">
              {(kpis?.people_displaced_est ?? 0).toLocaleString()}
            </span>
            {deltaDisplaced && (
              <span
                className={
                  (delta?.people_displaced_est ?? 0) <= 0 ? 'kpi-delta-good' : 'kpi-delta-bad'
                }
                data-testid="kpi-delta-people-displaced"
              >
                {deltaDisplaced}
              </span>
            )}
          </div>
        </div>

        <div className="kpi-item">
          <span className="kpi-label">Retained</span>
          <div className="kpi-value-row">
            <span
              className="kpi-value"
              style={{ color: totalRetainedM3 > 0 ? '#34d399' : '#f8fafc' }}
              data-testid="kpi-runoff-retained"
            >
              {totalRetainedM3.toLocaleString()} m³
            </span>
          </div>
        </div>

        <div className="kpi-item">
          <span className="kpi-label">Overloaded pipes</span>
          <div className="kpi-value-row">
            <span className="kpi-value" data-testid="kpi-overloaded-pipes">
              {kpis?.sewer_overloaded_pipes ?? 0}
            </span>
            {deltaPipes && (
              <span
                className={
                  (delta?.sewer_overloaded_pipes ?? 0) <= 0
                    ? 'kpi-delta-good'
                    : 'kpi-delta-bad'
                }
                data-testid="kpi-delta-pipes"
              >
                {deltaPipes}
              </span>
            )}
          </div>
        </div>

        {(totalCostCad > 0 || hasMeasuresApplied) && (
          <div className="kpi-item">
            <span className="kpi-label">Cost (CAD)</span>
            <div className="kpi-value-row">
              <span
                className="kpi-value"
                style={{ color: totalCostCad > 0 ? '#fcd34d' : '#f8fafc' }}
                data-testid="kpi-total-cost"
              >
                {formatCad(totalCostCad)}
              </span>
              {costPerM3 !== null && costPerM3 !== undefined && (
                <span className="kpi-sub-note" data-testid="kpi-cost-per-m3">
                  ${Math.round(costPerM3).toLocaleString()}/m³
                </span>
              )}
            </div>
          </div>
        )}
      </div>
      {children}
    </header>
  );
}
