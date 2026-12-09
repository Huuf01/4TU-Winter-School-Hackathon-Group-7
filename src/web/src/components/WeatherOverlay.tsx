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
  alpha: number;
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
      width = Math.max(1, Math.floor(rect.width));
      height = Math.max(1, Math.floor(rect.height));
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    window.addEventListener('resize', resize);

    const clouds: CloudPuff[] = Array.from({ length: 14 }, (_, i) => ({
      x: ((i * 217) % Math.max(width, 1200)) - 180,
      yFrac: 0.04 + (i % 5) * 0.048,
      rx: 170 + (i % 4) * 55,
      ry: 58 + (i % 3) * 22,
      speed: 10 + (i % 4) * 5,
      alpha: 0.2 + (i % 3) * 0.07,
    }));

    const maxDrops = 240;
    const drops: RainDrop[] = Array.from({ length: maxDrops }, (_, i) => ({
      x: ((i * 97) % Math.max(width, 1200)),
      y: ((i * 53) % Math.max(height, 800)),
      len: 14 + (i % 5) * 5,
      speed: 580 + (i % 6) * 85,
      alpha: 0.18 + (i % 4) * 0.07,
    }));

    const splashes: SplashRing[] = Array.from({ length: 18 }, (_, i) => ({
      x: ((i * 173) % Math.max(width, 1000)),
      y: Math.max(height * 0.45, 220) + ((i * 89) % Math.max(height * 0.48, 250)),
      r: (i % 6) * 1.5,
      maxR: 6 + (i % 4) * 2.5,
      alpha: 0.3,
    }));

    let rafId = 0;
    let lastTime = performance.now();
    let flashAlpha = 0;
    let nextFlashAt = performance.now() + 4500;
    let flashXFrac = 0.5;

    const frame = (now: number) => {
      const dt = Math.min(0.05, (now - lastTime) / 1000);
      lastTime = now;

      const mmPerH = intensityRef.current;
      const stormNorm = Math.min(1, Math.max(0.2, mmPerH / 65));
      const activeDropCount = Math.round(100 + stormNorm * 140);

      ctx.clearRect(0, 0, width, height);

      // 1. Upper storm cloud deck gradient
      const deckH = height * 0.34;
      const deckGrad = ctx.createLinearGradient(0, 0, 0, deckH);
      deckGrad.addColorStop(0, `rgba(15, 23, 42, ${0.42 + stormNorm * 0.2})`);
      deckGrad.addColorStop(0.55, `rgba(30, 41, 59, ${0.22 + stormNorm * 0.14})`);
      deckGrad.addColorStop(1, 'rgba(15, 23, 42, 0)');
      ctx.fillStyle = deckGrad;
      ctx.fillRect(0, 0, width, deckH);

      // Subtle distant lightning glow inside the cloud deck for intense cloudbursts
      if (mmPerH >= 35 && now >= nextFlashAt) {
        flashAlpha = 0.24;
        flashXFrac = 0.22 + ((now * 0.0013) % 0.6);
        nextFlashAt = now + 4800 + ((now * 7) % 4500);
      }
      if (flashAlpha > 0.005) {
        const lx = width * flashXFrac;
        const ly = height * 0.12;
        const lg = ctx.createRadialGradient(lx, ly, 10, lx, ly, 240);
        lg.addColorStop(0, `rgba(186, 230, 253, ${flashAlpha})`);
        lg.addColorStop(1, 'rgba(186, 230, 253, 0)');
        ctx.fillStyle = lg;
        ctx.fillRect(0, 0, width, deckH);
        flashAlpha *= Math.pow(0.04, dt);
      }

      // 2. Drifting storm cloud puffs
      for (const c of clouds) {
        c.x += c.speed * dt;
        if (c.x - c.rx > width + 80) {
          c.x = -c.rx - 60;
        }
        const cy = height * c.yFrac;
        ctx.save();
        ctx.translate(c.x, cy);
        ctx.scale(1, c.ry / c.rx);
        const cg = ctx.createRadialGradient(0, 0, c.rx * 0.12, 0, 0, c.rx);
        cg.addColorStop(0, `rgba(51, 65, 85, ${c.alpha * (0.75 + stormNorm * 0.45)})`);
        cg.addColorStop(0.55, `rgba(30, 41, 59, ${c.alpha * 0.6})`);
        cg.addColorStop(1, 'rgba(15, 23, 42, 0)');
        ctx.fillStyle = cg;
        ctx.beginPath();
        ctx.arc(0, 0, c.rx, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }

      // 3. Slanted animated rainfall streaks
      const windX = -0.22;
      ctx.lineWidth = 1.15;
      ctx.lineCap = 'round';
      for (let i = 0; i < activeDropCount; i++) {
        const d = drops[i];
        d.y += d.speed * (0.85 + stormNorm * 0.35) * dt;
        d.x += d.speed * windX * dt;
        if (d.y > height + 20) {
          d.y = -20 - ((i * 19) % 80);
          d.x = (d.x + width * 1.35) % (width + 120);
        }
        if (d.x < -40) {
          d.x += width + 80;
        }
        ctx.strokeStyle = `rgba(186, 230, 253, ${d.alpha * (0.65 + stormNorm * 0.5)})`;
        ctx.beginPath();
        ctx.moveTo(d.x, d.y);
        ctx.lineTo(d.x + d.len * windX, d.y + d.len);
        ctx.stroke();
      }

      // 4. Subtle surface raindrop splash ripples
      ctx.lineWidth = 1;
      for (const s of splashes) {
        s.r += 16 * dt;
        if (s.r >= s.maxR) {
          s.r = 0.5;
          s.x = ((s.x + 211) % Math.max(width - 40, 200)) + 20;
          s.y = height * 0.48 + ((s.y + 137) % Math.max(height * 0.45, 160));
        }
        const progress = s.r / s.maxR;
        const a = (1 - progress) * 0.22 * stormNorm;
        ctx.strokeStyle = `rgba(186, 230, 253, ${a})`;
        ctx.beginPath();
        ctx.ellipse(s.x, s.y, s.r * 1.4, s.r * 0.55, 0, 0, Math.PI * 2);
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
