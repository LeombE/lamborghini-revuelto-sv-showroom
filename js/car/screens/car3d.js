// The small car on the screens: feature faces and feature lines built from the real car's hard points, projected onto
// the canvas.
// The top view, three-quarter view and side line drawing share one set of data. The doors lift about the real hinge
// axis by the real angle, and the paint uses the current color.
// Same coordinates as the web scene: X positive to the left, Y up, Z toward the front. Only the left half is listed (x
// ≥ 0); the right half is mirrored.
import { CAR } from '../../config.js';

// ---------- Feature points ----------
// Hood centerline
const N = [
  [0, 0.357, 2.476],
  [0, 0.484, 2.32],
  [0, 0.569, 2.19],
  [0, 0.65, 1.993],
  [0, 0.717, 1.795],
  [0, 0.762, 1.56],
];
const COWL = [
  [0, 0.792, 1.42],
  [0.45, 0.8, 1.38],
  [0.8, 0.805, 1.265],
]; // Lower edge of the windshield
// Red line on the A-pillar
const PIL = [
  [0.8, 0.805, 1.265],
  [0.73, 0.86, 1.165],
  [0.7, 0.931, 1.014],
  [0.66, 0.991, 0.859],
  [0.625, 1.046, 0.7],
  [0.6, 1.085, 0.541],
  [0.56, 1.127, 0.218],
];
// Side edge of the roof
const ROOF = [
  [0.56, 1.127, 0.218],
  [0.55, 1.134, -0.108],
  [0.56, 1.121, -0.433],
  [0.58, 1.081, -0.757],
];
// Red line running to the rear
const RAIL = [
  [0.58, 1.081, -0.757],
  [0.61, 1.048, -1.08],
  [0.66, 0.983, -1.597],
  [0.66, 0.915, -2.05],
  [0.6, 0.894, -2.3],
];
const SPINE = [
  [0, 1.14, 0.3],
  [0, 1.16, 0.06],
  [0, 1.16, -0.175],
  [0, 1.152, -0.527],
  [0, 1.132, -0.8],
  [0, 1.078, -1.243],
  [0, 1.021, -1.789],
  [0, 0.95, -2.3],
  [0, 0.905, -2.42],
];
const HOOD = [
  [0.915, 0.785, 1.06],
  [0.627, 0.625, 1.75],
  [0.397, 0.405, 2.355],
]; // Red line on the hood
// Top of the front fender
const CREST = [
  [0.9, 0.738, 0.947],
  [0.9, 0.772, 1.097],
  [0.895, 0.794, 1.217],
  [0.9, 0.797, 1.374],
  [0.91, 0.755, 1.575],
  [0.895, 0.648, 1.77],
];
// Beltline
const BELT = [
  [0.9, 0.738, 0.947],
  [0.84, 0.747, 0.673],
  [0.83, 0.791, 0.242],
  [0.82, 0.816, 0.024],
  [0.81, 0.839, -0.087],
  [0.8, 0.889, -0.283],
];
const TIP = [0.76, 0.967, -0.601];
const GLASS = [
  [0.855, 0.752, 0.92],
  [0.8, 0.83, 0.8],
  [0.74, 0.878, 0.676],
  [0.67, 0.957, 0.495],
  [0.615, 1.001, 0.161],
  [0.63, 0.985, -0.152],
  [0.8, 0.845, -0.1],
  [0.82, 0.816, 0.024],
  [0.83, 0.791, 0.242],
  [0.84, 0.747, 0.673],
];
// Upper door crease
const CREASE = [
  [0.99, 0.541, 1.097],
  [0.99, 0.583, 0.854],
  [1.0, 0.62, 0.556],
  [0.99, 0.661, 0.194],
  [0.97, 0.686, -0.083],
];
const LOW = [
  [1.0, 0.379, -0.315],
  [1.0, 0.358, -0.054],
  [1.0, 0.328, 0.25],
  [0.99, 0.278, 0.746],
]; // Lower door crease
// Red line on the side skirt
const SILL = [
  [1.0, 0.447, -0.959],
  [1.0, 0.379, -0.672],
  [1.0, 0.325, -0.487],
  [1.0, 0.268, -0.179],
  [1.0, 0.237, 0.248],
  [0.98, 0.214, 0.714],
];
const DOOR_REAR = [
  [0.8, 0.889, -0.283],
  [0.88, 0.795, -0.359],
  [0.91, 0.743, -0.361],
  [0.96, 0.606, -0.315],
  [0.98, 0.266, -0.145],
];
const DOOR_FRONT = [
  [0.98, 0.214, 0.714],
  [0.98, 0.542, 0.973],
  [0.98, 0.564, 1.115],
  [0.9, 0.738, 0.947],
];
const DUCT = [
  [0.97, 0.68, -0.083],
  [0.99, 0.369, -0.345],
  [0.99, 0.339, -0.439],
  [1.0, 0.421, -0.603],
  [0.93, 0.703, -0.312],
  [0.91, 0.737, -0.371],
  [0.88, 0.828, -0.5],
  [0.86, 0.872, -0.693],
  [0.84, 0.874, -0.864],
  [0.8, 0.925, -0.7],
  TIP,
  [0.79, 0.907, -0.389],
  [0.88, 0.795, -0.33],
];
// Top of the rear fender
const QCREST = [
  [0.84, 0.874, -0.864],
  [0.9, 0.905, -1.1],
  [0.905, 0.925, -1.4],
  [0.885, 0.918, -1.72],
  [0.83, 0.885, -2.03],
  [0.72, 0.87, -2.27],
];
const ARCH_R = [
  [1.0, 0.611, -1.739],
  [1.0, 0.725, -1.678],
  [1.0, 0.767, -1.613],
  [1.0, 0.815, -1.483],
  [1.0, 0.819, -1.356],
  [1.0, 0.796, -1.229],
  [1.0, 0.732, -1.104],
  [1.0, 0.638, -1.012],
  [1.0, 0.499, -0.958],
  [1.0, 0.447, -0.959],
];
const ARCH_F = [
  [0.985, 0.542, 1.097],
  [0.99, 0.604, 1.15],
  [1.0, 0.653, 1.21],
  [1.0, 0.697, 1.298],
  [1.0, 0.716, 1.386],
  [1.0, 0.688, 1.502],
  [1.0, 0.633, 1.589],
  [1.0, 0.544, 1.675],
  [1.0, 0.454, 1.723],
  [1.0, 0.351, 1.743],
  [1.0, 0.173, 1.738],
];
const LAMP = [
  [0.895, 0.648, 1.77],
  [0.66, 0.56, 2.05],
  [0.42, 0.403, 2.353],
  [0.44, 0.372, 2.35],
  [0.935, 0.214, 1.975],
  [0.875, 0.44, 2.085],
];
const DRL = {
  up: [
    [0.888, 0.632, 1.81],
    [0.848, 0.44, 2.095],
  ],
  in: [
    [0.848, 0.44, 2.095],
    [0.505, 0.396, 2.29],
  ],
  low: [
    [0.848, 0.44, 2.095],
    [0.905, 0.236, 1.965],
  ],
};
const BLADE = [
  [0.397, 0.388, 2.362],
  [0.44, 0.372, 2.35],
  [0.935, 0.214, 1.975],
  [0.98, 0.219, 1.747],
  [1.0, 0.153, 1.73],
  [0.97, 0.148, 2.05],
];
const LIP = [
  [0, 0.16, 2.5],
  [0.43, 0.14, 2.44],
  [0.53, 0.1, 2.4],
  [0.97, 0.11, 2.05],
  [1.0, 0.118, 1.73],
];
const VENT = [
  [0.98, 0.542, 0.973],
  [0.985, 0.55, 1.09],
  [0.985, 0.35, 1.045],
  [0.98, 0.176, 1.027],
  [0.98, 0.111, 0.7],
  [0.98, 0.214, 0.714],
];
const TAIL = {
  up: [
    [0.95, 0.852, -1.914],
    [0.79, 0.822, -2.19],
  ],
  in: [
    [0.79, 0.822, -2.19],
    [0.34, 0.842, -2.37],
  ],
  low: [
    [0.79, 0.822, -2.19],
    [0.94, 0.764, -2.035],
  ],
};
const BACK = [
  [1.0, 0.611, -1.739],
  [0.95, 0.757, -2.032],
  [0.8, 0.78, -2.27],
  [0.45, 0.751, -2.375],
  [0.55, 0.547, -2.442],
  [0.6, 0.487, -2.455],
  [0.6, 0.249, -2.289],
  [0.8, 0.168, -1.869],
  [0.98, 0.2, -1.8],
];
const WING = [
  [0, 1.105, -2.36],
  [0.36, 1.105, -2.36],
  [0.86, 1.1, -2.183],
  [0.87, 1.05, -1.77],
  [0.38, 1.045, -1.93],
  [0, 1.045, -1.93],
];
const PLATE = [
  [0.86, 1.101, -2.183],
  [0.86, 1.089, -2.057],
  [0.88, 0.994, -1.913],
  [0.88, 1.007, -1.788],
  [0.86, 1.045, -1.761],
];
// Side profile, for the line drawing
const MIRROR = [
  [0.985, 0.832, 0.965],
  [1.02, 0.873, 0.905],
  [1.06, 0.893, 0.756],
  [1.1, 0.876, 0.706],
  [1.125, 0.8, 0.711],
  [1.0, 0.79, 0.905],
];
const MIR_FRONT = [
  [0.915, 0.838, 0.93],
  [0.955, 0.884, 0.9],
  [1.075, 0.886, 0.85],
  [1.128, 0.832, 0.8],
  [1.112, 0.765, 0.78],
  [0.965, 0.782, 0.9],
];
const MIR_TOP = [
  [0.92, 0.86, 0.95],
  [1.03, 0.88, 0.905],
  [1.128, 0.85, 0.81],
  [1.128, 0.85, 0.72],
  [1.03, 0.88, 0.725],
  [0.93, 0.87, 0.8],
];
const NOSE = {
  plate: [
    [-0.18, 0.285, 2.5],
    [0.18, 0.285, 2.5],
    [0.18, 0.175, 2.5],
    [-0.18, 0.175, 2.5],
  ],
  brow: [
    [0, 0.318, 2.49],
    [0.3, 0.322, 2.45],
    [0.4, 0.372, 2.365],
  ],
  intake: [
    [0.36, 0.335, 2.4],
    [0.46, 0.338, 2.345],
    [0.86, 0.195, 2.1],
    [0.6, 0.158, 2.34],
    [0.44, 0.168, 2.42],
  ],
  split: [
    [0, 0.16, 2.5],
    [0.43, 0.14, 2.44],
    [0.53, 0.1, 2.4],
    [0.97, 0.11, 2.05],
    [0.93, 0.15, 2.07],
    [0.55, 0.15, 2.33],
    [0.42, 0.185, 2.4],
    [0, 0.2, 2.46],
  ],
};

