import { Radio, X } from 'lucide-react';
import { clock } from '../services/replayApi';
import type { ReplaySensorsResponse } from '../types/replay';

/** Stage 2: one synthetic sewer sensor (GET /replay/sensors): its level over the storm. */
interface ReplaySensorCardProps {
  data: ReplaySensorsResponse;
  sensorId: string;
  index: number;
  onClose: () => void;
}

const W = 330;
const H = 86;

export function ReplaySensorCard({ data, sensorId, index, onClose }: ReplaySensorCardProps) {
  const sensor = data.sensors.find((s) => s.id === sensorId);
  if (!sensor) return null;
  const steps = data.steps;
  const n = Math.max(1, steps.length - 1);
  const x = (i: number) => (i / n) * W;
  const y = (v: number) => H - Math.min(1, Math.max(0, v)) * H;
  const alertLevel = sensor.alert_level ?? 0.7;

  // line segments, broken where a reading was lost
  const segments: string[] = [];
  let cur: string[] = [];
  steps.forEach((s, i) => {
    const v = s.readings[sensorId];
    if (v == null) {
      if (cur.length > 1) segments.push(cur.join(' '));
      cur = [];
    } else {
      cur.push(`${x(i).toFixed(1)},${y(v).toFixed(1)}`);
    }
  });
  if (cur.length > 1) segments.push(cur.join(' '));

  const outage = steps.map((s, i) => (s.internet ? -1 : i)).filter((i) => i >= 0);
  const now = steps[Math.min(index, steps.length - 1)];
  const levelNow = now?.readings[sensorId];

  return (
    <aside
      className="glass-panel right-area-card"
      style={{ bottom: 'auto', maxHeight: 'calc(100vh - var(--kpi-bottom, 74px) - 128px)' }}
      data-testid="replay-sensor-card"
    >
      <div className="panel-header">
        <div className="panel-title-row">
          <div style={{ display: 'flex', alignItems: 'center', gap: 7, minWidth: 0 }}>
            <Radio size={16} color="#38bdf8" style={{ flexShrink: 0 }} />
            <h2 className="panel-title">Sewer sensor {sensor.id} · synthetic</h2>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close the sensor card">
            <X size={14} />
          </button>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 8, flexWrap: 'wrap' }}>
          <span className="area-badge area-badge-id">Pipe {sensor.pipe_id}</span>
          <span className="area-badge area-badge-neutral">Ø {sensor.diameter_mm} mm</span>
        </div>
      </div>

      <div className="panel-scroll">
        <div className="area-stats-grid">
          <div className="area-stat-box">
            <span className="area-stat-label">Level at {now ? clock(now.t) : '–'}</span>
            <span className="area-stat-val">
              {levelNow == null ? 'reading lost' : `${Math.round(levelNow * 100)} %`}
            </span>
            <span className="area-stat-sub">of the pipe diameter</span>
          </div>
          <div className="area-stat-box">
            <span className="area-stat-label">Alert</span>
            <span className="area-stat-val">{sensor.alert_at ? clock(sensor.alert_at) : 'none'}</span>
            <span className="area-stat-sub">2 readings at {Math.round(alertLevel * 100)} % or more</span>
          </div>
          <div className="area-stat-box">
            <span className="area-stat-label">Buildings downstream</span>
            <span className="area-stat-val">{sensor.buildings_downstream}</span>
          </div>
          <div className="area-stat-box">
            <span className="area-stat-label">Over capacity</span>
            <span className="area-stat-val">
              {sensor.storms_over_capacity} of {sensor.of_storms}
            </span>
            <span className="area-stat-sub">other past storms</span>
          </div>
        </div>

        <div className="area-profile-section">
          <div className="control-row" style={{ marginBottom: 6 }}>
            <span style={{ fontWeight: 700, fontSize: 12, color: '#f8fafc' }}>Water level</span>
            <span style={{ fontSize: 10, color: '#94a3b8' }}>
              {clock(steps[0].t)}–{clock(steps[steps.length - 1].t)} · dashed: alert level
            </span>
          </div>
          <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} role="img" aria-label="Synthetic water level over the storm">
            {outage.length > 0 && (
              <rect
                x={x(outage[0])}
                y={0}
                width={x(outage[outage.length - 1]) - x(outage[0])}
                height={H}
                fill="rgba(148, 163, 184, 0.14)"
              />
            )}
            <line x1={0} x2={W} y1={y(alertLevel)} y2={y(alertLevel)} stroke="#fde68a" strokeWidth={1} strokeDasharray="4 3" />
            {segments.map((pts) => (
              <polyline key={pts.slice(0, 24)} points={pts} fill="none" stroke="#38bdf8" strokeWidth={1.8} />
            ))}
            <line x1={x(index)} x2={x(index)} y1={0} y2={H} stroke="#f8fafc" strokeWidth={1} />
          </svg>
          {outage.length > 0 && (
            <div className="hint" style={{ marginTop: 4 }}>
              Grey band: internet outage of the demo ({clock(steps[outage[0]].t)}–
              {clock(steps[outage[outage.length - 1]].t)}); the sensors keep reporting by radio.
            </div>
          )}
        </div>

        <div className="area-interlock-note">{data.note}</div>
      </div>
    </aside>
  );
}
