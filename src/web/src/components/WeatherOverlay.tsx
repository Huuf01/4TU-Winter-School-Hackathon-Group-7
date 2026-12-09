import { useEffect, useRef } from 'react';

interface WeatherOverlayProps {
  enabled: boolean;
  rainfallMm: number;
  durationH: number;
}

interface CloudPuff {
  x: number;
  yFrac: number;
  rx: number;
  ry: number;
  speed: number;
  alpha: number;
}

interface RainDrop {
  x: number;
  y: number;
  len: number;
  speed: number;
  alpha: number;
}

interface SplashRing {
  x: number;
  y: number;
  r: number;
  maxR: number;
}

interface LightningBolt {
  startAt: number;
  durationMs: number;
  cx: number;
  cy: number;
  paths: Array<Array<[number, number]>>;
}

function buildLightningBolt(
  width: number,
  deckH: number,
  now: number,
): LightningBolt {
  const cx = width * (0.2 + Math.random() * 0.65);
  const cy = deckH * (0.16 + Math.random() * 0.34);
  const segments = 5 + Math.floor(Math.random() * 3); // 5-7 segments
  const mainPath: Array<[number, number]> = [[cx, cy]];
  let px = cx;
  let py = cy;

  for (let i = 0; i < segments; i++) {
    px += (Math.random() - 0.5) * 44;
    py += 14 + Math.random() * 20;
    mainPath.push([px, Math.min(py, deckH * 0.96)]);
  }

  const paths: Array<Array<[number, number]>> = [mainPath];
  const branchCount = 1 + (Math.random() > 0.45 ? 1 : 0);
  for (let b = 0; b < branchCount; b++) {
    const forkIdx = 1 + Math.floor(Math.random() * Math.max(1, mainPath.length - 2));
    const [fx, fy] = mainPath[forkIdx];
    const dir = Math.random() > 0.5 ? 1 : -1;
    const bx1 = fx + dir * (16 + Math.random() * 22);
    const by1 = fy + 10 + Math.random() * 14;
    const bx2 = bx1 + dir * (10 + Math.random() * 16);
    const by2 = by1 + 8 + Math.random() * 12;
    paths.push([
      [fx, fy],
      [bx1, Math.min(by1, deckH * 0.98)],
      [bx2, Math.min(by2, deckH * 0.98)],
    ]);
  }

  return {
    startAt: now,
    durationMs: 350,
    cx,
    cy,
    paths,
  };
}

function lightningEnvelope(ageMs: number, durationMs: number): number {
  const u = ageMs / durationMs;
  if (u < 0 || u > 1) return 0;
  // Realistic double-flicker: sharp first peak, brief dip, brighter second return stroke, smooth decay
  if (u < 0.16) return u / 0.16 * 0.85;
  if (u < 0.28) return 0.85 - ((u - 0.16) / 0.12) * 0.65;
  if (u < 0.42) return 0.2 + ((u - 0.28) / 0.14) * 0.8;
  return Math.max(0, 1 - (u - 0.42) / 0.58) ** 1.6;
}

