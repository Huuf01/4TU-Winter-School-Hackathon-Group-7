import { HardDrive, Radio, WifiOff } from 'lucide-react';

/** GRO-8: what still runs when the Internet is down. */
export function BlackoutIndicator({
  browserOnline,
  engineMode,
}: {
  browserOnline: boolean;
  engineMode: 'local-surrogate' | 'live-api';
}) {
  return (
    <div className="glass-panel blackout-indicator" role="status" data-testid="blackout-indicator">
      <div className="blackout-title">
        <WifiOff size={14} /> Blackout mode: running fully offline
        {!browserOnline && <span className="blackout-tag">no Internet detected</span>}
      </div>
      <ul>
        <li>
          <HardDrive size={12} /> Engine:{' '}
          {engineMode === 'live-api'
            ? 'local Python flood engine on this laptop'
            : 'in-browser fallback engine (localSurrogateEngine)'}
        </li>
        <li>
          <HardDrive size={12} /> Data: Area 1 bundle stored locally (buildings, terrain, streets, parks, sewers,
          storm presets)
        </li>
        <li>
          <Radio size={12} /> Rain gauges and weather APIs silent: enter the rain from a radio or phone report
          under Synthetic Storm (mm and hours)
        </li>
      </ul>
    </div>
  );
}
