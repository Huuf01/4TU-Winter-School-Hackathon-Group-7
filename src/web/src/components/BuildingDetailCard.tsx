import type { ReactNode } from 'react';
import { Building2, CheckCircle2, Leaf, X } from 'lucide-react';
import { MEASURE_CATALOG } from '../services/localSurrogateEngine';
import type {
  BuildingFeatureProperties,
  BuildingResult,
  MeasureType,
} from '../types/contract';
import {
  COST_TIER_META,
  ROOF_MEASURE_COST_META,
  estimateRoofMeasureCost,
  formatCad,
} from '../utils/costCatalog';

interface BuildingDetailCardProps {
  buildingProps: BuildingFeatureProperties;
  currentResult: BuildingResult;
  baselineResult?: BuildingResult;
  stagedMeasure: MeasureType | null;
  onSelectMeasure: (bldgId: string, measure: MeasureType | null) => void;
  onClose: () => void;
  /** GRO-4: extra section shown at the top of the card (the GPU data centre panel) */
  extra?: ReactNode;
}

const ALL_MEASURES: MeasureType[] = [
  'cistern_disconnection',
  'blue_roof',
  'extensive_green_roof',
  'blue_green_roof',
];

function formatUseLabel(raw: string): string {
  return raw
    .split('_')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ');
}