// ---------- Faces: m = material, p = outline, door = moves with the door ----------
const rev = (a) => [...a].reverse();
const FACES = [
  { m: 'black', id: 'back', p: BACK },
  { m: 'paint', id: 'qtop', p: [...RAIL, ...rev(QCREST), [0.8, 0.925, -0.7], TIP, [0.6, 1.066, -0.455]] },
  {
    m: 'paint',
    id: 'qside',
    p: [
      ...QCREST,
      [0.79, 0.822, -2.24],
      [0.95, 0.757, -2.032],
      ...ARCH_R,
      [1.0, 0.379, -0.672],
      [1.0, 0.325, -0.487],
      [0.99, 0.339, -0.439],
      [1.0, 0.421, -0.603],
      [0.93, 0.703, -0.312],
      [0.91, 0.737, -0.371],
      [0.88, 0.828, -0.5],
      [0.86, 0.872, -0.693],
    ],
  },
  { m: 'carbon', id: 'cover', p: [SPINE[4], ...RAIL, SPINE[8]], mid: true },
  { m: 'gloss', id: 'roof', p: [SPINE[0], ...ROOF, SPINE[4]], mid: true },
  { m: 'gloss', id: 'hood', p: [N[0], ...rev(HOOD), [0.8, 0.805, 1.265], COWL[1], COWL[0]], mid: true },
  { m: 'glass', id: 'screen', p: [COWL[0], COWL[1], ...PIL, SPINE[0]], mid: true },
  { m: 'black', id: 'bumper', p: [N[0], HOOD[2], BLADE[0], BLADE[5], LIP[3], LIP[2], LIP[1], LIP[0]], mid: true },
  { m: 'paint', id: 'ftop', p: [...HOOD, LAMP[1], LAMP[0], ...rev(CREST.slice(0, 5))] },
  {
    m: 'paint',
    id: 'fside',
    p: [...CREST, LAMP[5], LAMP[4], [0.98, 0.219, 1.747], ...rev(ARCH_F.slice(0, 10)), DOOR_FRONT[2]],
  },
  { m: 'black', id: 'inside', p: [...BELT, ...DOOR_REAR.slice(1), ...DOOR_FRONT.slice(0, 3)], inner: true },
  { m: 'black', id: 'vent', p: VENT },
  { m: 'carbon', id: 'sill', p: [...SILL, [0.98, 0.111, 0.7], [0.98, 0.121, -0.062], [0.98, 0.126, -0.998]] },
  {
    m: 'black',
    id: 'pillar',
    p: [
      ...PIL,
      ...ROOF.slice(1, 3),
      [0.6, 1.066, -0.455],
      TIP,
      [0.79, 0.907, -0.389],
      ...rev(BELT),
      [0.89, 0.772, 1.097],
      [0.86, 0.796, 1.217],
    ],
  },
  {
    m: 'paint',
    id: 'doorUp',
    p: [...BELT, DOOR_REAR[1], CREASE[4], ...rev(CREASE.slice(0, 4)), DOOR_FRONT[2]],
    door: true,
  },
  {
    m: 'paint',
    id: 'doorMid',
    p: [...CREASE, [0.99, 0.369, -0.345], ...LOW, [0.98, 0.3, 0.8], [0.98, 0.542, 0.973]],
    door: true,
  },
  {
    m: 'paint',
    id: 'doorLow',
    p: [
      [0.99, 0.369, -0.345],
      ...LOW,
      [0.98, 0.214, 0.714],
      [1.0, 0.237, 0.248],
      [1.0, 0.268, -0.179],
      [1.0, 0.325, -0.487],
    ],
    door: true,
  },
  { m: 'glass', id: 'window', p: GLASS, door: true },
  { m: 'black', id: 'duct', p: DUCT },
  { m: 'lamp', id: 'lamp', p: LAMP },
  { m: 'paint', id: 'blade', p: BLADE },
];

