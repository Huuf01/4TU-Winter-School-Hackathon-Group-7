import { Activity, AlertTriangle, MapPin, X } from 'lucide-react';
import type {
  DrainageAreaProfile,
  DrainageReference,
  DrainageSourceKey,
  DrainageSourceShares,
  TraceResponse,
} from '../types/contract';

interface DrainageAreaProfileCardProps {
  area: DrainageAreaProfile;
  reference: DrainageReference | null;
  traceResult: TraceResponse | null;
  isTracing: boolean;
  traceError: string | null;
  onClose: () => void;
}

const SOURCE_ROWS: Array<{
  key: DrainageSourceKey;
  label: string;
  color: string;
}> = [
  { key: 'roofs', label: 'Roofs', color: '#38bdf8' },
  { key: 'other_paved', label: 'Other paved', color: '#f59e0b' },
  { key: 'roads', label: 'Roads', color: '#a855f7' },
  { key: 'unpaved', label: 'Unpaved ground', color: '#22c55e' },
];

const FALLBACK_LIMITS =
  'Screening arithmetic without hydraulics: no surcharge, backwater or travel time; nearest sewer assumed for every roof. See docs/contribution-tracing.md.';

function formatPct(val: number | null | undefined): string {
  if (val == null || Number.isNaN(val)) return '—';
  return `${Math.round(val * 100)}%`;
}

function formatNum(val: number | null | undefined, digits = 0): string {
  if (val == null || Number.isNaN(val)) return '—';
  return val.toFixed(digits);
}

interface SourceShareBlockProps {
  title: string;
  subtitle: string;
  shares: DrainageSourceShares;
  refShares?: DrainageSourceShares;
  testId: string;
}

function SourceShareBlock({ title, subtitle, shares, refShares, testId }: SourceShareBlockProps) {
  return (
    <div className="area-profile-section" data-testid={testId}>
      <div className="control-row" style={{ marginBottom: 6 }}>
        <span style={{ fontWeight: 700, fontSize: 12, color: '#f8fafc' }}>{title}</span>
        <span style={{ fontSize: 10, color: '#94a3b8' }}>{subtitle}</span>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 7 }}>
        {SOURCE_ROWS.map((row) => {
          const val = shares[row.key];
          const pct = val != null ? Math.max(0, Math.min(100, val * 100)) : 0;
          const refVal = refShares?.[row.key] ?? null;
          const refPct = refVal != null ? Math.max(0, Math.min(100, refVal * 100)) : null;

          return (
            <div key={row.key}>
              <div className="control-row" style={{ fontSize: 11, marginBottom: 3 }}>
                <span style={{ color: '#cbd5e1' }}>{row.label}</span>
                <span style={{ display: 'flex', alignItems: 'baseline', gap: 6 }}>
                  <strong style={{ color: '#f8fafc', fontVariantNumeric: 'tabular-nums' }}>
                    {formatPct(val)}
                  </strong>
                  {refPct != null && (
                    <span
                      style={{ fontSize: 10, color: '#64748b', fontVariantNumeric: 'tabular-nums' }}
                      title="City-wide reference share for comparison"
                    >
                      ref {Math.round(refPct)}%
                    </span>
                  )}
                </span>
              </div>
              <div className="source-bar-track">
                <div
                  className="source-bar-fill"
                  style={{ width: `${pct}%`, background: row.color }}
                />
                {refPct != null && (
                  <div
                    className="source-bar-ref-tick"
                    style={{ left: `${refPct}%` }}
                    title={`City-wide reference: ${Math.round(refPct)}%`}
                  />
                )}
              </div>
            </div>
          );
        })}
      </div>

      {refShares && (
        <div className="source-ref-legend">
          <span className="source-ref-tick-sample" />
          <span>Vertical tick = city-wide reference line</span>
        </div>
      )}
    </div>
  );
}

