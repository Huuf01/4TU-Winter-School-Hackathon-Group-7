import { BellRing, X } from 'lucide-react';
import { REPLAY_NOTE, clock } from '../services/replayApi';
import type { ReplayStep } from '../types/replay';

/** Stage 2: the action list of the step shown by the slider (POST /replay, steps[].actions). */
interface ReplayActionCardProps {
  step: ReplayStep;
  scenarioLabel: string;
  onSelectBuilding: (bldgId: string) => void;
  onSelectPipe: (pipeId: string) => void;
  onClose: () => void;
}

const shortBldg = (id: string) => id.replace(/^TO3DM\d+-/, '');

export function ReplayActionCard({
  step,
  scenarioLabel,
  onSelectBuilding,
  onSelectPipe,
  onClose,
}: ReplayActionCardProps) {
  const warn = step.actions.buildings_to_warn;
  const inlets = step.actions.inlets_to_clear_first;

  return (
    <aside
      className="glass-panel right-area-card"
      style={{ bottom: 'auto', maxHeight: 'calc(100vh - var(--kpi-bottom, 74px) - 128px)' }}
      data-testid="replay-action-card"
    >
      <div className="panel-header">
        <div className="panel-title-row">
          <div style={{ display: 'flex', alignItems: 'center', gap: 7, minWidth: 0 }}>
            <BellRing size={16} color="#f87171" style={{ flexShrink: 0 }} />
            <h2 className="panel-title">Action list · {clock(step.t)}</h2>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Close the action list"
            data-testid="close-replay-card"
          >
            <X size={14} />
          </button>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 8, flexWrap: 'wrap' }}>
          <span className="area-badge area-badge-id">{scenarioLabel}</span>
          <span className="area-badge area-badge-neutral">
            {step.rain_mm.toFixed(1)} mm / 5 min · next hour {step.forecast_next_hour_mm.toFixed(1)} mm
          </span>
        </div>
      </div>

      <div className="panel-scroll">
        <div className="area-profile-section" data-testid="replay-warn-list">
          <div className="control-row" style={{ marginBottom: 6 }}>
            <span style={{ fontWeight: 700, fontSize: 12, color: '#f8fafc' }}>Buildings to warn</span>
            <span style={{ fontSize: 10, color: '#94a3b8' }}>
              new: {warn.new_at_risk_now} now · {warn.new_within_hour} within the hour
            </span>
          </div>
          {warn.list.length === 0 ? (
            <div className="hint">No building to warn at this step.</div>
          ) : (
            <div className="retrofit-list" style={{ maxHeight: 190 }}>
              {warn.list.map((b) => (
                <button
                  key={b.bldg_id}
                  type="button"
                  className="retrofit-row"
                  onClick={() => onSelectBuilding(b.bldg_id)}
                  title="Show this building"
                >
                  <span
                    className="swatch-dot"
                    style={{ background: b.when === 'now' ? '#ef4444' : '#fbbf24', flexShrink: 0 }}
                  />
                  <span className="retrofit-name">Building {shortBldg(b.bldg_id)}</span>
                  <span style={{ fontSize: 10, color: '#94a3b8', whiteSpace: 'nowrap' }}>
                    {b.when} · {b.reason}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="area-profile-section" data-testid="replay-inlet-list">
          <div className="control-row" style={{ marginBottom: 6 }}>
            <span style={{ fontWeight: 700, fontSize: 12, color: '#f8fafc' }}>Street inlets to clear first</span>
            <span style={{ fontSize: 10, color: '#94a3b8' }}>water left on the street</span>
          </div>
          {inlets.length === 0 ? (
            <div className="hint">No full street inlets on a pipe with room at this step.</div>
          ) : (
            <div className="retrofit-list" style={{ maxHeight: 150 }}>
              {inlets.map((p) => (
                <button
                  key={p.pipe_id}
                  type="button"
                  className="retrofit-row"
                  onClick={() => onSelectPipe(p.pipe_id)}
                  title="Show this sewer pipe"
                >
                  <span className="swatch-dot" style={{ background: '#f97316', flexShrink: 0 }} />
                  <span className="retrofit-name">Pipe {p.pipe_id}</span>
                  <span style={{ fontSize: 10, color: '#94a3b8', whiteSpace: 'nowrap' }}>
                    {Math.round(p.water_left_on_street_m3).toLocaleString()} m³ · pipe at{' '}
                    {Math.round(p.pipe_load_ratio * 100)}%
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="hint">{REPLAY_NOTE}</div>
      </div>
    </aside>
  );
}
