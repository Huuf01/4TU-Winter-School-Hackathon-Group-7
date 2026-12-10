import { CheckCircle2, Radio, WifiOff, X, XCircle } from 'lucide-react';

interface OfflineDataCardProps {
  browserOnline: boolean;
  engineMode: 'local-surrogate' | 'live-api';
  onClose: () => void;
}

export function OfflineDataCard({ browserOnline, engineMode, onClose }: OfflineDataCardProps) {
  const isLocalApi = engineMode === 'live-api';

  return (
    <aside
      className="glass-panel right-area-card"
      style={{
        bottom: 'auto',
        maxHeight: 'calc(100vh - var(--kpi-bottom, 74px) - 28px)',
      }}
      data-testid="offline-data-card"
    >
      <div className="panel-header">
        <div className="panel-title-row">
          <div style={{ display: 'flex', alignItems: 'center', gap: 7, minWidth: 0 }}>
            <WifiOff size={16} color="#22d3ee" style={{ flexShrink: 0 }} />
            <h2 className="panel-title">Offline Mode — Data Status</h2>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Close offline data status"
            data-testid="close-offline-card"
          >
            <X size={14} />
          </button>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 8, flexWrap: 'wrap' }}>
          <span className="area-badge area-badge-id">
            {isLocalApi ? 'Local Python engine' : 'In-browser surrogate'}
          </span>
          {!browserOnline && (
            <span className="area-badge area-badge-roof">No Internet detected</span>
          )}
        </div>
      </div>

      <div className="panel-scroll">
        <div className="area-profile-section">
          <div className="control-row" style={{ marginBottom: 8 }}>
            <span style={{ fontWeight: 700, fontSize: 12, color: '#34d399' }}>
              Still Available (Stored Locally)
            </span>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8, fontSize: 11, color: '#cbd5e1' }}>
            <div style={{ display: 'flex', gap: 7, alignItems: 'flex-start' }}>
              <CheckCircle2 size={14} color="#34d399" style={{ flexShrink: 0, marginTop: 1 }} />
              <span>
                <strong style={{ color: '#f8fafc' }}>3D buildings &amp; footprints</strong> — stored in local area GeoJSON bundles
              </span>
            </div>
            <div style={{ display: 'flex', gap: 7, alignItems: 'flex-start' }}>
              <CheckCircle2 size={14} color="#34d399" style={{ flexShrink: 0, marginTop: 1 }} />
              <span>
                <strong style={{ color: '#f8fafc' }}>5 m terrain DEM &amp; flood engine</strong> — runs locally ({isLocalApi ? 'Python engine' : 'in-browser fallback'})
              </span>
            </div>
            <div style={{ display: 'flex', gap: 7, alignItems: 'flex-start' }}>
              <CheckCircle2 size={14} color="#34d399" style={{ flexShrink: 0, marginTop: 1 }} />
              <span>
                <strong style={{ color: '#f8fafc' }}>Local basemap layers</strong> — streets, parks, and sewer network
              </span>
            </div>
            <div style={{ display: 'flex', gap: 7, alignItems: 'flex-start' }}>
              <CheckCircle2 size={14} color="#34d399" style={{ flexShrink: 0, marginTop: 1 }} />
              <span>
                <strong style={{ color: '#f8fafc' }}>Historical &amp; synthetic storms</strong> — enter manual rain totals under Synthetic
              </span>
            </div>
            <div style={{ display: 'flex', gap: 7, alignItems: 'flex-start' }}>
              <CheckCircle2 size={14} color="#34d399" style={{ flexShrink: 0, marginTop: 1 }} />
              <span>
                <strong style={{ color: '#f8fafc' }}>Area risk profiles</strong> — cached local screening data
              </span>
            </div>
          </div>
        </div>

        <div className="area-profile-section" data-testid="offline-sensors-section">
          <div className="control-row" style={{ marginBottom: 8 }}>
            <span style={{ fontWeight: 700, fontSize: 12, color: '#7dd3fc' }}>
              Sewer Sensors Keep Reporting (Radio)
            </span>
          </div>
          <div style={{ display: 'flex', gap: 7, alignItems: 'flex-start', fontSize: 11, color: '#cbd5e1' }}>
            <Radio size={14} color="#38bdf8" style={{ flexShrink: 0, marginTop: 1 }} />
            <span>
              A few battery level sensors in the sewers, placed at the pipes that are most often over
              capacity, report over a private low-power radio network to a gateway in the neighbourhood.
              The triage runs on one laptop. In the <strong style={{ color: '#f8fafc' }}>Replay</strong>{' '}
              (Briar Hill-Belgravia, Wychwood) eight sensors per area report through a demo internet
              outage from 10:30 to 12:00. Their readings are synthetic, generated from our own model.
            </span>
          </div>
        </div>

        <div className="area-profile-section">
          <div className="control-row" style={{ marginBottom: 8 }}>
            <span style={{ fontWeight: 700, fontSize: 12, color: '#f87171' }}>
              No Longer Available (Needs Internet)
            </span>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8, fontSize: 11, color: '#cbd5e1' }}>
            <div style={{ display: 'flex', gap: 7, alignItems: 'flex-start' }}>
              <XCircle size={14} color="#f87171" style={{ flexShrink: 0, marginTop: 1 }} />
              <span>
                <strong style={{ color: '#f8fafc' }}>OpenStreetMap tiles</strong> — external map tiles disabled (replaced by local layers)
              </span>
            </div>
            <div style={{ display: 'flex', gap: 7, alignItems: 'flex-start' }}>
              <XCircle size={14} color="#f87171" style={{ flexShrink: 0, marginTop: 1 }} />
              <span>
                <strong style={{ color: '#f8fafc' }}>Live rain gauges &amp; weather radar</strong> — no real-time precipitation feeds
              </span>
            </div>
            <div style={{ display: 'flex', gap: 7, alignItems: 'flex-start' }}>
              <XCircle size={14} color="#f87171" style={{ flexShrink: 0, marginTop: 1 }} />
              <span>
                <strong style={{ color: '#f8fafc' }}>External APIs &amp; 311 feeds</strong> — no cloud sync or live remote data
              </span>
            </div>
            {!isLocalApi && (
              <div style={{ display: 'flex', gap: 7, alignItems: 'flex-start' }}>
                <XCircle size={14} color="#f87171" style={{ flexShrink: 0, marginTop: 1 }} />
                <span>
                  <strong style={{ color: '#f8fafc' }}>Live /trace recomputation</strong> — requires the local Python API
                </span>
              </div>
            )}
          </div>
        </div>
      </div>
    </aside>
  );
}
