// Line drawing shown while loading: joins the measured hard points (docs/CONTRACT.md, section 3) into the main lines of
// the car, projected through the camera at the spawn point. The real car renders in exactly the same place, so as the
// drawing fades out it looks as if the sketch has turned into the real thing.
// Each line: [kind, points...]. In kind, c = smooth curve, l = polyline, adding m = one on each side, adding r = red
// line. Points are [x, y, z], positive on the left.
const LINES = [
  // Hood and nose
  ['cmr', [0.87, 0.8, 1.31], [0.755, 0.725, 1.64], [0.63, 0.62, 1.95], [0.505, 0.5, 2.25], [0.395, 0.389, 2.484]],
  ['lmr', [0.395, 0.389, 2.484], [0.94, 0.15, 2.12], [0.99, 0.144, 1.754]],
  ['c', [0.395, 0.389, 2.484], [0.2, 0.37, 2.525], [0, 0.361, 2.54], [-0.2, 0.37, 2.525], [-0.395, 0.389, 2.484]],
  ['cm', [0.343, 0.768, 1.46], [0.39, 0.695, 1.74], [0.36, 0.605, 2.03]],
  ['l', [-0.18, 0.28, 2.6], [0.18, 0.28, 2.6], [0.18, 0.17, 2.6], [-0.18, 0.17, 2.6], [-0.18, 0.28, 2.6]],
  ['lm', [0, 0.12, 2.55], [0.4, 0.126, 2.53], [0.51, 0.1, 2.5], [0.95, 0.122, 2.13], [1.0, 0.126, 1.752]],
  // Headlights: the Y shape of the DRL and the top edge of the lens
  ['lm', [0.5, 0.396, 2.41], [0.841, 0.432, 2.146], [0.888, 0.636, 1.85], [0.45, 0.425, 2.43]],
  ['lm', [0.841, 0.432, 2.146], [0.898, 0.253, 2.0]],
  // Windshield, A-pillars, roof
  [
    'c',
    [0.79, 0.82, 1.28],
    [0.6, 0.815, 1.385],
    [0.32, 0.808, 1.45],
    [0, 0.805, 1.47],
    [-0.32, 0.808, 1.45],
    [-0.6, 0.815, 1.385],
    [-0.79, 0.82, 1.28],
  ],
  ['c', [0.593, 1.1, 0.415], [0.3, 1.108, 0.33], [0, 1.108, 0.3], [-0.3, 1.108, 0.33], [-0.593, 1.1, 0.415]],
  [
    'cmr',
    [0.784, 0.83, 1.243],
    [0.715, 0.93, 1.0],
    [0.649, 1.03, 0.709],
    [0.593, 1.1, 0.415],
    [0.6, 1.127, 0.133],
    [0.6, 1.125, -0.186],
    [0.57, 1.123, -0.396],
  ],
  ['cm', [0.6, 1.13, -0.03], [0.48, 1.155, -0.25], [0.32, 1.165, -0.4], [0.16, 1.152, -0.25], [0, 1.146, -0.1]],
  // Side window, beltline, door, side mirror
  [
    'l',
    [0.8, 0.871, -0.134],
    [0.62, 0.984, -0.146],
    [0.605, 0.999, -0.027],
    [0.6, 1.004, 0.133],
    [0.61, 0.986, 0.345],
    [0.65, 0.932, 0.556],
    [0.68, 0.889, 0.66],
    [0.8, 0.757, 0.661],
  ],
  [
    'c',
    [0.9, 0.748, 0.938],
    [0.8, 0.757, 0.661],
    [0.815, 0.8, 0.234],
    [0.82, 0.832, -0.025],
    [0.82, 0.887, -0.299],
    [0.8, 0.95, -0.524],
    [0.82, 0.96, -0.6],
    [0.9, 0.878, -0.85],
  ],
  ['l', [0.82, 0.887, -0.299], [0.9, 0.777, -0.392], [0.94, 0.611, -0.338], [0.97, 0.261, -0.167]],
  ['l', [0.9, 0.748, 0.938], [0.98, 0.573, 1.1], [0.98, 0.553, 0.954], [0.98, 0.213, 0.7]],
  [
    'l',
    [0.9, 0.815, 0.86],
    [0.87, 0.87, 0.93],
    [0.93, 0.915, 0.84],
    [1.04, 0.915, 0.74],
    [1.1, 0.86, 0.665],
    [1.06, 0.795, 0.77],
    [0.9, 0.815, 0.86],
  ],
  // Fenders and rear shoulder
  ['c', [0.888, 0.636, 1.85], [0.885, 0.755, 1.62], [0.87, 0.814, 1.38], [0.88, 0.8, 1.15], [0.9, 0.748, 0.938]],
  ['c', [-0.888, 0.636, 1.85], [-0.885, 0.755, 1.62], [-0.87, 0.814, 1.38], [-0.82, 0.815, 1.27]],
  ['l', [0.57, 1.123, -0.396], [0.74, 1.063, -0.449], [0.9, 0.878, -0.85]],
  ['c', [0.74, 1.063, -0.449], [0.76, 1.032, -1.028], [0.8, 0.988, -1.491], [0.83, 0.92, -1.86], [0.75, 0.823, -2.18]],
  [
    'c',
    [0.9, 0.878, -0.85],
    [0.93, 0.925, -1.1],
    [0.92, 0.949, -1.349],
    [0.92, 0.93, -1.627],
    [0.93, 0.878, -1.86],
    [0.78, 0.804, -2.124],
  ],
  // Side intake and side skirt
  [
    'l',
    [0.9, 0.878, -0.85],
    [0.97, 0.683, -0.12],
    [0.97, 0.349, -0.42],
    [0.99, 0.425, -0.63],
    [0.93, 0.712, -0.347],
    [0.97, 0.683, -0.12],
  ],
  ['lr', [1.0, 0.433, -0.965], [1.0, 0.352, -0.575], [0.97, 0.261, -0.167], [0.98, 0.213, 0.7]],
  ['l', [0.98, 0.138, 0.95], [0.97, 0.126, -0.11], [0.99, 0.162, -0.97]],
  // Rear wing
  [
    'l',
    [-0.72, 1.055, -2.12],
    [0.7, 1.055, -2.12],
    [0.86, 1.078, -2.129],
    [0.88, 0.975, -1.914],
    [0.72, 1.028, -1.768],
    [0.55, 1.015, -1.85],
    [-0.55, 1.015, -1.85],
  ],
];
// Wheels: center [x, y, z], radius, start and end angle (degrees). 0 degrees points to the nose, increasing
// counterclockwise (upward)
const F = [0.9945, 0.347, 1.3895];
const R = [1.0075, 0.37, -1.3895];
const ARCS = [
  [...F, 0.347, 0, 360],
  [...F, 0.262, 0, 360],
  [...F, 0.05, 0, 360, 'r'],
  [...F, 0.38, -4, 200],
  [...R, 0.37, 0, 360],
  [...R, 0.275, 0, 360],
  [...R, 0.05, 0, 360, 'r'],
  [...R, 0.41, 8, 190],
];

