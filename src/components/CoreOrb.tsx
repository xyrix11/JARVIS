import { useEffect, useRef } from "react";

export type CoreMode = "idle" | "thinking" | "listening" | "speaking";
type V = [number, number, number];

// A golden holographic wireframe sphere: meridians, rings, tangled filaments, nodes and a bright core.
export default function CoreOrb({ size = 420, mode = "idle" }: { size?: number; mode?: CoreMode }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const modeRef = useRef(mode);
  modeRef.current = mode;

  useEffect(() => {
    const cv = ref.current!;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    cv.width = size * dpr; cv.height = size * dpr;
    const g = cv.getContext("2d")!;
    g.scale(dpr, dpr);
    const cx = size / 2, cy = size / 2, R = size * 0.34;
    const GOLD = "255,181,46", PALE = "255,229,170";

    const nodes: V[] = Array.from({ length: 170 }, () => {
      const u = Math.random() * 2 - 1, t = Math.random() * Math.PI * 2, s = Math.sqrt(1 - u * u);
      return [s * Math.cos(t), u, s * Math.sin(t)];
    });
    const chords: [V, V][] = Array.from({ length: 90 }, () => [nodes[(Math.random() * nodes.length) | 0], nodes[(Math.random() * nodes.length) | 0]]);
    const sparks = Array.from({ length: 70 }, () => ({ a: Math.random() * 6.283, r: 1.12 + Math.random() * 0.7, s: 0.05 + Math.random() * 0.25, y: (Math.random() - 0.5) * 1.5 }));
    const ringsLat = Array.from({ length: 13 }, (_, i) => -1.4 + (i * 2.8) / 12);
    const ringsLon = Array.from({ length: 16 }, (_, i) => (i * Math.PI) / 16);

    let ay = 0, ax = 0.35, energy = 1, pulse = 0, last = performance.now(), raf = 0;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const rot = (v: V, yaw = ay, pitch = ax): V => {
      const cY = Math.cos(yaw), sY = Math.sin(yaw);
      const x1 = v[0] * cY + v[2] * sY, z1 = -v[0] * sY + v[2] * cY;
      const cX = Math.cos(pitch), sX = Math.sin(pitch);
      return [x1, v[1] * cX - z1 * sX, v[1] * sX + z1 * cX];
    };
    const P = (v: V, k = 1): [number, number, number] => { const f = 1 / (1 - 0.16 * v[2]); return [cx + v[0] * R * k * f, cy + v[1] * R * k * f, v[2]]; };

    const strokePoly = (pts: V[], front: number, back: number, w: number, closed = true, k = 1) => {
      const a = new Path2D(), b = new Path2D();
      const n = pts.length;
      for (let i = 0; i < (closed ? n : n - 1); i++) {
        const p = P(pts[i], k), q = P(pts[(i + 1) % n], k);
        const path = p[2] + q[2] >= 0 ? a : b;
        path.moveTo(p[0], p[1]); path.lineTo(q[0], q[1]);
      }
      g.lineWidth = w;
      g.strokeStyle = `rgba(${GOLD},${back})`; g.stroke(b);
      g.strokeStyle = `rgba(${GOLD},${front})`; g.stroke(a);
    };

    const draw = (now: number) => {
      g.clearRect(0, 0, size, size);
      g.globalCompositeOperation = "lighter";
      const m = modeRef.current;
      const beat = 1 + 0.06 * Math.sin(now / (m === "thinking" ? 120 : 600)) + (m === "speaking" ? 0.08 * Math.sin(now / 70) : 0);

      // soft halo
      const halo = g.createRadialGradient(cx, cy, 0, cx, cy, R * 1.9);
      halo.addColorStop(0, `rgba(${GOLD},${0.22 * energy})`); halo.addColorStop(0.45, `rgba(${GOLD},0.06)`); halo.addColorStop(1, "rgba(0,0,0,0)");
      g.fillStyle = halo; g.fillRect(0, 0, size, size);

      // latitude rings and meridians
      for (const lat of ringsLat) {
        const pts: V[] = Array.from({ length: 64 }, (_, i) => rot([Math.cos(lat) * Math.cos((i / 64) * 6.2832), Math.sin(lat), Math.cos(lat) * Math.sin((i / 64) * 6.2832)]));
        strokePoly(pts, 0.5, 0.12, 0.8, true, beat);
      }
      for (const lon of ringsLon) {
        const pts: V[] = Array.from({ length: 64 }, (_, i) => { const t = (i / 64) * 6.2832; return rot([Math.cos(t) * Math.cos(lon), Math.sin(t), Math.cos(t) * Math.sin(lon)]); });
        strokePoly(pts, 0.4, 0.09, 0.7, true, beat);
      }

      // tangled filaments (chords through the sphere)
      g.lineWidth = 0.6;
      for (const [a, b] of chords) {
        const p = P(rot(a), beat), q = P(rot(b), beat);
        g.strokeStyle = `rgba(${PALE},${0.1 + 0.12 * ((p[2] + q[2] + 2) / 4)})`;
        g.beginPath(); g.moveTo(p[0], p[1]); g.lineTo(q[0], q[1]); g.stroke();
      }

      // three tilted orbit rings, bright and partly dashed
      const tilts: [number, number, number, number][] = [[0.3, 0.9, 0.55, 1.02], [1.2, -0.4, -0.7, 1.12], [-0.6, 0.2, 1.3, 1.24]];
      tilts.forEach(([yaw, pitch, spin, rad], i) => {
        const pts: V[] = Array.from({ length: 90 }, (_, j) => { const t = (j / 90) * 6.2832; return rot(rot([Math.cos(t) * rad, 0, Math.sin(t) * rad], ay * spin * 1.4 + yaw, 0), 0, pitch + ax * 0.2); });
        g.setLineDash(i === 1 ? [14, 10] : i === 2 ? [3, 7] : []);
        strokePoly(pts, 0.85, 0.3, i === 0 ? 1.6 : 1, true, beat);
      });
      g.setLineDash([]);

      // nodes
      for (const n of nodes) {
        const p = P(rot(n), beat);
        const a = 0.25 + 0.55 * ((p[2] + 1) / 2);
        g.fillStyle = `rgba(${PALE},${a})`;
        g.beginPath(); g.arc(p[0], p[1], 0.9 + 1.2 * ((p[2] + 1) / 2), 0, 6.2832); g.fill();
      }

      // sparks drifting around the sphere
      for (const s of sparks) {
        const a = s.a + now / 1000 * s.s * energy;
        const v = rot([Math.cos(a) * s.r, s.y, Math.sin(a) * s.r]);
        const p = P(v, 1);
        g.fillStyle = `rgba(${GOLD},${0.2 + 0.5 * ((v[2] + 1.8) / 3.6)})`;
        g.beginPath(); g.arc(p[0], p[1], 1.1, 0, 6.2832); g.fill();
      }

      // listening ripples
      if (m === "listening") {
        for (let i = 0; i < 3; i++) {
          const t = ((now / 1400) + i / 3) % 1;
          g.strokeStyle = `rgba(${GOLD},${0.5 * (1 - t)})`; g.lineWidth = 1.4;
          g.beginPath(); g.arc(cx, cy, R * (0.4 + t * 1.3), 0, 6.2832); g.stroke();
        }
      }

      // the core
      const cr = R * (0.2 + 0.03 * Math.sin(pulse)) * (m === "thinking" ? 1.25 : 1);
      const core = g.createRadialGradient(cx, cy, 0, cx, cy, cr * 3);
      core.addColorStop(0, "rgba(255,250,235,1)"); core.addColorStop(0.18, `rgba(${PALE},0.95)`); core.addColorStop(0.5, `rgba(${GOLD},0.35)`); core.addColorStop(1, "rgba(0,0,0,0)");
      g.fillStyle = core; g.beginPath(); g.arc(cx, cy, cr * 3, 0, 6.2832); g.fill();
      g.lineWidth = 0.8;
      for (let i = 0; i < 10; i++) {
        const a = (i / 10) * 6.2832 + now / 2500 * energy, l = cr * (2.2 + 1.2 * Math.sin(now / 500 + i * 1.7));
        g.strokeStyle = `rgba(${PALE},0.35)`;
        g.beginPath(); g.moveTo(cx + Math.cos(a) * cr * 0.5, cy + Math.sin(a) * cr * 0.5); g.lineTo(cx + Math.cos(a) * l, cy + Math.sin(a) * l); g.stroke();
      }
    };

    const frame = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000); last = now;
      const m = modeRef.current;
      const target = m === "thinking" ? 2.6 : m === "listening" ? 1.5 : m === "speaking" ? 1.8 : 1;
      energy += (target - energy) * Math.min(1, dt * 3);
      ay += dt * 0.22 * energy; ax = 0.35 + Math.sin(now / 5000) * 0.08; pulse += dt * (2 + energy * 2);
      draw(now);
      raf = requestAnimationFrame(frame);
    };
    if (reduce) draw(performance.now()); else raf = requestAnimationFrame(frame);
    return () => cancelAnimationFrame(raf);
  }, [size]);

  return <canvas ref={ref} style={{ width: size, height: size, display: "block" }} aria-hidden />;
}