// ---------- Lines ----------
// k = type (silh = silhouette, cut = panel gap, crease, red = red line, drl/tail = lamps), used for the line drawing
// and to outline the faces
const LINES = [
  { k: 'silh', p: [...N, COWL[0]], mid: true },
  {
    k: 'silh',
    p: [
      COWL[0],
      [0, 0.876, 1.195],
      [0, 0.954, 1.027],
      [0, 1.015, 0.858],
      [0, 1.07, 0.688],
      [0, 1.115, 0.517],
      SPINE[0],
    ],
    mid: true,
  },
  { k: 'silh', p: SPINE, mid: true },
  { k: 'silh', p: [N[0], [0.2, 0.378, 2.43], HOOD[2]] },
  { k: 'cut', p: COWL },
  { k: 'red', p: [HOOD[0], PIL[0], ...PIL.slice(1), ...ROOF.slice(1), ...RAIL.slice(1)] },
  { k: 'red', p: HOOD },
  { k: 'crease', p: CREST },
  { k: 'cut', p: BELT },
  { k: 'cut', p: GLASS, close: true, door: true },
  { k: 'crease', p: CREASE, door: true },
  { k: 'crease', p: LOW, door: true },
  { k: 'cut', p: DOOR_REAR, door: true },
  { k: 'cut', p: [...DOOR_FRONT], door: true },
  { k: 'red', p: SILL },
  { k: 'crease', p: QCREST },
  { k: 'silh', p: ARCH_R },
  { k: 'silh', p: ARCH_F },
  { k: 'cut', p: DUCT.slice(0, 6), close: true },
  { k: 'cut', p: [TIP, [0.79, 0.907, -0.389], [0.8, 0.889, -0.283]] },
  { k: 'cut', p: [[0.6, 1.066, -0.455], TIP] },
  { k: 'cut', p: LAMP, close: true },
  { k: 'drl', p: [...DRL.up, ...DRL.low.slice(1)] },
  { k: 'drl', p: DRL.in },
  { k: 'red', p: [BLADE[0], BLADE[5], BLADE[4]] },
  { k: 'silh', p: LIP },
  { k: 'cut', p: VENT, close: true },
  {
    k: 'silh',
    p: [
      [1.0, 0.118, 1.73],
      [0.98, 0.173, 1.738],
    ],
  },
  {
    k: 'silh',
    p: [
      [0.98, 0.126, -0.998],
      [0.98, 0.121, -0.062],
      [0.98, 0.111, 0.7],
      [0.98, 0.176, 1.027],
    ],
  },
  {
    k: 'red',
    p: [
      [0.95, 0.757, -2.032],
      [1.0, 0.611, -1.739],
    ],
  },
  { k: 'silh', p: BACK },
  {
    k: 'silh',
    p: [
      [0.6, 0.894, -2.3],
      [0.72, 0.87, -2.27],
      [0.8, 0.78, -2.27],
    ],
  },
  { k: 'tail', p: [...TAIL.up, ...TAIL.low.slice(1)] },
  { k: 'tail', p: TAIL.in },
  { k: 'silh', p: MIRROR, close: true },
  {
    k: 'silh',
    p: [
      [0.98, 0.79, 0.93],
      [0.93, 0.735, 0.9],
    ],
  },
  { k: 'silh', p: WING, close: true, wing: true },
  { k: 'silh', p: PLATE, close: true, wing: true },
  {
    k: 'cut',
    p: [
      [0.45, 1.06, -2.25],
      [0.45, 0.898, -2.247],
    ],
    wing: true,
  },
];