const curve = (p, n = 6) => {
  // Catmull-Rom, passes through every point
  const out = [];
  for (let i = 0; i < p.length - 1; i++) {
    const a = p[i - 1] ?? p[i];
    const b = p[i];
    const c = p[i + 1];
    const d = p[i + 2] ?? c;
    for (let k = 0; k < n; k++) {
      const t = k / n;
      out.push(
        b.map(
          (_, j) =>
            0.5 *
            (2 * b[j] +
              (c[j] - a[j]) * t +
              (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t +
              (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t ** 3),
        ),
      );
    }
  }
  return [...out, p.at(-1)];
};
const ink = [];
const red = [];
for (const [kind, ...pts] of LINES) {
  const p = kind.includes('c') ? curve(pts) : pts;
  const to = kind.includes('r') ? red : ink;
  to.push(p);
  if (kind.includes('m')) to.push(p.map(([x, y, z]) => [-x, y, z]));
}
for (const [x, y, z, r, a0, a1, c] of ARCS) {
  const n = Math.max(12, Math.round((a1 - a0) / 9));
  const p = Array.from({ length: n + 1 }, (_, i) => {
    const a = ((a0 + ((a1 - a0) * i) / n) * Math.PI) / 180;
    return [x, y + Math.sin(a) * r, z + Math.cos(a) * r];
  });
  (c ? red : ink).push(p);
}

// cam = { pos:[x,y,z], at:[x,y,z], fov, zoom, roll }; returns two SVG paths
export function outlinePaths(cam, w, h) {
  const f = cam.at.map((v, i) => v - cam.pos[i]);
  const l = Math.hypot(...f);
  f.forEach((v, i) => (f[i] = v / l));
  const g = Math.hypot(f[0], f[2]);
  const r0 = [-f[2] / g, 0, f[0] / g];
  const u0 = [r0[1] * f[2] - r0[2] * f[1], r0[2] * f[0] - r0[0] * f[2], r0[0] * f[1] - r0[1] * f[0]];
  const c = Math.cos(cam.roll ?? 0);
  const s = Math.sin(cam.roll ?? 0);
  const r = r0.map((v, i) => c * v + s * u0[i]);
  const u = u0.map((v, i) => c * v - s * r0[i]);
  const k = (h / 2 / Math.tan((cam.fov * Math.PI) / 360)) * (cam.zoom ?? 1);
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const px = (p) => {
    const d = p.map((v, i) => v - cam.pos[i]);
    const z = Math.max(0.05, dot(d, f));
    return `${(w / 2 + (k * dot(d, r)) / z).toFixed(1)} ${(h / 2 - (k * dot(d, u)) / z).toFixed(1)}`;
  };
  const path = (set) => set.map((p) => 'M' + p.map(px).join('L')).join('');
  return { ink: path(ink), red: path(red) };
}
