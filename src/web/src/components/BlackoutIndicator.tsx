import { HardDrive, Radio, WifiOff } from 'lucide-react';

/** GRO-8: what still runs when the Internet is down. GRO-13: one line, details on demand. */
export function BlackoutIndicator({
  browserOnline,
  engineMode,
}: {
  browserOnline: boolean;
  engineMode: 'local-surrogate' | 'live-api';
}) {
  return (
    <div role="status">
      <details className="blackout-indicator" data-testid="blackout-indicator">
        <summary className="blackout-title">
          <WifiOff size={13} /> Offline: {engineMode === 'live-api' ? 'local engine' : 'in-browser engine'} · local data
          {!browserOnline && <span className="blackout-tag">no Internet</span>}
        </summary>
        <ul>
          <li>
            <HardDrive size={12} />
            {engineMode === 'live-api'
              ? 'Python flood engine on this laptop'
              : 'In-browser fallback engine (localSurrogateEngine)'}
          </li>
          <li>
            <HardDrive size={12} /> Area 1 bundle stored locally: buildings, terrain, streets, parks, sewers, storms
          </li>
          <li>
            <Radio size={12} /> No rain gauges? Enter the rain from a radio or phone report under Synthetic
          </li>
        </ul>
      </details>
    </div>
  );
}
