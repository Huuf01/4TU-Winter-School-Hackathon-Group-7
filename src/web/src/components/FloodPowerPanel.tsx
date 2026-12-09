import { BatteryCharging } from 'lucide-react';
import { FLOOD_POWER, type FloodPower } from '../services/floodPower';

/** GRO-8: "Don't waste a good flood!" section of the building card. */
export function FloodPowerPanel({ power }: { power: FloodPower }) {
  const days = power.hubHours / 24;
  return (
    <section className="power-panel" data-testid="flood-power-panel">
      <div className="power-title">
        <BatteryCharging size={14} /> Don&apos;t waste a good flood!
      </div>
      <div className="power-big">
        <span data-testid="flood-power-kwh">{power.kwh.toFixed(1)} kWh</span>
        <span className="power-sub">
          ≈ {Math.round(power.hubHours)} h ({days.toFixed(1)} days) of a {FLOOD_POWER.hubPowerW} W local triage hub
        </span>
      </div>
      <p className="power-note">
        Micro-hydro turbines in the roof downspouts: {Math.round(power.roofRunoffM3).toLocaleString()} m³ of roof
        runoff falling {power.dropM.toFixed(1)} m at {Math.round(FLOOD_POWER.turbineEfficiency * 100)}% efficiency
        {power.source === 'surrogate' ? ' (estimate from the storm total)' : ''}.
      </p>
    </section>
  );
}
