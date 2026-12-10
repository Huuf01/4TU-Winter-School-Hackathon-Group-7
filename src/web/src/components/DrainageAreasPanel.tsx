import { Activity, Compass, Layers } from 'lucide-react';
import type {
  DrainageAreaProfile,
  DrainageColorMode,
  DrainageLeadingSource,
} from '../types/contract';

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
  showDrainageAreas: boolean;
  showAreaProfileCard: boolean;
  drainageColorMode: DrainageColorMode;
  isLoading: boolean;
  loadError: string | null;
  onSelectTopArea: (areaId: string) => void;
  onFlyToTop3: () => void;
  onToggleProfileCard: () => void;
  onToggleDrainageAreas: () => void;
  onChangeColorMode: (mode: DrainageColorMode) => void;
}

const SOURCE_META: Record<DrainageLeadingSource, { label: string; color: string; bg: string }> = {
  roofs: { label: 'Roofs', color: '#7dd3fc', bg: 'rgba(56, 189, 248, 0.16)' },
  'other paved': { label: 'Other paved', color: '#fcd34d', bg: 'rgba(245, 158, 11, 0.16)' },
  roads: { label: 'Roads', color: '#d8b4fe', bg: 'rgba(168, 85, 247, 0.16)' },
  unpaved: { label: 'Unpaved', color: '#86efac', bg: 'rgba(34, 197, 94, 0.16)' },
  none: { label: 'No overload', color: '#cbd5e1', bg: 'rgba(100, 116, 139, 0.2)' },
};

export function DrainageAreasPanel({
  activeAreaId,
  areas,
  showDrainageAreas,
  showAreaProfileCard,
  drainageColorMode,
  isLoading,
  loadError,
  onSelectTopArea,
  onFlyToTop3,
  onToggleProfileCard,
  onToggleDrainageAreas,
  onChangeColorMode,
}: DrainageAreasPanelProps) {
  const areaById = new Map(areas.map((a) => [a.area_id, a]));

  return (
    <div>
      <div className="section-label">
        <span>0. Top 3 Most Affected Areas</span>
        <span style={{ color: '#7dd3fc' }}>Risk #1–#3</span>
      </div>

      <div className="sandbox-box">
        <div className="retrofit-list" style={{ maxHeight: 'none' }} data-testid="top-3-areas-list">
          {TOP_3_AREAS.map((item) => {
            const prof = areaById.get(item.areaId);
            const name = prof?.name ?? item.fallbackName;
            const rank = prof?.risk_rank ?? item.slot;
            const leadingSource = prof?.leading_source_design ?? item.fallbackSource;
            const exposed = prof?.exposed_design ?? item.fallbackExposed;
            const meta = SOURCE_META[leadingSource] ?? SOURCE_META.none;
            const isSelected = activeAreaId === item.areaId;

            return (
              <button
                key={item.areaId}
                type="button"
                className={`retrofit-row ${isSelected ? 'selected' : ''}`}
                onClick={() => onSelectTopArea(item.areaId)}
                data-testid={`top-area-btn-${item.areaId}`}
              >
                <span className="retrofit-rank">
                  Area {item.slot}
                </span>
                <span className="retrofit-main">
                  <span className="retrofit-name">{name}</span>
                  <span className="retrofit-sub">
                    #{rank} · {item.areaId} · {Math.round(exposed)} exposed
                  </span>
                </span>
                <span
                  className="retrofit-source-pill"
                  style={{ color: meta.color, background: meta.bg }}
                >
                  {meta.label}
                </span>
              </button>
            );
          })}
        </div>

        <div className="area-camera-row">
          <button
            type="button"
            className="btn btn-secondary btn-compact"
            onClick={onFlyToTop3}
            data-testid="fly-top3-btn"
          >
            <Compass size={12} />
            Top 3 Overview
          </button>
          <button
            type="button"
            className={`btn btn-compact ${showAreaProfileCard ? 'btn-areas-active' : 'btn-secondary'}`}
            onClick={onToggleProfileCard}
            data-testid="toggle-profile-card-btn"
          >
            <Activity size={12} />
            Profile &amp; Trace
          </button>
        </div>

        <button
          type="button"
          className={`btn btn-compact ${showDrainageAreas ? 'btn-areas-active' : 'btn-secondary'}`}
          onClick={onToggleDrainageAreas}
          data-testid="toggle-drainage-areas-btn"
        >
          <Layers size={12} />
          {showDrainageAreas ? 'Top 3 Area Outlines: ON' : 'Top 3 Area Outlines: OFF'}
        </button>

        {showDrainageAreas && (
          <div className="segmented-tabs">
            <button
              type="button"
              className={`seg-btn ${drainageColorMode === 'leading_source' ? 'active' : ''}`}
              onClick={() => onChangeColorMode('leading_source')}
              data-testid="color-by-source-btn"
            >
              Leading Source
            </button>
            <button
              type="button"
              className={`seg-btn ${drainageColorMode === 'risk_score' ? 'active' : ''}`}
              onClick={() => onChangeColorMode('risk_score')}
              data-testid="color-by-risk-btn"
            >
              Risk Score
            </button>
          </div>
        )}

        {isLoading && (
          <div style={{ fontSize: 11, color: '#94a3b8' }}>
            Loading area profiles &amp; outlines...
          </div>
        )}

        {loadError && <div style={{ fontSize: 11, color: '#fca5a5' }}>{loadError}</div>}
      </div>
    </div>
  );
}