// ---------- Projection ----------
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = (a) => {
  const l = Math.hypot(...a) || 1;
  return [a[0] / l, a[1] / l, a[2] / l];
};
// Perspective: camera at eye, looking toward the point at; scale = px covered by 1 m at a distance of 1 m; cx, cy =
// where that point lands on the canvas
export function perspective(eye, at, scale, cx, cy, roll = 0) {
  const f = unit(sub(at, eye));
  const r0 = unit(cross(f, [0, 1, 0]));
  const u0 = cross(r0, f);
  const c = Math.cos(roll);
  const s = Math.sin(roll);
  const r = r0.map((v, i) => c * v + s * u0[i]);
  const u = r0.map((v, i) => -s * v + c * u0[i]);
  return {
    to: (p) => {
      const d = sub(p, eye);
      const z = Math.max(0.05, dot(d, f));
      return [cx + (scale * dot(d, r)) / z, cy - (scale * dot(d, u)) / z];
    },
    see: (p, n) => dot(sub(p, eye), n) < 0,
    depth: (p) => dot(sub(p, eye), f),
    px: (p) => scale / Math.max(0.05, dot(sub(p, eye), f)),
    k: scale,
    cx,
    cy,
  };
}
// Top view: front of the car up; cx, cy = canvas position of the car's origin, k = px per m. The left of the image is
// the left of the car.
export const topView = (cx, cy, k) => ({
  to: (p) => [cx - p[0] * k, cy - p[2] * k],
  see: (p, n) => n[1] > 0.02,
  depth: (p) => 10 - p[1],
  px: () => k,
  top: true,
  k,
  cx,
  cy,
});
// Side view: the car's left side, front pointing left
export const sideView = (cx, cy, k) => ({
  to: (p) => [cx - p[2] * k, cy - p[1] * k],
  see: (p, n) => n[0] > 0.02,
  depth: (p) => 10 - p[0],
  px: () => k,
  side: true,
  k,
  cx,
  cy,
});

// Door: rotates about the slanted axis as in car.js (Rodrigues' formula), a = opening 0–1
const swing = (p, a) => {
  if (!a) return p;
  const [px, py, pz] = CAR.door.pivot.L;
  const [ax, ay, az] = CAR.door.axis;
  const x = p[0] - px;
  const y = p[1] - py;
  const z = p[2] - pz;
  const t = CAR.door.angle * a;
  const c = Math.cos(t);
  const s = Math.sin(t);
  const d = (ax * x + ay * y + az * z) * (1 - c);
  return [
    px + x * c + (ay * z - az * y) * s + ax * d,
    py + y * c + (az * x - ax * z) * s + ay * d,
    pz + z * c + (ax * y - ay * x) * s + az * d,
  ];
};
const flip = (p) => [-p[0], p[1], p[2]];