export function BuildingDetailCard({
  buildingProps,
  currentResult,
  baselineResult,
  stagedMeasure,
  onSelectMeasure,
  onClose,
  extra,
}: BuildingDetailCardProps) {
  const depthDelta =
    baselineResult && baselineResult.depth_max_m !== currentResult.depth_max_m
      ? currentResult.depth_max_m - baselineResult.depth_max_m
      : null;

  const tierChanged =
    baselineResult && baselineResult.triage_tier !== currentResult.triage_tier;

  return (
    <aside className="glass-panel right-building-card compact-card" data-testid="building-detail-card">
      <div className="panel-header">
        <div className="panel-title-row">
          <div className="card-title">
            <Building2 size={16} color="#38bdf8" />
            <h2 className="panel-title" data-testid="detail-bldg-id">
              {buildingProps.bldg_id}
            </h2>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Close building details"
            data-testid="close-detail-card"
          >
            <X size={14} />
          </button>
        </div>

        <div className="card-meta">
          <span>
            {buildingProps.height_avg_m.toFixed(1)} m · ~{buildingProps.storeys_est} fl ·{' '}
            {Math.round(buildingProps.footprint_area_m2).toLocaleString()} m²
            {buildingProps.existing_green_roof && (
              <span
                className="green-roof-chip"
                title="Matched to a Toronto green-roof permit; a new extensive green roof is not offered"
                data-testid="detail-green-roof-status"
              >
                <Leaf size={11} /> green roof
              </span>
            )}
          </span>
          <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            {tierChanged && baselineResult && (
              <span style={{ fontSize: 10, color: '#94a3b8' }}>
                {baselineResult.triage_tier} →
              </span>
            )}
            <span
              className={`tier-badge tier-${currentResult.triage_tier}`}
              data-testid="detail-triage-tier"
            >
              {currentResult.triage_tier}
            </span>
          </div>
        </div>
      </div>

      <div className="panel-scroll">
        {extra}
        {/* 4 Triage Factors */}
        <div>
          <div className="section-label">
            <span>Why this tier</span>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 7 }}>
            <div className="factor-row" data-testid="factor-depth">
              <div className="control-row">
                <span style={{ color: '#cbd5e1' }}>Water depth</span>
                <span className="control-value">
                  {currentResult.depth_max_m.toFixed(2)} m
                  {depthDelta !== null && (
                    <span
                      style={{
                        marginLeft: 5,
                        color: depthDelta <= 0 ? '#34d399' : '#fb7185',
                        fontSize: 11,
                      }}
                    >
                      ({depthDelta > 0 ? '+' : ''}
                      {depthDelta.toFixed(2)} m)
                    </span>
                  )}
                </span>
              </div>
              <div className="factor-bar-track">
                <div
                  className="factor-bar-fill"
                  style={{ width: `${Math.round(currentResult.factors.depth * 100)}%` }}
                />
              </div>
            </div>

            <div className="factor-row" data-testid="factor-use">
              <div className="control-row">
                <span style={{ color: '#cbd5e1' }}>Use</span>
                <span className="control-value">
                  {formatUseLabel(currentResult.building_use)}
                </span>
              </div>
              <div className="factor-bar-track">
                <div
                  className="factor-bar-fill"
                  style={{ width: `${Math.round(currentResult.factors.use * 100)}%` }}
                />
              </div>
            </div>

            <div className="factor-row" data-testid="factor-displacement">
              <div className="control-row">
                <span style={{ color: '#cbd5e1' }}>People displaced</span>
                <span className="control-value">
                  {currentResult.people_displaced_est}
                </span>
              </div>
              <div className="factor-bar-track">
                <div
                  className="factor-bar-fill"
                  style={{
                    width: `${Math.round(currentResult.factors.displacement * 100)}%`,
                  }}
                />
              </div>
            </div>

            <div className="factor-row" data-testid="factor-damage">
              <div className="control-row">
                <span style={{ color: '#cbd5e1' }}>Damage</span>
                <span className="control-value" style={{ textTransform: 'capitalize' }}>
                  {currentResult.damage_band}
                </span>
              </div>
              <div className="factor-bar-track">
                <div
                  className="factor-bar-fill"
                  style={{ width: `${Math.round(currentResult.factors.damage * 100)}%` }}
                />
              </div>
            </div>
          </div>
        </div>

        {/* Eligible Roof Measures */}
        <div>
          <div className="section-label">
            <span>Roof measures</span>
            {stagedMeasure && (
              <button
                type="button"
                onClick={() => onSelectMeasure(buildingProps.bldg_id, null)}
                style={{
                  background: 'none',
                  border: 'none',
                  color: '#94a3b8',
                  cursor: 'pointer',
                  fontSize: 10,
                  textDecoration: 'underline',
                }}
                data-testid="clear-single-measure-btn"
              >
                Remove
              </button>
            )}
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            {ALL_MEASURES.map((mType) => {
              const def = MEASURE_CATALOG[mType];
              const costMeta = ROOF_MEASURE_COST_META[mType];
              const tierMeta = COST_TIER_META[costMeta.tier];
              const estCost = estimateRoofMeasureCost(mType, buildingProps.footprint_area_m2);
              const isEligible = currentResult.eligible_measures.includes(mType);
              const isSelected = stagedMeasure === mType;

              return (
                <button
                  key={mType}
                  type="button"
                  disabled={!isEligible}
                  className={`measure-option ${isSelected ? 'selected' : ''}`}
                  onClick={() =>
                    onSelectMeasure(buildingProps.bldg_id, isSelected ? null : mType)
                  }
                  title={
                    isEligible
                      ? def.description
                      : buildingProps.existing_green_roof && mType === 'extensive_green_roof'
                        ? 'Already has a permitted green roof.'
                        : 'Needs a larger flat roof.'
                  }
                  data-testid={`measure-toggle-${mType}`}
                >
                  <div className="control-row">
                    <span style={{ fontWeight: 600, display: 'flex', alignItems: 'center', gap: 5 }}>
                      {isSelected && <CheckCircle2 size={13} color="#34d399" />}
                      {def.label}
                      <span className={`cost-tier-pill cost-tier-${costMeta.tier}`}>
                        {tierMeta.symbol}
                      </span>
                    </span>
                    <span className="measure-cost">
                      <span style={{ color: '#6ee7b7' }}>{def.retentionMm} mm</span>
                      {isEligible && <span style={{ color: tierMeta.color }}> · ~{formatCad(estCost)}</span>}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </aside>
  );
}
