import { CloudLightning, Cpu, Layers, WifiOff } from 'lucide-react';
import type { ReactNode } from 'react';

/** GRO-13: the map overlays and app modes in one compact group (sits at the end of the KPI bar). */
interface ModeMenuProps {
  showSewerOverlay: boolean;
  surchargedPipeCount: number;
  overloadedPipeCount: number;
  weatherFxEnabled: boolean;
  gpuMode: boolean;
  offline: boolean;
  onToggleSewerOverlay: () => void;
  onToggleWeatherFx: () => void;
  onToggleGpu: () => void;
  onToggleBlackout: () => void;
}

function ModeToggle({
  on,
  onClick,
  icon,
  label,
  title,
  testId,
  tone,
}: {
  on: boolean;
  onClick: () => void;
  icon: ReactNode;
  label: string;
  title: string;
  testId: string;
  tone: 'sewer' | 'fx' | 'gpu' | 'offline';
}) {
  return (
    <button
      type="button"
      className={`mode-toggle mode-${tone} ${on ? 'on' : ''}`}
      onClick={onClick}
      aria-pressed={on}
      title={title}
      data-testid={testId}
    >
      {icon}
      <span>{label}</span>
    </button>
  );
}

export function ModeMenu({
  showSewerOverlay,
  surchargedPipeCount,
  overloadedPipeCount,
  weatherFxEnabled,
  gpuMode,
  offline,
  onToggleSewerOverlay,
  onToggleWeatherFx,
  onToggleGpu,
  onToggleBlackout,
}: ModeMenuProps) {
  return (
    <div className="mode-menu" role="group" aria-label="Map overlays and modes" data-testid="mode-menu">
      <ModeToggle
        on={showSewerOverlay}
        onClick={onToggleSewerOverlay}
        icon={<Layers size={13} />}
        label="Sewers"
        title={`Sewer load overlay: ${surchargedPipeCount} surcharged, ${overloadedPipeCount} with full inlets. Click a pipe to stage a tank or relief sewer.`}
        testId="toggle-sewer-overlay-btn"
        tone="sewer"
      />
      <ModeToggle
        on={weatherFxEnabled}
        onClick={onToggleWeatherFx}
        icon={<CloudLightning size={13} />}
        label="FX"
        title="Storm clouds, rain, water waves and pressurized sewer spouts"
        testId="toggle-weather-fx-btn"
        tone="fx"
      />
      <ModeToggle
        on={gpuMode}
        onClick={onToggleGpu}
        icon={<Cpu size={13} />}
        label="GPU"
        title="Easter egg: a GPU data centre in each study area"
        testId="gpu-toggle"
        tone="gpu"
      />
      <ModeToggle
        on={offline}
        onClick={onToggleBlackout}
        icon={<WifiOff size={13} />}
        label="Offline"
        title="Simulate an Internet blackout: local basemap, local engine, local data"
        testId="blackout-toggle"
        tone="offline"
      />
    </div>
  );
}
