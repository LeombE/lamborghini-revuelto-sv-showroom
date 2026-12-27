// Subtle motion layered on top of the camera: breathing, engine vibration, the sink when sitting down. The amounts are
// tiny, and turning it off does not affect the controls.
import { RAD, clamp, damp } from './math.js';
export function createFeel(ctx) {
  const out = { x: 0, y: 0, pitch: 0, roll: 0 };
  const drop = { x: 0, v: 0 };
  const W = 17;
  const Z = 0.42;
  const D = W * Math.sqrt(1 - Z * Z);
  let t = 0;
  let breath = 0;
  let buzz = 0;
  return {
    out,
    thump(v) {
      drop.v -= v;
    },
    step(dt, { seated, still, calm, zoom }) {
      t += dt;
      breath = damp(breath, calm ? 0 : seated ? 1 : still ? 0.6 : 0, 2, dt);
      buzz = damp(buzz, seated ? clamp(+ctx.car.vibe || 0, 0, 1) : 0, 14, dt);
      // Rebound of the seat cushion
      const e = Math.exp(-Z * W * dt);
      const c = Math.cos(D * dt);
      const s = Math.sin(D * dt);
      const x = drop.x;
      const v = drop.v;
      drop.x = e * (x * c + ((v + Z * W * x) / D) * s);
      drop.v = e * (v * c - ((Z * W * v + W * W * x) / D) * s);
      // About 14 breaths per minute; angular shake scales down with zoom, or the view would wobble
      const b = Math.sin(t * 1.5);
      const b2 = Math.sin(t * 1.5 - 0.9);
      const k = calm ? 0 : buzz;
      const r = zoom * k;
      out.x = 0.0006 * breath * Math.sin(t * 0.83) + 0.00045 * k * Math.sin(t * 91);
      out.y = 0.0016 * breath * b + 0.0008 * k * (Math.sin(t * 113) + 0.6 * Math.sin(t * 71 + 1)) + (calm ? 0 : drop.x);
      out.pitch = (0.05 * breath * b2 * zoom + 0.035 * r * Math.sin(t * 101 + 2)) * RAD;
      out.roll = 0.03 * r * Math.sin(t * 83) * RAD;
    },
  };
}
