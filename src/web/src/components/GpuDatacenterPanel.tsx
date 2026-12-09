import { AlertTriangle, Cpu, ShieldCheck } from 'lucide-react';
import type { GpuDatacenterResult } from '../types/contract';

/** GRO-4: section of the building card for the GPU data centre (only when the mode is on). */
export function GpuDatacenterPanel({
  state,
  onApplyRecommendation,
}: {
  state: GpuDatacenterResult;
  onApplyRecommendation: () => void;
}) {
  const rec = state.recommendation;
  return (
    <section className="gpu-panel" data-testid="gpu-panel">
      <div className="gpu-panel-title">
        <Cpu size={14} /> {state.label}
      </div>
      {state.alert ? (
        <>
          <div className="gpu-alert" role="alert" data-testid="gpu-alert">
            <AlertTriangle size={15} />
            <span>{state.alert}</span>
          </div>
          <div className="gpu-stats">
            <span>Water at the halls: {state.depth_max_m.toFixed(2)} m</span>
            <span>Steam: {Math.round(state.steam_intensity * 100)}%</span>
            <span>Boiled off: ~{Math.round(state.vaporized_m3)} m³</span>
          </div>
          {rec && (
            <div className="gpu-rec" data-testid="gpu-recommendation">
              <strong>Recommended: {rec.title}</strong>
              <p>{rec.text}</p>
              <button type="button" className="gpu-apply-btn" onClick={onApplyRecommendation}>
                Apply roof storage ({rec.measures.length} roofs) and re-run
              </button>
            </div>
          )}
        </>
      ) : (
        <div className="gpu-ok" data-testid="gpu-ok">
          <ShieldCheck size={15} /> Halls dry: no steam, cluster safe.
        </div>
      )}
    </section>
  );
}
