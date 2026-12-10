import { Activity } from 'lucide-react';
import type { DrainageAreaProfile, DrainageLeadingSource } from '../types/contract';

export const TOP_3_AREAS = [
  {
    areaId: 'DA034',
    bundle: 'da034',
    slot: 1,
    fallbackName: 'Birchcliffe-Cliffside 2',
    fallbackSource: 'other paved' as DrainageLeadingSource,
    fallbackExposed: 351,
  },
  {
    areaId: 'DA036',
    bundle: 'da036',
    slot: 3,
    fallbackName: 'Briar Hill-Belgravia',
    fallbackSource: 'other paved' as DrainageLeadingSource,
    fallbackExposed: 312,
  },
  // Viewer copy: Wychwood (roofs lead the sewer load) replaces Rockcliffe-Smythe 2 (DA208, dropped
  // by the team). `slot` is the area's risk rank among the drainage areas (profiles: risk_rank).
  {
    areaId: 'DA272',
    bundle: 'da272',
    slot: 13,
    fallbackName: 'Wychwood',
    fallbackSource: 'roofs' as DrainageLeadingSource,
    fallbackExposed: 157,
  },
] as const;

export const TOP_3_AREA_IDS: string[] = TOP_3_AREAS.map((a) => a.areaId);

export function bundleForAreaId(areaId: string): string {
  return TOP_3_AREAS.find((a) => a.areaId === areaId)?.bundle ?? 'da034';
}

interface DrainageAreasPanelProps {
  activeAreaId: string;
  areas: DrainageAreaProfile[];
  showAreaProfileCard: boolean;
  isLoading: boolean;
  loadError: string | null;
  onSelectTopArea: (areaId: string) => void;
  onToggleProfileCard: () => void;
  /** Stage 1: fly out to the whole city / to one drainage area of the ranking */
  onShowCity?: () => void;
  onShowArea?: (area: DrainageAreaProfile) => void;
}

export function DrainageAreasPanel({
  activeAreaId,
  areas,
  showAreaProfileCard,
  isLoading,
  loadError,
  onSelectTopArea,
  onToggleProfileCard,
  onShowCity,
  onShowArea,
}: DrainageAreasPanelProps) {
  const areaById = new Map(areas.map((a) => [a.area_id, a]));
  const ranked = areas
    .filter((a) => a.risk_rank != null)
    .sort((a, b) => (a.risk_rank ?? 0) - (b.risk_rank ?? 0));
  const top = ranked.slice(0, 10);

  return (
    <div>
      <div className="section-label">
        <span>Study Areas · risk rank</span>
      </div>

      <div className="sandbox-box">
        <div className="retrofit-list" style={{ maxHeight: 'none' }} data-testid="top-3-areas-list">
          {TOP_3_AREAS.map((item) => {
            const prof = areaById.get(item.areaId);
            const name = prof?.name ?? item.fallbackName;
            const isSelected = activeAreaId === item.areaId;

            return (
              <button
                key={item.areaId}
                type="button"
                className={`retrofit-row ${isSelected ? 'selected' : ''}`}
                onClick={() => onSelectTopArea(item.areaId)}
                data-testid={`top-area-btn-${item.areaId}`}
              >
                <span className="retrofit-rank" title="Risk rank among the 282 drainage areas">
                  {prof?.risk_rank ?? item.slot}
                </span>
                <span className="retrofit-name">{name}</span>
              </button>
            );
          })}
        </div>

        <button
          type="button"
          className={`btn btn-compact ${showAreaProfileCard ? 'btn-areas-active' : 'btn-secondary'}`}
          onClick={onToggleProfileCard}
          data-testid="toggle-profile-card-btn"
          style={{ marginTop: 14, marginBottom: 6 }}
        >
          <Activity size={12} />
          Risk Profile
        </button>

        {top.length > 0 && (
          <details className="fold" data-testid="city-ranking">
            <summary className="section-label" style={{ marginTop: 8 }}>
              <span>City-wide ranking · top 10 of {ranked.length}</span>
            </summary>
            <div className="retrofit-list" style={{ maxHeight: 170 }}>
              <button type="button" className="retrofit-row" onClick={onShowCity} data-testid="show-city-btn">
                <span className="retrofit-rank">⤢</span>
                <span className="retrofit-name">Whole city · {areas.length} drainage areas</span>
              </button>
              {top.map((a) => {
                const isStudy = TOP_3_AREA_IDS.includes(a.area_id);
                return (
                  <button
                    key={a.area_id}
                    type="button"
                    className={`retrofit-row ${activeAreaId === a.area_id ? 'selected' : ''}`}
                    onClick={() => (isStudy ? onSelectTopArea(a.area_id) : onShowArea?.(a))}
                    title={isStudy ? 'Open this study area' : 'Show where this area lies (no 3D bundle built)'}
                  >
                    <span className="retrofit-rank">{a.risk_rank}</span>
                    <span className="retrofit-name" style={isStudy ? undefined : { color: '#94a3b8' }}>
                      {a.name}
                    </span>
                  </button>
                );
              })}
            </div>
          </details>
        )}

        {isLoading && (
          <div style={{ fontSize: 11, color: '#94a3b8' }}>
            Loading area profiles...
          </div>
        )}

        {loadError && <div style={{ fontSize: 11, color: '#fca5a5' }}>{loadError}</div>}
      </div>
    </div>
  );
}
