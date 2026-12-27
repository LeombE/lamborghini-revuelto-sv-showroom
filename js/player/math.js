// Small math helpers for the camera: frame-rate-independent damping, curves that are continuous everywhere, inertial
// blending.
export const TAU = Math.PI * 2;
export const RAD = Math.PI / 180;
export const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
export const lerp = (a, b, k) => a + (b - a) * k;
// Smooth ramp 0 → 1
export const ramp = (a, b, v) => {
  const k = clamp((v - a) / (b - a), 0, 1);
  return k * k * (3 - 2 * k);
};
// 0 → 1 with zero velocity and acceleration at both ends
export const blend = (k) => k * k * k * (k * (k * 6 - 15) + 10);
// Wrap an angle into ±180°
export const wrap = (a) => {
  const r = (a + Math.PI) % TAU;
  return (r < 0 ? r + TAU : r) - Math.PI;
};
// Exponential approach, same result at any frame rate
export const damp = (cur, to, rate, dt) => to + (cur - to) * Math.exp(-rate * dt);

// Critically damped spring (exact solution, so it neither overshoots nor diverges). s = { x, v }, time ≈ seconds to
// cover more than half the distance
export function follow(s, to, time, dt) {
  const w = 2 / time;
  const e = Math.exp(-w * dt);
  const a = s.x - to;
  const b = s.v + w * a;
  s.x = to + (a + b * dt) * e;
  s.v = (s.v - w * b * dt) * e;
  return s.x;
}

// Cubic spline through every keyframe: position, velocity and acceleration are all continuous, so the camera passes the
// keyframes without a visible kink. v0, v1 = start and end velocity
export function spline(ts, ys, v0 = 0, v1 = 0) {
  const n = ts.length;
  const m = new Float64Array(n);
  const c = new Float64Array(n);
  const h = (i) => ts[i + 1] - ts[i];
  const d = (i) => (ys[i + 1] - ys[i]) / h(i);
  m[0] = v0;
  m[n - 1] = v1;
  for (let i = 1; i < n - 1; i++) {
    // Tridiagonal system; the unknowns are the velocities at the keyframes
    const a = h(i);
    const g = h(i - 1);
    const k = 2 * (a + g) - a * c[i - 1];
    c[i] = g / k;
    m[i] = (3 * (a * d(i - 1) + g * d(i)) - (i === n - 2 ? g * v1 : 0) - a * m[i - 1]) / k;
  }
  for (let i = n - 3; i > 0; i--) m[i] -= c[i] * m[i + 1];
  return (t) => {
    if (t <= ts[0]) return ys[0];
    if (t >= ts[n - 1]) return ys[n - 1];
    let i = 0;
    while (t > ts[i + 1]) i++;
    const s = h(i);
    const u = (t - ts[i]) / s;
    const u2 = u * u;
    const u3 = u2 * u;
    return (
      (2 * u3 - 3 * u2 + 1) * ys[i] +
      (u3 - 2 * u2 + u) * s * m[i] +
      (3 * u2 - 2 * u3) * ys[i + 1] +
      (u3 - u2) * s * m[i + 1]
    );
  };
}

// Inertial blending: at the moment manual control hands over to a scripted move, the pose offset x0 and velocity offset
// v0 ease to zero within T seconds, so a move can pick up from any pose at any speed
export function settle(x0, v0, T) {
  // Already moving toward the target: finish early to avoid overshooting
  if (x0 * v0 < 0) T = Math.min(T, (-5 * x0) / v0);
  if (!(T > 1e-4)) return () => 0;
  const A = -(6 * v0 * T + 12 * x0) / (2 * T ** 5);
  const B = (16 * v0 * T + 30 * x0) / (2 * T ** 4);
  const C = -(12 * v0 * T + 20 * x0) / (2 * T ** 3);
  return (t) => (t >= T ? 0 : (((A * t + B) * t + C) * t * t + v0) * t + x0);
}
