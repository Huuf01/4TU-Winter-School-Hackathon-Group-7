/**
 * GRO-8 "Don't waste a good flood!": roof downspout micro-hydro, per building.
 * E = eta * rho * g * V * H. The live engine returns it per building
 * (src/flood_engine/flood_power.py, rain field per roof cell); the in-browser surrogate
 * uses the storm total on the whole footprint, with the same roof curve number.
 */
import type { BuildingFeatureProperties, BuildingResult } from '../types/contract';

// Same values as FLOOD_POWER and CN_ROOF in src/flood_engine/config.py
export const FLOOD_POWER = {
  turbineEfficiency: 0.6, // ASSUMPTION: small/pico hydro turbines run at roughly 50-70 %
  rhoKgM3: 1000,
  gMS2: 9.81,
  hubPowerW: 150, // ASSUMPTION: laptop running the engine + mesh radio + router + light
  cnRoof: 98,
};

/** SCS curve-number runoff depth (mm) for rain depth p (mm). */
export function scsRunoffMm(pMm: number, cn: number): number {
  const s = 25.4 * (1000 / cn - 10);
  const ia = 0.2 * s;
  return pMm > ia ? (pMm - ia) ** 2 / (pMm + 0.8 * s) : 0;
}

export interface FloodPower {
  kwh: number;
  hubHours: number;
  roofRunoffM3: number;
  dropM: number;
  source: 'engine' | 'surrogate';
}

export function floodPowerFor(
  props: BuildingFeatureProperties,
  result: BuildingResult | null | undefined,
  stormTotalMm: number,
): FloodPower {
  const h = Math.max(0, props.height_avg_m ?? 0);
  const v = (scsRunoffMm(stormTotalMm, FLOOD_POWER.cnRoof) / 1000) * (props.footprint_area_m2 ?? 0);
  if (result?.flood_power_kwh !== undefined) {
    const kwh = result.flood_power_kwh;
    // the engine uses the rain field per roof cell: work its volume back from its energy
    const perM3 = (FLOOD_POWER.turbineEfficiency * FLOOD_POWER.rhoKgM3 * FLOOD_POWER.gMS2 * h) / 3.6e6;
    return {
      kwh,
      hubHours: result.hub_hours ?? (kwh * 1000) / FLOOD_POWER.hubPowerW,
      roofRunoffM3: perM3 > 0 ? kwh / perM3 : 0,
      dropM: h,
      source: 'engine',
    };
  }
  const kwh = (FLOOD_POWER.turbineEfficiency * FLOOD_POWER.rhoKgM3 * FLOOD_POWER.gMS2 * v * h) / 3.6e6;
  return { kwh, hubHours: (kwh * 1000) / FLOOD_POWER.hubPowerW, roofRunoffM3: v, dropM: h, source: 'surrogate' };
}
