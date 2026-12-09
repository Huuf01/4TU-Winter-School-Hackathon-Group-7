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
    <aside className="glass-panel right-building-card compact-card" data-testid="street-detail-card">
      <div className="panel-header">
        <div className="panel-title-row">
          <div className="card-title">
            <Trees size={16} color="#10b981" />
            <h2 className="panel-title" data-testid="detail-street-name" title={`Street id ${streetIdStr}`}>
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
        <div className="card-meta">
          <span>
            {streetProps.road_class || 'Right-of-way'} · {Math.round(lengthM)} m
          </span>
        </div>
      </div>

      <div className="panel-scroll">
        <button
          type="button"
          className={`measure-option ${hasCorridor ? 'selected' : ''}`}
          onClick={() => onToggleCorridor(streetIdStr)}
          title={`${meta.description} ${meta.defaultSpecs}`}
          data-testid="toggle-green-corridor-btn"
        >
          <div className="control-row">
            <span className="measure-name">
              {hasCorridor && <CheckCircle2 size={14} color="#34d399" />}
              {meta.label}
              <span className={`cost-tier-pill cost-tier-${meta.tier}`}>{tierMeta.symbol}</span>
            </span>
            <span className="measure-cost" style={{ color: tierMeta.color }}>
              ~{formatCad(estCost)}
            </span>
          </div>
          <div className="measure-spec">{meta.defaultSpecs}</div>
        </button>
      </div>
    </aside>
  );
}
