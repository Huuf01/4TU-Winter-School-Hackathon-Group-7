import { CheckCircle2, Droplets, X } from 'lucide-react';
import type { PipeResult, SewerFeatureProperties } from '../types/contract';
import {
  COST_TIER_META,
  DEFAULT_TANK_VOLUME_M3,
  INTERVENTION_META,
  estimateSewerReliefCost,
  estimateTankCost,
  formatCad,
} from '../utils/costCatalog';

interface SewerDetailCardProps {
  sewerProps: SewerFeatureProperties;
  currentPipe?: PipeResult | null;
  baselinePipe?: PipeResult | null;
  hasTank: boolean;
  hasRelief: boolean;
  onToggleTank: (pipeId: string) => void;
  onToggleRelief: (pipeId: string) => void;
  onClose: () => void;
}

const STATUS_STYLE: Record<string, { label: string; color: string; bg: string; border: string }> = {
  surcharged: {
    label: 'Surcharged',
    color: '#fca5a5',
    bg: 'rgba(239, 68, 68, 0.2)',
    border: 'rgba(239, 68, 68, 0.55)',
  },
  inlets_full: {
    label: 'Inlets full',
    color: '#fdba74',
    bg: 'rgba(249, 115, 22, 0.2)',
    border: 'rgba(249, 115, 22, 0.55)',
  },
  high: {
    label: 'High load',
    color: '#fde047',
    bg: 'rgba(234, 179, 8, 0.2)',
    border: 'rgba(234, 179, 8, 0.5)',
  },
  ok: {
    label: 'OK',
    color: '#86efac',
    bg: 'rgba(34, 197, 94, 0.18)',
    border: 'rgba(34, 197, 94, 0.45)',
  },
  not_modelled: {
    label: 'Not modelled',
    color: '#cbd5e1',
    bg: 'rgba(100, 116, 139, 0.24)',
    border: 'rgba(148, 163, 184, 0.4)',
  },
};

export function SewerDetailCard({
  sewerProps,
  currentPipe,
  baselinePipe,
  hasTank,
  hasRelief,
  onToggleTank,
  onToggleRelief,
  onClose,
}: SewerDetailCardProps) {
  const pipeId = sewerProps.pipe_id;
  const status = currentPipe?.status ?? 'not_modelled';
  const isModelled = status !== 'not_modelled';
  const badge = STATUS_STYLE[status] ?? STATUS_STYLE.not_modelled;
  const lengthM = sewerProps.length_m ?? 65;

  const tankMeta = INTERVENTION_META.underground_tank;
  const reliefMeta = INTERVENTION_META.sewer_relief;
  const highTier = COST_TIER_META.high;

  const tankCost = estimateTankCost(DEFAULT_TANK_VOLUME_M3);
  const reliefCost = estimateSewerReliefCost(lengthM);

  const loadPct =
    currentPipe?.load_ratio !== null && currentPipe?.load_ratio !== undefined
      ? Math.round(currentPipe.load_ratio * 100)
      : null;
  const baseLoadPct =
    baselinePipe?.load_ratio !== null && baselinePipe?.load_ratio !== undefined
      ? Math.round(baselinePipe.load_ratio * 100)
      : null;

  return (
    <aside className="glass-panel right-building-card compact-card" data-testid="sewer-detail-card">
      <div className="panel-header">
        <div className="panel-title-row">
          <div className="card-title">
            <Droplets size={16} color="#a855f7" />
            <h2 className="panel-title" data-testid="detail-pipe-id">
              Pipe {pipeId}
            </h2>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Close sewer pipe details"
            data-testid="close-sewer-card"
          >
            <X size={14} />
          </button>
        </div>

        <div className="card-meta">
          <span>
            {sewerProps.flow_type || 'Unknown'} · {sewerProps.diameter_mm ?? '?'} mm ·{' '}
            {Math.round(lengthM)} m
          </span>
          <span
            className="tier-badge"
            style={{
              color: badge.color,
              background: badge.bg,
              border: `1px solid ${badge.border}`,
              fontSize: 10,
            }}
            title={status === 'not_modelled' ? 'Sanitary or overflow pipe: takes no street water' : undefined}
            data-testid="detail-pipe-status"
          >
            {badge.label}
          </span>
        </div>
      </div>

      <div className="panel-scroll">
        <div className="factor-row">
          <div className="control-row">
            <span style={{ color: '#cbd5e1' }}>Load</span>
            <span className="control-value">
              {loadPct !== null ? `${loadPct}%` : '—'}
              {baseLoadPct !== null && loadPct !== null && baseLoadPct !== loadPct && (
                <span style={{ marginLeft: 6, color: '#34d399', fontSize: 11 }}>
                  (was {baseLoadPct}%)
                </span>
              )}
            </span>
          </div>
          <div className="factor-bar-track">
            <div
              className="factor-bar-fill"
              style={{
                width: `${Math.min(100, loadPct ?? 0)}%`,
                background:
                  (loadPct ?? 0) > 100
                    ? '#ef4444'
                    : (loadPct ?? 0) >= 80
                      ? '#eab308'
                      : '#22c55e',
              }}
            />
          </div>
          <div className="control-row measure-spec">
            <span>
              Inlets{' '}
              {currentPipe?.inlet_ratio !== null && currentPipe?.inlet_ratio !== undefined
                ? `${Math.round(currentPipe.inlet_ratio * 100)}%`
                : '—'}
            </span>
            <span>
              {currentPipe?.capacity_m3s !== undefined ? `${currentPipe.capacity_m3s.toFixed(2)} m³/s` : '—'}
            </span>
          </div>
        </div>

        <div>
          <div className="section-label">
            <span>Grey infrastructure</span>
            {!isModelled && <span>storm or combined pipes only</span>}
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <button
              type="button"
              disabled={!isModelled}
              className={`measure-option ${hasTank ? 'selected' : ''}`}
              onClick={() => onToggleTank(pipeId)}
              title={`${tankMeta.description} ${tankMeta.defaultSpecs}`}
              data-testid="toggle-underground-tank-btn"
            >
              <div className="control-row">
                <span style={{ fontWeight: 600, display: 'flex', alignItems: 'center', gap: 6 }}>
                  {hasTank && <CheckCircle2 size={14} color="#34d399" />}
                  {tankMeta.label}
                  <span className="cost-tier-pill cost-tier-high">{highTier.symbol}</span>
                </span>
                <span style={{ fontSize: 11, color: '#fda4af', fontWeight: 700 }}>
                  ~{formatCad(tankCost)}
                </span>
              </div>
              <div className="measure-spec">{tankMeta.defaultSpecs}</div>
            </button>

            <button
              type="button"
              disabled={!isModelled}
              className={`measure-option ${hasRelief ? 'selected' : ''}`}
              onClick={() => onToggleRelief(pipeId)}
              title={`${reliefMeta.description} ${reliefMeta.defaultSpecs}`}
              data-testid="toggle-sewer-relief-btn"
            >
              <div className="control-row">
                <span style={{ fontWeight: 600, display: 'flex', alignItems: 'center', gap: 6 }}>
                  {hasRelief && <CheckCircle2 size={14} color="#34d399" />}
                  {reliefMeta.label}
                  <span className="cost-tier-pill cost-tier-high">{highTier.symbol}</span>
                </span>
                <span style={{ fontSize: 11, color: '#fda4af', fontWeight: 700 }}>
                  ~{formatCad(reliefCost)}
                </span>
              </div>
              <div className="measure-spec">{reliefMeta.defaultSpecs}</div>
            </button>
          </div>
        </div>
      </div>
    </aside>
  );
}