// ---------- Shading ----------
const hex = (c) => {
  const n = parseInt(c.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};
const rgb = (c, a = 1) => `rgba(${c.map((v) => Math.max(0, Math.min(255, v | 0))).join(',')},${a})`;
const mul = (c, k, add = 0) => c.map((v) => v * k + add);
const newell = (p) => {
  const n = [0, 0, 0];
  for (let i = 0, j = p.length - 1; i < p.length; j = i++) {
    const a = p[j];
    const b = p[i];
    n[0] += (a[1] - b[1]) * (a[2] + b[2]);
    n[1] += (a[2] - b[2]) * (a[0] + b[0]);
    n[2] += (a[0] - b[0]) * (a[1] + b[1]);
  }
  return unit(n);
};
const mean = (p) => {
  const c = [0, 0, 0];
  for (const q of p) for (let i = 0; i < 3; i++) c[i] += q[i] / p.length;
  return c;
};
const SUN = unit([0.35, 0.85, 0.4]);
const trace = (g, pts, close) => {
  g.beginPath();
  pts.forEach((q, i) => (i ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1])));
  if (close) g.closePath();
};
// A slight diagonal gradient across the bounding box keeps the faces from looking like paper cutouts
const along = (g, pts, stops, lean = 0.25) => {
  let x0 = 1e9;
  let y0 = 1e9;
  let x1 = -1e9;
  let y1 = -1e9;
  for (const [x, y] of pts) {
    x0 = Math.min(x0, x);
    y0 = Math.min(y0, y);
    x1 = Math.max(x1, x);
    y1 = Math.max(y1, y);
  }
  const gr = g.createLinearGradient(x0, y0, x0 + (x1 - x0) * lean, y1);
  stops.forEach((c, i) => gr.addColorStop(i / (stops.length - 1), c));
  return gr;
};
const RAMP = {
  gloss: ['#525b62', '#23282d', '#0d1012', '#262c31'],
  glass: ['#6d8793', '#202b32', '#0b0f12', '#1d282e'],
  carbon: ['#363c41', '#181c1f', '#0c0e10'],
  lamp: ['#262e33', '#090c0e'],
  black: ['#1f2327', '#0b0d0f'],
  trim: ['#23272b', '#121518', '#0c0e10'],
  alarm: ['#ff7a6b', '#ea2a20', '#b0140e'],
};

