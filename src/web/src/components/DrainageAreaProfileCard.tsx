import { Activity, MapPin, X } from 'lucide-react';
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
  { key: 'unpaved', label: 'Unpaved', color: '#22c55e' },
];

function formatPct(val: number | null | undefined): string {
  if (val == null || Number.isNaN(val)) return '—';
  return `${Math.round(val * 100)}%`;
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
                <strong style={{ color: '#f8fafc', fontVariantNumeric: 'tabular-nums' }}>
                  {formatPct(val)}
                </strong>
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
    : 'Active storm';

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
          <span className="area-badge area-badge-rank" data-testid="area-profile-rank">
            {area.risk_rank != null ? `#${area.risk_rank}` : 'Unranked'}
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
          </div>
          <div className="area-stat-box">
            <span className="area-stat-label">Combined</span>
            <strong className="area-stat-val">{Math.round(area.combined_share * 100)}%</strong>
          </div>
          <div className="area-stat-box">
            <span className="area-stat-label">Exposed (Synth.)</span>
            <strong className="area-stat-val">
              {area.exposed_design != null ? Math.round(area.exposed_design) : '—'}
            </strong>
          </div>
          <div className="area-stat-box">
            <span className="area-stat-label">Exposed (Hist.)</span>
            <strong className="area-stat-val">
              {area.exposed_hist != null ? area.exposed_hist.toFixed(1) : '—'}
            </strong>
          </div>
        </div>

        {/* Synthetic storm 4-source shares + city-wide reference tick */}
        <SourceShareBlock
          title="Synthetic Storm Profile"
          subtitle="80 mm / 2 h"
          shares={designShares}
          refShares={reference?.city.design.load_share}
          testId="area-design-shares"
        />

        {/* Historic storm 4-source shares + city-wide reference tick */}
        <SourceShareBlock
          title="Historic Storm Profile"
          subtitle="14 storms"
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
              Tracing {area.area_id}...
            </div>
          ) : traceResult ? (
            <>
              <div className="trace-shares-grid" data-testid="trace-numeric-shares">
                {SOURCE_ROWS.map((row) => {
                  const share = traceResult.kpis.contribution_share[row.key];
                  return (
                    <div key={row.key} className="trace-share-cell">
                      <span className="trace-share-label" style={{ color: row.color }}>
                        {row.label}
                      </span>
                      <strong className="trace-share-pct">{formatPct(share)}</strong>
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
                  exposed
                </span>
              </div>

              {traceResult.top_roofs.length > 0 && (
                <div style={{ marginTop: 8 }}>
                  <div style={{ fontSize: 10, color: '#94a3b8', textTransform: 'uppercase', marginBottom: 4 }}>
                    Top Roofs
                  </div>
                  <div className="top-roofs-list" data-testid="trace-top-roofs-list">
                    {traceResult.top_roofs.slice(0, 3).map((roof) => (
                      <div key={`${roof.rank}-${roof.pipe_id}`} className="top-roof-row">
                        <span style={{ color: '#22d3ee', fontWeight: 700 }}>#{roof.rank}</span>
                        <span>{roof.roof_m2.toLocaleString()} m²</span>
                        <span style={{ fontWeight: 600 }}>
                          {roof.attributed_exposed_buildings.toFixed(1)} exp.
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          ) : null}
        </div>
      </div>
    </aside>
  );
}
