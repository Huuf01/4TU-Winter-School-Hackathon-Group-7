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
            <span>Water {state.depth_max_m.toFixed(2)} m</span>
            <span>Steam {Math.round(state.steam_intensity * 100)}%</span>
            <span>~{Math.round(state.vaporized_m3)} m³ boiled off</span>
          </div>
          {rec && (
            <div className="gpu-rec" data-testid="gpu-recommendation">
              <details>
                <summary>
                  <strong>Fix: {rec.title}</strong>
                </summary>
                <p>{rec.text}</p>
              </details>
              <button type="button" className="gpu-apply-btn" onClick={onApplyRecommendation}>
                Apply ({rec.measures.length} roofs) and re-run
              </button>
            </div>
          )}
        </>
      ) : (
        <div className="gpu-ok" data-testid="gpu-ok">
          <ShieldCheck size={15} /> Halls dry: cluster safe.
        </div>
      )}
    </section>
  );
}