// Draws the whole car. o = { paint:'#rrggbb', doorL, doorR: 0..1, wing: 0..1, steer: -1..1, lights: 'off'|'drl'|'low',
// turnL, turnR: turn signal lit at this moment, warn: paint open doors red }
//    Without part the whole car is drawn; 'back' | 'far' | 'body' | 'near' | 'over' draws only that layer, and stacking
//    the layers in this order gives the whole car (used by carPainter)
export function drawCar(g, v, o = {}, part = null) {
  const has = (p) => !part || part === p;
  const paint = hex(o.paint ?? '#8ea3ad');
  const lum = (paint[0] * 0.3 + paint[1] * 0.59 + paint[2] * 0.11) / 255;
  const lift = lum < 0.12 ? 26 : lum < 0.3 ? 12 : 0;
  const RED = '#d3202b';
  const amt = { 1: o.doorL ?? 0, [-1]: o.doorR ?? 0 };
  const wy = (o.wing ?? 0) * 0.07;
  // near = the side closer to the camera
  const near = v.to([1, 0.5, 0])[1] >= v.to([-1, 0.5, 0])[1] ? 1 : -1;
  const both = v.top ? [1, -1] : [-near, near];
  const shown = (s) => v.top || s === near;
  const mir = (p, s) => (s < 0 ? p.map(flip) : p);
  const lift3 = (p) => p.map((q) => [q[0], q[1] + wy, q[2]]);
  const door3 = (p, s) =>
    mir(
      p.map((q) => swing(q, amt[s])),
      s,
    );
  const px = (p) => v.px(p);
  const poly = (p3, w, col, close) => {
    trace(g, p3.map(v.to), close);
    g.lineWidth = w;
    g.strokeStyle = col;
    g.stroke();
  };
  const paintRamp = (n) => {
    const up = Math.max(0, n[1]);
    const a = 0.5 + Math.max(0, dot(n, SUN)) * 0.72;
    const w = 30 * up * up + lift;
    return [rgb(mul(paint, a * 1.16, w + 10)), rgb(mul(paint, a, w * 0.6)), rgb(mul(paint, a * 0.72))];
  };
  const rim = v.top ? 'rgba(170,200,210,.30)' : 'rgba(0,0,0,.5)';
  const solid = (p3, ramp, line = rim, lean) => {
    const p2 = p3.map(v.to);
    trace(g, p2, true);
    g.fillStyle = along(g, p2, ramp, lean);
    g.fill();
    if (line) {
      g.strokeStyle = line;
      g.lineWidth = 1;
      g.stroke();
    }
  };
  const facing = (p3, mid) => {
    const c = mean(p3);
    let n = newell(p3);
    if (dot(n, mid ? [0, 1, c[2] > 1.5 ? 0.6 : 0] : [Math.sign(c[0]) || 1, 0.35, 0]) < 0) n = n.map((x) => -x);
    return [n, v.see(c, n)];
  };
  const face = (e, s) => {
    const p3 = e.door ? door3(e.p, s) : mir(e.p, s);
    const [n, seen] = facing(p3);
    if (seen || (e.door && amt[s] > 0.15))
      solid(
        p3,
        e.door && o.warn && amt[s] > 0.02 && e.m === 'paint'
          ? RAMP.alarm
          : e.door && s !== near && !v.top
            ? RAMP.trim
            : e.m === 'paint'
              ? paintRamp(n)
              : RAMP[e.m],
      );
  };
  const whole = (e) => solid([...e.p, ...rev(e.p).map(flip)], e.m === 'paint' ? paintRamp([0, 1, 0]) : RAMP[e.m]);

  // Wheels: the top view shows only a sliver of tire; the other views draw the tire, rim, spokes and caliper
  const wheel = (key) => {
    const w = CAR.wheels[key];
    const s = Math.sign(w.x);
    const front = key[0] === 'F';
    const a = front ? (o.steer ?? 0) * 0.52 : 0;
    const X = w.w * 0.36;
    const at = (dx, y, dz) =>
      v.to([w.x + dx * Math.cos(a) + dz * Math.sin(a), y, w.z - dx * Math.sin(a) + dz * Math.cos(a)]);
    if (v.top) {
      const h = w.w / 2 + 0.012;
      const r = w.r * 0.97;
      trace(
        g,
        [
          [h, r],
          [h, -r],
          [-h, -r],
          [-h, r],
        ].map(([x, z]) => at(x, 0, z)),
        true,
      );
      g.fillStyle = '#1d2125';
      g.fill();
      g.strokeStyle = 'rgba(165,185,195,.6)';
      g.lineWidth = 1;
      g.stroke();
      return;
    }
    if (!v.see([w.x + s * X, w.r, w.z], [s, 0, 0])) return;
    const on = (r, t) => at(s * X, w.r + Math.sin(t) * r, Math.cos(t) * r);
    const disc = (r, c, line) => {
      const q = [];
      for (let i = 0; i < 48; i++) q.push(on(r, (i / 48) * Math.PI * 2));
      trace(g, q, true);
      g.fillStyle = c;
      g.fill();
      if (line) {
        g.strokeStyle = line;
        g.lineWidth = 1;
        g.stroke();
      }
    };
    const k = px([w.x, w.r, w.z]);
    disc(w.r * 1.13, '#050607');
    disc(w.r, '#15181b', 'rgba(120,135,145,.35)');
    disc(w.r * 0.81, '#23272b', 'rgba(170,185,195,.55)');
    g.strokeStyle = '#a51d20';
    g.lineWidth = Math.max(2, k * 0.055);
    g.beginPath();
    for (let i = 0; i <= 8; i++) {
      const q = on(w.r * 0.56, (front ? 2.5 : -0.45) + i * 0.11);
      i ? g.lineTo(...q) : g.moveTo(...q);
    }
    g.stroke();
    g.strokeStyle = 'rgba(128,142,150,.95)';
    g.lineWidth = Math.max(1, k * 0.013);
    g.beginPath();
    for (let i = 0; i < 10; i++) {
      const t = (i / 10) * Math.PI * 2 + 0.15;
      const m = on(w.r * 0.46, t);
      g.moveTo(...on(w.r * 0.14, t));
      g.lineTo(...m);
      g.lineTo(...on(w.r * 0.8, t - 0.13));
      g.moveTo(...m);
      g.lineTo(...on(w.r * 0.8, t + 0.13));
    }
    g.stroke();
    disc(w.r * 0.13, '#c01c22');
    disc(w.r * 0.07, '#0b0c0d');
  };
  const wing = () => {
    if (!v.top)
      for (const s of [1, -1])
        poly(
          [
            [0.45 * s, 0.9, -2.25],
            [0.45 * s, 1.07 + wy, -2.18],
          ],
          Math.max(2, px([0.45, 1, -2.2]) * 0.035),
          '#1b1e21',
        );
    const p = lift3(WING);
    solid([...p, ...rev(p).map(flip)], ['#4a535a', '#1a1e21', '#30373c'], 'rgba(190,210,220,.55)');
    if (!v.top) for (const s of both) solid(mir(lift3(PLATE), s), ['#343b40', '#0e1012'], 'rgba(170,190,200,.4)');
    poly([flip(p[2]), flip(p[1]), p[1], p[2]], v.top ? 1.6 : 1.2, RED);
  };
  const mirror = (s) => {
    const p = v.top ? MIR_TOP : v.side ? MIRROR : MIR_FRONT;
    poly(
      mir(
        [
          [0.9, 0.75, 0.93],
          [0.98, 0.8, 0.9],
        ],
        s,
      ),
      Math.max(2, px([1, 0.8, 0.9]) * 0.03),
      '#14181a',
    );
    solid(mir(p, s), ['#59646c', '#14181b'], v.top ? 'rgba(190,210,220,.6)' : RED);
    if (!v.top && !v.side) poly(mir([p[3], p[4], p[5]], s), 1.4, RED);
  };
  const glow = (p3, c, w) => {
    for (const [k, a] of [
      [4.6, 0.1],
      [2.6, 0.22],
      [1, 1],
    ])
      poly(p3, w * k, rgb(c, a));
  };
  const lamps = (s) => {
    const k = px([0.85 * s, 0.45, 2.1]);
    const on = o.lights !== 'off';
    const turn = s > 0 ? o.turnL : o.turnR;
    const y = [...DRL.up, ...DRL.low.slice(1)];
    const tail = [...TAIL.up, ...TAIL.low.slice(1)];
    const amber = [255, 165, 30];
    if (shown(s) || v.see([0.7 * s, 0.45, 2.15], unit([0.5 * s, 0.3, 0.8]))) {
      if (!v.top)
        poly(
          mir(
            [
              [0.8, 0.5, 2.03],
              [0.62, 0.455, 2.2],
              [0.5, 0.425, 2.28],
            ],
            s,
          ),
          1,
          'rgba(140,160,172,.55)',
        );
      if (on || turn)
        for (const q of [y, DRL.in])
          glow(mir(q, s), turn ? amber : [235, 246, 255], Math.max(1.5, k * (v.top ? 0.017 : 0.021)));
      else for (const q of [y, DRL.in]) poly(mir(q, s), 1.3, 'rgba(160,178,190,.65)');
      if (o.lights === 'low') {
        const [x, yy] = v.to([0.74 * s, 0.48, 2.07]);
        const r = Math.max(9, k * 0.15);
        const gr = g.createRadialGradient(x, yy, 0, x, yy, r);
        gr.addColorStop(0, 'rgba(255,252,240,1)');
        gr.addColorStop(0.28, 'rgba(255,248,225,.55)');
        gr.addColorStop(1, 'rgba(255,248,225,0)');
        g.fillStyle = gr;
        g.beginPath();
        g.arc(x, yy, r, 0, 7);
        g.fill();
      }
    }
    if (v.top || v.side)
      for (const q of [tail, TAIL.in])
        if (on || turn) glow(mir(q, s), turn && q === tail ? amber : [255, 44, 30], Math.max(1.7, k * 0.02));
        else poly(mir(q, s), 1.4, 'rgba(140,36,32,.85)');
  };

  g.save();
  g.lineJoin = 'round';
  g.lineCap = 'round';
  // 1 Distant objects first
  if (v.top) {
    if (has('body')) for (const k of Object.keys(CAR.wheels)) wheel(k);
  } else {
    if (has('back')) {
      wing();
      mirror(-near);
    }
    if (has('far') && amt[-near] > 0.15) for (const e of FACES) if (e.door) face(e, -near);
  }
  const soft = `rgba(255,255,255,${lum < 0.3 ? 0.22 : 0.34})`;
  const trimLine = (e, s) => {
    const p3 = e.door ? door3(e.p, s) : mir(e.p, s);
    const red = e.k === 'red';
    poly(p3, red ? Math.max(1.2, px(mean(p3)) * 0.011) : 1, red ? RED : soft);
  };
  if (has('body')) {
    // 2 Body
    for (const e of FACES)
      if (!e.door && !e.inner) {
        if (e.mid) whole(e);
        else for (const s of both) face(e, s);
      }
    // 3 Front details: license plate, intakes, front splitter; louvers and V12 on the engine cover
    if (!v.side) {
      if (!v.top) {
        for (const s of both) solid(mir(NOSE.intake, s), ['#020303', '#15181b'], 'rgba(120,135,145,.35)');
        solid([...NOSE.split, ...rev(NOSE.split).map(flip)], ['#3a4147', '#15181b'], 'rgba(150,168,178,.4)', 1);
        poly([...rev(NOSE.brow), ...NOSE.brow.map(flip)], 1.2, 'rgba(150,170,180,.55)');
        solid(NOSE.plate, ['#2a2f33', '#15181a'], 'rgba(200,215,222,.7)');
        poly(
          [
            [-0.13, 0.23, 2.5],
            [0.13, 0.23, 2.5],
          ],
          Math.max(1, px([0, 0.23, 2.5]) * 0.022),
          'rgba(225,235,240,.8)',
        );
      }
      for (const s of [1, -1])
        poly(
          [
            [0.35 * s, 0.78, 1.4],
            [0.44 * s, 0.69, 1.8],
            [0.4 * s, 0.55, 2.12],
          ],
          1,
          'rgba(150,175,188,.32)',
        );
      const y = (z) => 1.132 - (-0.8 - z) * 0.13;
      const fine = Math.max(1, px([0, 1, -1.2]) * 0.012);
      for (const s of [1, -1]) {
        for (let i = 0; i < 4; i++) {
          const z = -0.98 - i * 0.17;
          poly(
            [
              [0.31 * s, y(z), z],
              [0.52 * s, y(z) - 0.02, z - 0.05],
            ],
            fine,
            'rgba(150,170,180,.55)',
          );
        }
        poly(
          [
            [0.1 * s, 1.08, -1.0],
            [0.1 * s, 1.02, -1.55],
          ],
          fine * 3.4,
          'rgba(168,40,36,.9)',
        );
      }
      poly(
        [
          [0.25, 1.1, -0.9],
          [0.25, 1.03, -1.62],
          [0.12, 1.01, -1.75],
          [-0.12, 1.01, -1.75],
          [-0.25, 1.03, -1.62],
          [-0.25, 1.1, -0.9],
        ],
        1,
        'rgba(150,170,180,.45)',
        true,
      );
    }
    // 4 Open doors: show the black door opening and the seat; the opening is outlined in red when a warning is due
    for (const s of both)
      if (amt[s] > 0.02 && shown(s)) {
        const hole = mir(FACES.find((x) => x.inner).p, s);
        solid(hole, o.warn ? ['#5a0f0c', '#2a0605'] : ['#0b0d0f', '#050607'], null);
        g.save();
        trace(g, hole.map(v.to), true);
        g.clip();
        solid(
          mir(
            [
              [0.55, 0.34, 0.38],
              [0.24, 0.34, 0.38],
              [0.24, 0.62, -0.2],
              [0.55, 0.62, -0.2],
            ],
            s,
          ),
          ['#262b2f', '#15181a'],
          '#b3242a',
        );
        g.restore();
        if (o.warn) poly(hole, v.top ? 2.4 : 2, 'rgba(255,72,56,.95)', true);
      }
    if (!v.top) for (const k of near > 0 ? ['RL', 'FL'] : ['RR', 'FR']) wheel(k);
    // 5 Creases, red trim lines
    for (const s of both)
      for (const e of LINES)
        if (
          !e.wing &&
          !e.door &&
          !e.mid &&
          (e.k === 'red' || e.k === 'crease') &&
          (shown(s) || e.p === HOOD) &&
          !(v.top && mean(e.p)[1] < 0.5)
        )
          trimLine(e, s);
  }
  // 6 Doors (raised highest when open, so drawn late), then their creases
  if (has('near'))
    for (const s of both)
      if (shown(s)) {
        for (const e of FACES) if (e.door) face(e, s);
        for (const e of LINES) if (e.door && e.k === 'crease' && !(o.warn && amt[s] > 0.02)) trimLine(e, s);
        if (v.top && amt[s] > 0.02)
          poly(
            door3([...BELT, ...DOOR_REAR.slice(1), ...DOOR_FRONT.slice(0, 3)], s),
            1.4,
            o.warn ? '#ff8a7c' : 'rgba(210,230,238,.7)',
            true,
          );
      }
  // 7 Lamps, the near side mirror and, in the top view, the rear wing on top
  if (has('over')) {
    for (const s of both) lamps(s);
    if (v.top) {
      mirror(1);
      mirror(-1);
      wing();
    } else mirror(near);
  }
  g.restore();
}

