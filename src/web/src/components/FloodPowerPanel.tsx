import { BatteryCharging } from 'lucide-react';
import { FLOOD_POWER, type FloodPower } from '../services/floodPower';

/** GRO-8: "Don't waste a good flood!" section of the building card. GRO-13: folded, the number stays visible. */
export function FloodPowerPanel({ power }: { power: FloodPower }) {
  const days = power.hubHours / 24;
  return (
    <details className="power-panel card-fold" data-testid="flood-power-panel">
      <summary className="power-title">
        <BatteryCharging size={13} /> Flood power
        <span className="fold-value" data-testid="flood-power-kwh">
          {power.kwh.toFixed(1)} kWh
        </span>
      </summary>
      <p className="power-note">
        Runs a {FLOOD_POWER.hubPowerW} W triage hub for {Math.round(power.hubHours)} h ({days.toFixed(1)} days).
        Downspout turbines: {Math.round(power.roofRunoffM3).toLocaleString()} m³ falling {power.dropM.toFixed(1)} m at{' '}
        {Math.round(FLOOD_POWER.turbineEfficiency * 100)}%{power.source === 'surrogate' ? ' (estimate)' : ''}.
      </p>
    </details>
  );
}