export function DrainageAreaProfileCard({
  area,
  reference,
  traceResult,
  isTracing,
  traceError,
  onClose,
}: DrainageAreaProfileCardProps) {
  const isRoofDom = area.type_design === 'roof-dominated';
  const isNoOverload = area.type_design === 'no overload';

  const designShares: DrainageSourceShares = {
    roofs: area.load_share_roofs_design,
    other_paved: area.load_share_other_paved_design,
    roads: area.load_share_roads_design,
    unpaved: area.load_share_unpaved_design,
  };

  const histShares: DrainageSourceShares = {
    roofs: area.load_share_roofs_hist,
    other_paved: area.load_share_other_paved_hist,
    roads: area.load_share_roads_hist,
    unpaved: area.load_share_unpaved_hist,
  };

  const stormLabel = traceResult
    ? traceResult.storm.type === 'historic' && traceResult.storm.storm
      ? `Historic ${traceResult.storm.storm}`
      : `${traceResult.storm.total_mm ?? 80} mm / ${traceResult.storm.duration_h ?? 2} h`
    : 'Active viewer storm';

  return (
    <aside className="glass-panel right-area-card" data-testid="drainage-area-profile-card">
      <div className="panel-header">
        <div className="panel-title-row">
          <div style={{ display: 'flex', alignItems: 'center', gap: 7, minWidth: 0 }}>
            <MapPin size={16} color="#38bdf8" style={{ flexShrink: 0 }} />
            <h2
              className="panel-title"
              style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
              data-testid="area-profile-name"
            >
              {area.name}
            </h2>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Close drainage area profile"
            data-testid="close-area-profile"
          >
            <X size={14} />
          </button>
        </div>

        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: 6,
            marginTop: 8,
          }}
        >
          <span className="area-badge area-badge-id">{area.area_id}</span>
          <span className="area-badge area-badge-rank" data-testid="area-profile-rank">
            {area.risk_rank != null ? `Risk Rank #${area.risk_rank} / 277` : 'Unranked'}
          </span>
          <span
            className={`area-badge ${
              isRoofDom
                ? 'area-badge-roof'
                : isNoOverload
                  ? 'area-badge-neutral'
                  : 'area-badge-ground'
            }`}
            data-testid="area-profile-type"
          >
            {area.type_design}
          </span>
        </div>
      </div>

      <div className="panel-scroll">
        {/* Key screening metrics */}
        <div className="area-stats-grid" data-testid="area-profile-stats">
          <div className="area-stat-box">
            <span className="area-stat-label">Buildings</span>
            <strong className="area-stat-val">{area.n_buildings.toLocaleString()}</strong>
            <span className="area-stat-sub">
              {area.buildings_per_ha.toFixed(1)}/ha · {area.area_km2.toFixed(2)} km²
            </span>
          </div>
          <div className="area-stat-box">
            <span className="area-stat-label">Combined Sewers</span>
            <strong className="area-stat-val">{Math.round(area.combined_share * 100)}%</strong>
            <span className="area-stat-sub">{area.sewer_system}</span>
          </div>
          <div className="area-stat-box">
            <span className="area-stat-label">Exposed (Design)</span>
            <strong className="area-stat-val">
              {area.exposed_design != null ? Math.round(area.exposed_design) : '—'}
            </strong>
            <span className="area-stat-sub">
              {area.buildings_on_overloaded_design != null
                ? `${Math.round(area.buildings_on_overloaded_design)} on overloaded pipes`
                : '80 mm in 2 h'}
            </span>
          </div>
          <div className="area-stat-box">
            <span className="area-stat-label">Exposed (Hist. Mean)</span>
            <strong className="area-stat-val">
              {area.exposed_hist != null ? area.exposed_hist.toFixed(1) : '—'}
            </strong>
            <span className="area-stat-sub">
              {area.storms_hit_observed != null
                ? `Hit in ${area.storms_hit_observed} obs. storms`
                : '14 historic storms'}
            </span>
          </div>
        </div>

        {area.n_parts > 1 && area.largest_part_share < 0.9 && (
          <div className="area-interlock-note">
            Split geometry ({area.n_parts} parts, largest {Math.round(area.largest_part_share * 100)}
            %): old-city sewers interlock with neighbouring areas.
          </div>
        )}

        {/* Screening interpretation */}
        <div className="area-measure-hint">
          {isNoOverload ? (
            <span>No overloaded street-water pipes in this area under baseline screening.</span>
          ) : isRoofDom ? (
            <span>
              <strong>Leading source: {area.leading_source_design}.</strong> Roof measures address
              the largest share of overloaded sewer load here.
            </span>
          ) : (
            <span>
              <strong>Leading source: {area.leading_source_design}.</strong> Street and ground
              measures address the largest share of overloaded sewer load here.
            </span>
          )}
        </div>

        {/* Design storm 4-source shares + city-wide reference tick */}
        <SourceShareBlock
          title="Design Storm Source Profile"
          subtitle="80 mm in 2 h"
          shares={designShares}
          refShares={reference?.city.design.load_share}
          testId="area-design-shares"
        />

        {/* Historic storms 4-source shares + city-wide reference tick */}
        <SourceShareBlock
          title="Historic Storms Source Profile"
          subtitle="Mean of 14 storms"
          shares={histShares}
          refShares={reference?.city.hist.load_share}
          testId="area-historic-shares"
        />

        {/* Live POST /trace result for active viewer storm */}
        <div className="area-profile-section" data-testid="trace-result-section">
          <div className="control-row" style={{ marginBottom: 6 }}>
            <span style={{ display: 'flex', alignItems: 'center', gap: 5, fontWeight: 700, fontSize: 12 }}>
              <Activity size={13} color="#22d3ee" />
              Live Contribution Trace
            </span>
            <span style={{ fontSize: 10, color: '#7dd3fc' }}>
              {isTracing ? 'Tracing...' : traceResult ? `${traceResult.seconds} s` : stormLabel}
            </span>
          </div>

          {traceError ? (
            <div className="trace-error-box" data-testid="trace-error">
              {traceError}
            </div>
          ) : isTracing && !traceResult ? (
            <div style={{ fontSize: 11, color: '#94a3b8' }}>
              Running contribution trace for {area.area_id}...
            </div>
          ) : traceResult ? (
            <>
              <div style={{ fontSize: 11, color: '#94a3b8', marginBottom: 8 }}>
                {stormLabel} · median rain {traceResult.storm.rain_mm.total_median} mm (peak 60m{' '}
                {traceResult.storm.rain_mm.peak60_median} mm)
              </div>

              <div className="trace-shares-grid" data-testid="trace-numeric-shares">
                {SOURCE_ROWS.map((row) => {
                  const share = traceResult.kpis.contribution_share[row.key];
                  const exp = traceResult.kpis.contribution_exposed_buildings[row.key];
                  return (
                    <div key={row.key} className="trace-share-cell">
                      <span className="trace-share-label" style={{ color: row.color }}>
                        {row.label}
                      </span>
                      <strong className="trace-share-pct">{formatPct(share)}</strong>
                      <span className="trace-share-exp">{formatNum(exp, 1)} bldgs</span>
                    </div>
                  );
                })}
              </div>

              <div className="trace-counts-row">
                <span>
                  <strong style={{ color: '#f97316' }}>
                    {traceResult.kpis.pipes_overloaded_with_receivers}
                  </strong>{' '}
                  overloaded pipes
                </span>
                <span>
                  <strong style={{ color: '#fbbf24' }}>
                    {traceResult.kpis.buildings_on_overloaded_pipes}
                  </strong>{' '}
                  exposed bldgs ({traceResult.kpis.exposed_buildings.toFixed(1)} wtd)
                </span>
                <span>
                  <strong style={{ color: '#22d3ee' }}>{traceResult.top_roofs.length}</strong> top
                  roofs
                </span>
              </div>

              {traceResult.top_roofs.length > 0 && (
                <div style={{ marginTop: 8 }}>
                  <div style={{ fontSize: 10, color: '#94a3b8', textTransform: 'uppercase', marginBottom: 4 }}>
                    Top Contributing Roofs (on map in cyan)
                  </div>
                  <div className="top-roofs-list" data-testid="trace-top-roofs-list">
                    {traceResult.top_roofs.slice(0, 5).map((roof) => (
                      <div key={`${roof.rank}-${roof.pipe_id}`} className="top-roof-row">
                        <span style={{ color: '#22d3ee', fontWeight: 700 }}>#{roof.rank}</span>
                        <span>{roof.roof_m2.toLocaleString()} m²</span>
                        <span style={{ color: '#94a3b8' }}>{roof.pipe_id}</span>
                        <span style={{ fontWeight: 600 }}>
                          {roof.attributed_exposed_buildings.toFixed(2)} exp.
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          ) : null}
        </div>

        {/* Mandatory limits disclaimer */}
        <div className="trace-limits-box" data-testid="trace-limits-note">
          <AlertTriangle size={13} color="#fbbf24" style={{ flexShrink: 0, marginTop: 1 }} />
          <span>{traceResult?.limits ?? FALLBACK_LIMITS}</span>
        </div>
      </div>
    </aside>
  );
}