// Redraws only the door while it moves: the body and the lamps are cached as one image each, and once the door stops
// the whole car is drawn as usual. w, h = canvas size; base = the view with the doors closed (the camera pulls back as
// a door lifts, and the images are scaled to match).
export function carPainter(w, h) {
  const make = () => {
    const c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    return c.getContext('2d');
  };
  let body = null;
  let over = null;
  let key = null;
  return (g, v, o, base = v) => {
    const rest = (a) => !a || a >= 1;
    if (rest(o.doorL) && rest(o.doorR)) return drawCar(g, v, o);
    const k = [
      o.paint,
      o.wing,
      o.steer,
      o.lights,
      o.turnL,
      o.turnR,
      o.warn,
      o.doorL > 0.02,
      o.doorR > 0.02,
      base.k,
      base.cx,
      base.cy,
    ].join();
    if (k !== key) {
      key = k;
      body ??= make();
      over ??= make();
      for (const [q, p] of [
        [body, 'body'],
        [over, 'over'],
      ]) {
        q.clearRect(0, 0, w, h);
        drawCar(q, base, o, p);
      }
    }
    const f = v.k / base.k;
    const put = (q) => g.drawImage(q.canvas, v.cx - base.cx * f, v.cy - base.cy * f, w * f, h * f);
    if (!v.top) {
      drawCar(g, v, o, 'back');
      drawCar(g, v, o, 'far');
    }
    put(body);
    drawCar(g, v, o, 'near');
    put(over);
  };
}

