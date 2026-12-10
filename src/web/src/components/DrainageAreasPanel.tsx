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
    areaId: 'DA208',
    bundle: 'da208',
    slot: 2,
    fallbackName: 'Rockcliffe-Smythe 2',
    fallbackSource: 'unpaved' as DrainageLeadingSource,
    fallbackExposed: 216,
  },
  {
    areaId: 'DA036',
    bundle: 'da036',
    slot: 3,
    fallbackName: 'Briar Hill-Belgravia',
    fallbackSource: 'other paved' as DrainageLeadingSource,
    fallbackExposed: 312,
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
}

export function DrainageAreasPanel({
  activeAreaId,
  areas,
  showAreaProfileCard,
  isLoading,
  loadError,
  onSelectTopArea,
  onToggleProfileCard,
}: DrainageAreasPanelProps) {
  const areaById = new Map(areas.map((a) => [a.area_id, a]));

  return (
    <div>
      <div className="section-label">
        <span>0. Top 3 Most Affected Areas</span>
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
                <span className="retrofit-rank">{item.slot}</span>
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
        >
          <Activity size={12} />
          Risk Profile
        </button>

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