export function WeatherOverlay({ enabled, rainfallMm, durationH }: WeatherOverlayProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const intensityRef = useRef(0);
  intensityRef.current = rainfallMm / Math.max(durationH, 0.5);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    if (!enabled) {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      return;
    }

    let width = 0;
    let height = 0;
    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      width = Math.max(1, Math.floor(rect.width || window.innerWidth));
      height = Math.max(1, Math.floor(rect.height || window.innerHeight));
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    window.addEventListener('resize', resize);

    const clouds: CloudPuff[] = Array.from({ length: 16 }, (_, i) => ({
      x: ((i * 197) % Math.max(width, 1400)) - 220,
      yFrac: 0.03 + (i % 5) * 0.044,
      rx: 185 + (i % 4) * 60,
      ry: 62 + (i % 3) * 24,
      speed: 14 + (i % 4) * 6,
      alpha: 0.32 + (i % 3) * 0.08,
    }));

    const maxDrops = 260;
    const drops: RainDrop[] = Array.from({ length: maxDrops }, (_, i) => ({
      x: (i * 97) % Math.max(width, 1400),
      y: (i * 53) % Math.max(height, 900),
      len: 24 + (i % 5) * 4.5,
      speed: 680 + (i % 6) * 90,
      alpha: 0.45 + (i % 4) * 0.07,
    }));

    const splashes: SplashRing[] = Array.from({ length: 22 }, (_, i) => ({
      x: (i * 173) % Math.max(width, 1200),
      y: Math.max(height * 0.45, 220) + ((i * 89) % Math.max(height * 0.48, 250)),
      r: (i % 6) * 1.5,
      maxR: 7 + (i % 4) * 3,
    }));

    let rafId = 0;
    let lastTime = performance.now();
    let activeBolt: LightningBolt | null = null;
    let nextFlashAt = performance.now() + 2600;

    const frame = (now: number) => {
      const dt = Math.max(0, Math.min(0.05, (now - lastTime) / 1000));
      lastTime = now;

      const mmPerH = intensityRef.current;
      const stormNorm = Math.min(1, Math.max(0.25, mmPerH / 60));
      const activeDropCount = Math.round(120 + stormNorm * 140);

      ctx.clearRect(0, 0, width, height);

      // 1. Upper storm cloud deck gradient
      const deckH = height * 0.32;
      const cloudBoltH = height * 0.24;
      const deckGrad = ctx.createLinearGradient(0, 0, 0, deckH);
      deckGrad.addColorStop(0, `rgba(15, 23, 42, ${0.48 + stormNorm * 0.22})`);
      deckGrad.addColorStop(0.5, `rgba(51, 65, 85, ${0.28 + stormNorm * 0.16})`);
      deckGrad.addColorStop(1, 'rgba(15, 23, 42, 0)');
      ctx.fillStyle = deckGrad;
      ctx.fillRect(0, 0, width, deckH);

      // Trigger occasional intra-cloud lightning for storms >= 20 mm/h
      if (mmPerH >= 20 && !activeBolt && now >= nextFlashAt) {
        activeBolt = buildLightningBolt(width, cloudBoltH, now);
        const minGap = 4500 - stormNorm * 1200;
        const maxGap = 9000 - stormNorm * 2500;
        nextFlashAt = now + minGap + Math.random() * (maxGap - minGap);
      }

      let flashStrength = 0;
      if (activeBolt) {
        const age = now - activeBolt.startAt;
        if (age > activeBolt.durationMs) {
          activeBolt = null;
        } else {
          flashStrength = lightningEnvelope(age, activeBolt.durationMs);
        }
      }

      // Subtle atmospheric flash across viewport + bright cloud-belly radial glow
      if (flashStrength > 0.01 && activeBolt) {
        ctx.fillStyle = `rgba(186, 230, 253, ${0.07 * flashStrength})`;
        ctx.fillRect(0, 0, width, height);

        const lg = ctx.createRadialGradient(
          activeBolt.cx,
          activeBolt.cy,
          12,
          activeBolt.cx,
          activeBolt.cy,
          310,
        );
        lg.addColorStop(0, `rgba(224, 242, 254, ${0.65 * flashStrength})`);
        lg.addColorStop(0.45, `rgba(147, 197, 253, ${0.32 * flashStrength})`);
        lg.addColorStop(1, 'rgba(186, 230, 253, 0)');
        ctx.fillStyle = lg;
        ctx.fillRect(0, 0, width, deckH);
      }

      // 2. Drifting storm cloud puffs with cool silver/slate rim highlight
      for (const c of clouds) {
        c.x += c.speed * dt;
        if (c.x - c.rx > width + 80) {
          c.x = -c.rx - 60;
        }
        const cy = height * c.yFrac;
        ctx.save();
        ctx.translate(c.x, cy);
        ctx.scale(1, c.ry / c.rx);
        const cg = ctx.createRadialGradient(0, -c.rx * 0.08, c.rx * 0.1, 0, 0, c.rx);
        cg.addColorStop(0, `rgba(148, 163, 184, ${c.alpha * (0.75 + stormNorm * 0.35)})`);
        cg.addColorStop(0.45, `rgba(71, 85, 105, ${c.alpha * 0.95})`);
        cg.addColorStop(0.8, `rgba(30, 41, 59, ${c.alpha * 0.55})`);
        cg.addColorStop(1, 'rgba(15, 23, 42, 0)');
        ctx.fillStyle = cg;
        ctx.beginPath();
        ctx.arc(0, 0, c.rx, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }

      // 2b. Procedural jagged forked lightning bolt inside the upper cloud deck
      if (flashStrength > 0.05 && activeBolt) {
        ctx.save();
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';

        for (let pass = 0; pass < 2; pass++) {
          ctx.strokeStyle =
            pass === 0
              ? `rgba(125, 211, 252, ${0.55 * flashStrength})`
              : `rgba(248, 250, 252, ${0.95 * flashStrength})`;
          ctx.lineWidth = pass === 0 ? 4.5 : 1.6;
          for (let p = 0; p < activeBolt.paths.length; p++) {
            const path = activeBolt.paths[p];
            if (p > 0 && pass === 1) ctx.lineWidth = 1.0;
            ctx.beginPath();
            ctx.moveTo(path[0][0], path[0][1]);
            for (let i = 1; i < path.length; i++) {
              ctx.lineTo(path[i][0], path[i][1]);
            }
            ctx.stroke();
          }
        }
        ctx.restore();
      }

      // 3. Slanted animated rainfall streaks
      const windX = -0.22;
      ctx.lineWidth = 1.6;
      ctx.lineCap = 'round';
      for (let i = 0; i < activeDropCount; i++) {
        const d = drops[i];
        d.y += d.speed * (0.85 + stormNorm * 0.35) * dt;
        d.x += d.speed * windX * dt;
        if (d.y > height + 30) {
          d.y = -30 - ((i * 19) % 90);
          d.x = (d.x + width * 1.35) % (width + 140);
        }
        if (d.x < -50) {
          d.x += width + 100;
        }
        ctx.strokeStyle = `rgba(186, 230, 253, ${Math.min(0.72, d.alpha * (0.85 + stormNorm * 0.35))})`;
        ctx.beginPath();
        ctx.moveTo(d.x, d.y);
        ctx.lineTo(d.x + d.len * windX, d.y + d.len);
        ctx.stroke();
      }

      // 4. Crisp surface raindrop splash ripples
      ctx.lineWidth = 1.2;
      for (const s of splashes) {
        s.r = Math.max(0.6, s.r + 18 * dt);
        if (s.r >= s.maxR) {
          s.r = 0.6;
          s.x = ((s.x + 211) % Math.max(width - 40, 200)) + 20;
          s.y = height * 0.45 + ((s.y + 137) % Math.max(height * 0.48, 180));
        }
        const progress = Math.min(1, s.r / s.maxR);
        const a = (1 - progress) * (0.45 + stormNorm * 0.2);
        ctx.strokeStyle = `rgba(224, 242, 254, ${a})`;
        ctx.beginPath();
        ctx.ellipse(s.x, s.y, s.r * 1.5, s.r * 0.6, 0, 0, Math.PI * 2);
        ctx.stroke();
      }

      rafId = requestAnimationFrame(frame);
    };

    rafId = requestAnimationFrame(frame);

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener('resize', resize);
    };
  }, [enabled]);

  if (!enabled) return null;

  return <canvas ref={canvasRef} className="weather-overlay-canvas" aria-hidden="true" />;
}