// Line drawing. prog 0..1 = how far it has been drawn; the strokes appear one by one from the front of the car to the
// rear. tip(x, y) is called at the tip of the stroke being drawn.
export function drawLines(
  g,
  v,
  {
    prog = 1,
    doorL = 0,
    doorR = 0,
    wing = 0,
    color = 'rgba(200,240,240,.9)',
    red = '#ff4a3f',
    light = '#ffffff',
    width = 2,
    sides = [1],
    tip = null,
  } = {},
) {
  const all = [];
  for (const s of sides)
    for (const e of LINES) {
      if (e.mid && s < 0) continue;
      let p = e.p;
      const a = s > 0 ? doorL : doorR;
      if (e.door && a) p = p.map((q) => swing(q, a));
      if (e.wing && wing) p = p.map((q) => [q[0], q[1] + wing * 0.07, q[2]]);
      if (s < 0) p = p.map(flip);
      const p2 = p.map(v.to);
      if (e.close) p2.push(p2[0]);
      let len = 0;
      for (let i = 1; i < p2.length; i++) len += Math.hypot(p2[i][0] - p2[i - 1][0], p2[i][1] - p2[i - 1][1]);
      if (len < 2) continue;
      const z = Math.max(...p.map((q) => q[2]));
      all.push({ e, p2, len, z });
    }
  for (const w of Object.values(CAR.wheels)) {
    const s = Math.sign(w.x);
    if (!sides.includes(s)) continue;
    for (const r of [1, 0.82, 0.13]) {
      const p2 = [];
      for (let i = 0; i <= 44; i++) {
        const t = (i / 44) * Math.PI * 2;
        p2.push(v.to([w.x + s * w.w * 0.36, w.r + Math.sin(t) * w.r * r, w.z + Math.cos(t) * w.r * r]));
      }
      all.push({
        e: { k: r === 0.13 ? 'red' : 'silh' },
        p2,
        len: 6.3 * w.r * r * v.px([w.x, w.r, w.z]),
        z: w.z + w.r * r,
      });
    }
  }
  g.save();
  g.lineJoin = 'round';
  g.lineCap = 'round';
  for (const { e, p2, len, z } of all) {
    const t0 = ((2.5 - z) / 5) * 0.62;
    const k = Math.max(0, Math.min(1, (prog - t0) / 0.38));
    if (k <= 0) continue;
    g.strokeStyle = e.k === 'red' || e.k === 'tail' ? red : e.k === 'drl' ? light : color;
    g.lineWidth =
      e.k === 'drl' || e.k === 'tail' ? width * 1.9 : e.k === 'crease' || e.k === 'cut' ? width * 0.7 : width;
    g.globalAlpha = e.k === 'crease' ? 0.55 : e.k === 'cut' ? 0.75 : 1;
    g.setLineDash(k < 1 ? [len * k, len * 2] : []);
    g.beginPath();
    p2.forEach((q, i) => (i ? g.lineTo(...q) : g.moveTo(...q)));
    g.stroke();
    if (tip && k < 1) {
      let d = len * k;
      for (let i = 1; i < p2.length; i++) {
        const l = Math.hypot(p2[i][0] - p2[i - 1][0], p2[i][1] - p2[i - 1][1]);
        if (d <= l) {
          const f = d / (l || 1);
          tip(p2[i - 1][0] + (p2[i][0] - p2[i - 1][0]) * f, p2[i - 1][1] + (p2[i][1] - p2[i - 1][1]) * f);
          break;
        }
        d -= l;
      }
    }
  }
  g.restore();
}

// Outline of a closed door in a given view (for highlights)
export const doorOutline = (v, side, a = 0) =>
  [...BELT, ...DOOR_REAR.slice(1), ...DOOR_FRONT.slice(0, 3)].map((q) => {
    const p = swing(q, a);
    return v.to(side === 'L' ? p : flip(p));
  });
