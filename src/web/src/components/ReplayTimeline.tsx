import { Pause, Play } from 'lucide-react';
import { REPLAY_NOTE, clock } from '../services/replayApi';
import type { ReplayStep } from '../types/replay';

/** Stage 2: the one strip the replay adds. Play/pause, the 5-minute slider with the rain per step. */
interface ReplayTimelineProps {
  steps: ReplayStep[];
  index: number;
  playing: boolean;
  loading: boolean;
  error: string | null;
  onChangeIndex: (i: number) => void;
  onTogglePlay: () => void;
}

export function ReplayTimeline({
  steps,
  index,
  playing,
  loading,
  error,
  onChangeIndex,
  onTogglePlay,
}: ReplayTimelineProps) {
  const step = steps[index];
  const maxRain = Math.max(0.1, ...steps.map((s) => s.rain_mm));

  return (
    <div className="glass-panel replay-timeline" data-testid="replay-timeline">
      <button
        type="button"
        className="icon-btn replay-play"
        onClick={onTogglePlay}
        disabled={steps.length === 0}
        aria-label={playing ? 'Pause the replay' : 'Play the replay'}
        data-testid="replay-play-btn"
      >
        {playing ? <Pause size={15} /> : <Play size={15} />}
      </button>

      <div className="replay-clock" data-testid="replay-clock">
        {step ? clock(step.t) : '--:--'}
        <span>{step ? `${step.rain_so_far_mm.toFixed(1)} mm so far` : loading ? 'Loading…' : ''}</span>
      </div>

      <div className="replay-track">
        <div className="replay-rain" aria-hidden="true" title="Rain per 5 minutes (recorded)">
          {steps.map((s, i) => (
            <span
              key={s.t}
              className={i <= index ? 'past' : ''}
              style={{ height: `${Math.max(4, (s.rain_mm / maxRain) * 100)}%` }}
            />
          ))}
        </div>
        <input
          type="range"
          min={0}
          max={Math.max(0, steps.length - 1)}
          step={1}
          value={index}
          disabled={steps.length === 0}
          onChange={(e) => onChangeIndex(Number(e.target.value))}
          aria-label="Time of the replay, in 5-minute steps"
          data-testid="replay-slider"
        />
        <div className="replay-note" data-testid="replay-note">
          {error ?? REPLAY_NOTE}
        </div>
      </div>
    </div>
  );
}
