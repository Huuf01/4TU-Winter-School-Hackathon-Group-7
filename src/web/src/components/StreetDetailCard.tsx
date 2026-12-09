import { CheckCircle2, Trees, X } from 'lucide-react';
import type { StreetFeatureProperties } from '../types/contract';
import {
  COST_TIER_META,
  INTERVENTION_META,
  estimateStreetCorridorCost,
  formatCad,
} from '../utils/costCatalog';

interface StreetDetailCardProps {
  streetProps: StreetFeatureProperties;
  hasCorridor: boolean;
  onToggleCorridor: (streetId: string) => void;
  onClose: () => void;
}

export function StreetDetailCard({
  streetProps,
  hasCorridor,
  onToggleCorridor,
  onClose,
}: StreetDetailCardProps) {
  const streetIdStr = String(streetProps.street_id);
  const lengthM = streetProps.length_m ?? 120;
  const estCost = estimateStreetCorridorCost(lengthM);
  const meta = INTERVENTION_META.green_infiltration_corridor;
  const tierMeta = COST_TIER_META[meta.tier];

  return (
    <aside className="glass-panel right-building-card" data-testid="street-detail-card">
      <div className="panel-header">
        <div className="panel-title-row">
          <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
            <Trees size={16} color="#10b981" />
            <h2 className="panel-title" data-testid="detail-street-name">
              {streetProps.name || `Street #${streetIdStr}`}
            </h2>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Close street details"
            data-testid="close-street-card"
          >
            <X size={14} />
          </button>
        </div>

        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            marginTop: 8,
            gap: 8,
          }}
        >
          <span style={{ fontSize: 11, color: '#94a3b8' }}>
            {streetProps.road_class || 'Right-of-Way'} · {Math.round(lengthM)} m
          </span>
          <span className={`cost-tier-badge cost-tier-${meta.tier}`}>
            {tierMeta.label}
          </span>
        </div>
      </div>

      <div className="panel-scroll">
        <div className="sandbox-box">
          <div style={{ fontSize: 11, color: '#cbd5e1', lineHeight: 1.45 }}>
            Street corridor ID <code>{streetIdStr}</code> is eligible for right-of-way surface
            stormwater retention and infiltration.
          </div>
        </div>

        <div>
          <div className="section-label">
            <span>Street Corridor Intervention</span>
            <span style={{ color: tierMeta.color }}>{tierMeta.symbol}</span>
          </div>

          <button
            type="button"
            className={`measure-option ${hasCorridor ? 'selected' : ''}`}
            onClick={() => onToggleCorridor(streetIdStr)}
            data-testid="toggle-green-corridor-btn"
          >
            <div className="control-row">
              <span style={{ fontWeight: 600, display: 'flex', alignItems: 'center', gap: 6 }}>
                {hasCorridor && <CheckCircle2 size={14} color="#34d399" />}
                {meta.label}
                <span className={`cost-tier-pill cost-tier-${meta.tier}`}>{tierMeta.symbol}</span>
              </span>
              <span style={{ fontSize: 11, color: '#fcd34d', fontWeight: 700 }}>
                ~{formatCad(estCost)}
              </span>
            </div>
            <div style={{ fontSize: 10, color: '#94a3b8', marginTop: 4 }}>{meta.description}</div>
            <div style={{ fontSize: 10, color: '#6ee7b7', marginTop: 4 }}>{meta.defaultSpecs}</div>
          </button>
        </div>
      </div>
    </aside>
  );
}
