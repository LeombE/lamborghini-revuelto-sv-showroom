// Pathfinding for auto-walking: goes from a to b around the car body, open doors, pillars and walls. Walks straight
// when possible, otherwise through a few waypoints around the car.
import { PLAYER } from '../config.js';
const R = PLAYER.radius - 0.015;
const STEP = 0.1;
const RING = [1, -1]
  .flatMap((s) =>
    [
      [1.54, -0.3],
      [1.54, 1.5],
      [1.4, 2.35],
      [1.02, 2.92],
      [1.42, -1.75],
      [1.32, -2.75],
      [2.3, -0.3],
      [2.3, 1.6],
      [2.2, 3.0],
      [2.2, -2.6],
    ].map(([x, z]) => [x * s, z]),
  )
  .concat([
    [0, 2.95],
    [0, -2.85],
    [0, 3.7],
    [0, -3.6],
  ]);

export const isFree = (ctx, x, z, r = R) => {
  const [u, w] = ctx.colliders.resolve(x, z, r);
  return Math.hypot(u - x, w - z) < 0.006;
};
export const isClear = (ctx, a, b, r = R) => {
  const n = Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / STEP);
  for (let i = 1; i < n; i++)
    if (!isFree(ctx, a[0] + ((b[0] - a[0]) * i) / n, a[1] + ((b[1] - a[1]) * i) / n, r)) return false;
  return true;
};

// Returns [[x, z], ...] (without the start point), or null when there is no way through at all
export function findRoute(ctx, a, b) {
  // A door is pushing against the start point: step aside first
  const s = ctx.colliders.resolve(a[0], a[1], R);
  if (Math.hypot(s[0] - a[0], s[1] - a[1]) > 0.004) {
    const r = findRoute(ctx, s, b);
    return r && [s, ...r];
  }
  if (isClear(ctx, a, b)) return [b];
  const pts = [a, b, ...RING.filter(([x, z]) => isFree(ctx, x, z))];
  const n = pts.length;
  const cost = Array(n).fill(Infinity);
  const prev = Array(n).fill(-1);
  const done = Array(n).fill(false);
  cost[0] = 0;
  for (;;) {
    let i = -1;
    for (let k = 0; k < n; k++) if (!done[k] && cost[k] < Infinity && (i < 0 || cost[k] < cost[i])) i = k;
    if (i < 0) return null;
    if (i === 1) break;
    done[i] = true;
    for (let k = 1; k < n; k++) {
      if (done[k]) continue;
      const c = cost[i] + Math.hypot(pts[k][0] - pts[i][0], pts[k][1] - pts[i][1]) + 0.05;
      if (c < cost[k] && isClear(ctx, pts[i], pts[k])) {
        cost[k] = c;
        prev[k] = i;
      }
    }
  }
  const out = [];
  for (let i = 1; i > 0; i = prev[i]) out.unshift(pts[i]);
  return out;
}
