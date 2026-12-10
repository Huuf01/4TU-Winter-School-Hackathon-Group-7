import { useEffect, useRef, type ReactNode } from 'react';
import type { SimulateResponse, ViewMode } from '../types/contract';
import { formatCad } from '../utils/costCatalog';
import type { ReplayScenario, ReplayStep } from '../types/replay';

/** Stage 2: while the replay runs, the bar shows the numbers of the slider step. */
export interface ReplayKpis {
  scenario: ReplayScenario;
  onChangeScenario: (s: ReplayScenario) => void;
  /** the step of the chosen scenario, and the same step without measures (for the differences) */
  step: ReplayStep | null;
  baseStep: ReplayStep | null;
}

function ReplayKpiItem({
  label,
  value,
  base,
  unit = '',
  title,
  testId,
}: {
  label: string;
  value: number | undefined;
  base?: number;
  unit?: string;
  title: string;
  testId: string;
}) {
  const diff = value !== undefined && base !== undefined ? Math.round(value - base) : 0;
  return (
    <div className="kpi-item" title={title}>
      <span className="kpi-label">{label}</span>
      <div className="kpi-value-row">
        <span className="kpi-value" data-testid={testId}>
          {value === undefined ? '–' : `${Math.round(value).toLocaleString()}${unit}`}
        </span>
        {diff !== 0 && (
          <span className={diff < 0 ? 'kpi-delta-good' : 'kpi-delta-bad'}>
            {diff > 0 ? '+' : ''}
            {diff.toLocaleString()}
          </span>
        )}
      </div>
    </div>
  );
}

interface KpiBarProps {
  baselineResponse: SimulateResponse | null;
  currentResponse: SimulateResponse | null;
  hasMeasuresApplied: boolean;
  viewMode: ViewMode;
  onChangeViewMode: (mode: ViewMode) => void;
  /** Stage 2: set while the replay tab is active */
  replay?: ReplayKpis | null;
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
  replay = null,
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

  if (replay) {
    const s = replay.step;
    const b = replay.scenario === 'none' ? null : replay.baseStep;
    return (
      <header ref={barRef} className="glass-panel top-kpi-bar" data-testid="top-kpi-bar">
        <div className="view-mode-switcher" role="group" aria-label="Replay scenario">
          <button
            type="button"
            className={`view-mode-btn ${replay.scenario === 'none' ? 'active' : ''}`}
            onClick={() => replay.onChangeScenario('none')}
            data-testid="replay-scenario-none"
          >
            No measures
          </button>
          <button
            type="button"
            className={`view-mode-btn ${replay.scenario === 'passive_street' ? 'active' : ''}`}
            onClick={() => replay.onChangeScenario('passive_street')}
            title="Passive roof storage on every roof of the area (83 mm, an upper bound) plus 10 street measures: the solution after the budget cuts"
            data-testid="replay-scenario-passive-street"
          >
            Roofs + street
          </button>
        </div>

        <div className="kpi-grid">
          <ReplayKpiItem
            label="At risk now"
            value={s?.at_risk_now}
            base={b?.at_risk_now}
            title="Buildings on a sewer over capacity now, or in tier Critical or High of the surface picture for the rain so far"
            testId="kpi-replay-at-risk-now"
          />
          <ReplayKpiItem
            label="Within 1 h"
            value={s?.at_risk_within_hour}
            base={b?.at_risk_within_hour}
            title="Buildings not at risk now that are at risk in one of the next 12 steps (recorded rain as a perfect forecast)"
            testId="kpi-replay-within-hour"
          />
          <ReplayKpiItem
            label="Overloaded pipes"
            value={s?.sewers.pipes_over_capacity}
            base={b?.sewers.pipes_over_capacity}
            title="Sewer pipes over capacity with the runoff of the last 60 minutes"
            testId="kpi-replay-pipes"
          />
          <ReplayKpiItem
            label="Displaced"
            value={s?.surface.people_displaced}
            base={b?.surface.people_displaced}
            title="People displaced (estimate) for the rain so far"
            testId="kpi-replay-displaced"
          />
          <ReplayKpiItem
            label="Retained"
            value={s?.roofs.held_of_this_storm_m3}
            unit=" m³"
            title="Water of this storm held on the roofs at this step. Every roof with an 83 mm store is an upper bound."
            testId="kpi-replay-held"
          />
        </div>
        {children}
      </header>
    );
  }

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
