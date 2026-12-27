// Drawing tools shared by the three screens: colors, text, a custom geometric font, hexagon texture, cut corners,
// icons. Everything is drawn on canvas, without any image files.
import { DRIVE_MODES } from '../../config.js';

export const C = {
  bg: '#020407',
  panel: '#0a1014',
  ink: '#f3f8f9',
  sub: '#b4c1c7',
  dim: '#66757d',
  line: 'rgba(206,226,232,.62)',
  hair: 'rgba(206,226,232,.24)',
  teal: '#25cdbd',
  tealDeep: '#0c5f5b',
  red: '#ff4135',
  amber: '#ffae1f',
  green: '#42e67c',
};
// Main color and texture color of each drive mode. Strada uses teal, as in the official press photos.
const THEME = {
  citta: { main: '#39c2ff', tex: [22, 118, 186] },
  strada: { main: '#2fd8c0', tex: [20, 148, 140] },
  sport: { main: '#ffb020', tex: [176, 98, 10] },
  corsa: { main: '#ff4538', tex: [178, 26, 20] },
};
export const rgbOf = (h) => {
  const n = parseInt(h.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};
export const rgba = (c, a = 1) => {
  const [r, g, b] = typeof c === 'string' ? rgbOf(c) : c;
  return `rgba(${r | 0},${g | 0},${b | 0},${a})`;
};
export const mix = (a, b, k) => {
  const A = rgbOf(a);
  const B = rgbOf(b);
  return A.map((v, i) => v + (B[i] - v) * k);
};
export const themeOf = (id) =>
  THEME[id] ??
  (() => {
    const c = DRIVE_MODES.find((m) => m.id === id)?.color ?? C.teal;
    return { main: c, tex: rgbOf(c).map((v) => v * 0.6) };
  })();
export const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
export const ease = (k) => {
  k = clamp(k);
  return k * k * (3 - 2 * k);
};
export const out = (k) => 1 - (1 - clamp(k)) ** 3;
export const seg = (t, a, b) => clamp((t - a) / (b - a)); // Progress of t through a..b

// ---------- Text ----------
const FAMILY = '"Barlow Semi Condensed", Bahnschrift, "Segoe UI", "Helvetica Neue", Arial, sans-serif';
// Canvas text does not wait for web fonts, so they are loaded before the first drawing. If that fails or takes longer
// than 3 s, the screens use the next font in the list.
export const loadFonts = () =>
  Promise.race([
    Promise.all([500, 600].map((weight) => document.fonts.load(`${weight} 30px ${FAMILY}`))),
    new Promise((done) => setTimeout(done, 3000)),
  ]).catch(() => {});

function setFont(g, size, weight, gap) {
  g.font = `${weight} ${size}px ${FAMILY}`;
  if ('letterSpacing' in g) g.letterSpacing = gap + 'px';
}
export function textWidth(g, str, { size = 30, weight = 600, gap = 0 } = {}) {
  setFont(g, size, weight, gap);
  return g.measureText(str).width;
}
// x, y = baseline position; max = maximum width in px. Text that is too long gets smaller first, down to 80%, and is
// squeezed only if that is not enough.
export function text(g, str, x, y, { size = 30, weight = 600, color = C.ink, align = 'left', max, gap = 0 } = {}) {
  const width = max ? textWidth(g, str, { size, weight, gap }) : 0;
  setFont(g, width > max ? Math.max(size * 0.8, (size * max) / width) : size, weight, gap);
  g.textAlign = align;
  g.textBaseline = 'alphabetic';
  g.fillStyle = color;
  max ? g.fillText(str, x, y, max) : g.fillText(str, x, y);
}

// ---------- Custom geometric font ----------
// Straight strokes + cut corners; all digits have the same width, so changing numbers do not shake sideways
// Each character is a few polylines, with coordinates in a 0..W × 0..1 box (y down)
const c = 0.13;
const box = [
  [c, 0],
  [0.6 - c, 0],
  [0.6, c],
  [0.6, 1 - c],
  [0.6 - c, 1],
  [c, 1],
  [0, 1 - c],
  [0, c],
  [c, 0],
  [0.3, 0],
];
const GLYPH = {
  0: [0.6, box],
  1: [
    0.6,
    [
      [0.12, 0.17],
      [0.35, 0],
      [0.35, 1],
    ],
  ],
  2: [
    0.6,
    [
      [0.02, 0],
      [0.47, 0],
      [0.6, c],
      [0.6, 0.37],
      [0.47, 0.5],
      [0.13, 0.5],
      [0, 0.63],
      [0, 1],
      [0.6, 1],
    ],
  ],
  3: [
    0.6,
    [
      [0.02, 0],
      [0.47, 0],
      [0.6, c],
      [0.6, 0.39],
      [0.49, 0.5],
      [0.6, 0.61],
      [0.6, 0.87],
      [0.47, 1],
      [0.02, 1],
    ],
    [
      [0.16, 0.5],
      [0.5, 0.5],
    ],
  ],
  4: [
    0.6,
    [
      [0.36, 0],
      [0, 0.52],
      [0, 0.67],
      [0.6, 0.67],
    ],
    [
      [0.45, 0.36],
      [0.45, 1],
    ],
  ],
  5: [
    0.6,
    [
      [0.57, 0],
      [0, 0],
      [0, 0.45],
      [0.47, 0.45],
      [0.6, 0.58],
      [0.6, 0.87],
      [0.47, 1],
      [0.02, 1],
    ],
  ],
  6: [
    0.6,
    [
      [0.55, 0],
      [0.13, 0],
      [0, 0.13],
      [0, 0.87],
      [0.13, 1],
      [0.47, 1],
      [0.6, 0.87],
      [0.6, 0.58],
      [0.47, 0.45],
      [0, 0.45],
    ],
  ],
  7: [
    0.6,
    [
      [0, 0],
      [0.6, 0],
      [0.6, 0.16],
      [0.24, 1],
    ],
  ],
  8: [
    0.6,
    [
      [0.3, 0],
      [0.13, 0],
      [0, 0.13],
      [0, 0.39],
      [0.11, 0.5],
      [0, 0.61],
      [0, 0.87],
      [0.13, 1],
      [0.47, 1],
      [0.6, 0.87],
      [0.6, 0.61],
      [0.49, 0.5],
      [0.6, 0.39],
      [0.6, 0.13],
      [0.47, 0],
      [0.3, 0],
    ],
    [
      [0.1, 0.5],
      [0.5, 0.5],
    ],
  ],
  9: [
    0.6,
    [
      [0.05, 1],
      [0.47, 1],
      [0.6, 0.87],
      [0.6, 0.13],
      [0.47, 0],
      [0.13, 0],
      [0, 0.13],
      [0, 0.42],
      [0.13, 0.55],
      [0.6, 0.55],
    ],
  ],
  A: [
    0.6,
    [
      [0, 1],
      [0, 0.2],
      [0.16, 0],
      [0.44, 0],
      [0.6, 0.2],
      [0.6, 1],
    ],
    [
      [0, 0.62],
      [0.6, 0.62],
    ],
  ],
  B: [
    0.6,
    [
      [0, 0.5],
      [0.48, 0.5],
      [0.58, 0.4],
      [0.58, 0.1],
      [0.48, 0],
      [0, 0],
      [0, 1],
      [0.48, 1],
      [0.6, 0.88],
      [0.6, 0.62],
      [0.48, 0.5],
    ],
  ],
  C: [
    0.56,
    [
      [0.56, 0],
      [0.13, 0],
      [0, 0.13],
      [0, 0.87],
      [0.13, 1],
      [0.56, 1],
    ],
  ],
  D: [
    0.6,
    [
      [0.2, 0],
      [0, 0],
      [0, 1],
      [0.43, 1],
      [0.6, 0.83],
      [0.6, 0.17],
      [0.43, 0],
      [0.2, 0],
    ],
  ],
  E: [
    0.52,
    [
      [0.52, 0],
      [0, 0],
      [0, 1],
      [0.52, 1],
    ],
    [
      [0, 0.5],
      [0.46, 0.5],
    ],
  ],
  F: [
    0.52,
    [
      [0.52, 0],
      [0, 0],
      [0, 1],
    ],
    [
      [0, 0.52],
      [0.44, 0.52],
    ],
  ],
  G: [
    0.6,
    [
      [0.58, 0],
      [0.13, 0],
      [0, 0.13],
      [0, 0.87],
      [0.13, 1],
      [0.6, 1],
      [0.6, 0.53],
      [0.33, 0.53],
    ],
  ],
  H: [
    0.6,
    [
      [0, 0],
      [0, 1],
    ],
    [
      [0.6, 0],
      [0.6, 1],
    ],
    [
      [0, 0.5],
      [0.6, 0.5],
    ],
  ],
  I: [
    0,
    [
      [0, 0],
      [0, 1],
    ],
  ],
  K: [
    0.58,
    [
      [0, 0],
      [0, 1],
    ],
    [
      [0.55, 0],
      [0.14, 0.5],
      [0.58, 1],
    ],
    [
      [0, 0.5],
      [0.14, 0.5],
    ],
  ],
  L: [
    0.5,
    [
      [0, 0],
      [0, 1],
      [0.5, 1],
    ],
  ],
  M: [
    0.74,
    [
      [0, 1],
      [0, 0],
      [0.37, 0.5],
      [0.74, 0],
      [0.74, 1],
    ],
  ],
  N: [
    0.6,
    [
      [0, 1],
      [0, 0],
      [0.6, 1],
      [0.6, 0],
    ],
  ],
  O: [0.6, box],
  P: [
    0.58,
    [
      [0, 1],
      [0, 0],
      [0.44, 0],
      [0.58, 0.14],
      [0.58, 0.42],
      [0.44, 0.56],
      [0, 0.56],
    ],
  ],
  R: [
    0.6,
    [
      [0, 1],
      [0, 0],
      [0.46, 0],
      [0.6, 0.14],
      [0.6, 0.41],
      [0.46, 0.55],
      [0, 0.55],
    ],
    [
      [0.28, 0.55],
      [0.6, 1],
    ],
  ],
  S: [
    0.58,
    [
      [0.56, 0],
      [0.13, 0],
      [0, 0.13],
      [0, 0.37],
      [0.13, 0.5],
      [0.45, 0.5],
      [0.58, 0.63],
      [0.58, 0.87],
      [0.45, 1],
      [0.02, 1],
    ],
  ],
  T: [
    0.58,
    [
      [0, 0],
      [0.58, 0],
    ],
    [
      [0.29, 0],
      [0.29, 1],
    ],
  ],
  U: [
    0.6,
    [
      [0, 0],
      [0, 0.87],
      [0.13, 1],
      [0.47, 1],
      [0.6, 0.87],
      [0.6, 0],
    ],
  ],
  V: [
    0.62,
    [
      [0, 0],
      [0.31, 1],
      [0.62, 0],
    ],
  ],
  X: [
    0.6,
    [
      [0, 0],
      [0.6, 1],
    ],
    [
      [0.6, 0],
      [0, 1],
    ],
  ],
  Y: [
    0.6,
    [
      [0, 0],
      [0.3, 0.5],
      [0.6, 0],
    ],
    [
      [0.3, 0.5],
      [0.3, 1],
    ],
  ],
  Z: [
    0.58,
    [
      [0, 0],
      [0.58, 0],
      [0, 1],
      [0.58, 1],
    ],
  ],
  ':': [
    0,
    [
      [0, 0.24],
      [0, 0.34],
    ],
    [
      [0, 0.72],
      [0, 0.82],
    ],
  ],
  '.': [
    0,
    [
      [0, 0.92],
      [0, 1],
    ],
  ],
  '-': [
    0.36,
    [
      [0, 0.5],
      [0.36, 0.5],
    ],
  ],
  '%': [
    0.7,
    [
      [0.6, 0],
      [0.1, 1],
    ],
    [
      [0, 0.04],
      [0.2, 0.04],
      [0.2, 0.3],
      [0, 0.3],
      [0, 0.04],
    ],
    [
      [0.5, 0.7],
      [0.7, 0.7],
      [0.7, 0.96],
      [0.5, 0.96],
      [0.5, 0.7],
    ],
  ],
  ' ': [0.22],
};
GLYPH['À'] = [
  0.6,
  ...GLYPH.A.slice(1),
  [
    [0.18, -0.3],
    [0.36, -0.16],
  ],
];
const paths = new Map(); // Each glyph path is computed only once
function glyphPath(ch, w) {
  const k = ch + w;
  let p = paths.get(k);
  if (!p) {
    p = new Path2D();
    for (const l of (GLYPH[ch] ?? GLYPH['-']).slice(1))
      l.forEach(([x, y], i) => p[i ? 'lineTo' : 'moveTo'](w / 2 + x * (1 - w), w / 2 + y * (1 - w)));
    paths.set(k, p);
  }
  return p;
}
const KERN = { LT: -0.16, EV: -0.05, VU: -0.05, TO: -0.07, RT: -0.04, TA: -0.09, TR: -0.02, AD: 0, 'TÀ': -0.07 };
const advance = (ch, w, gap, next) =>
  (GLYPH[ch] ?? GLYPH['-'])[0] * (1 - w) + (ch === ' ' ? 0 : w) + gap + (KERN[ch + next] ?? 0);
export const glyphWidth = (str, h, w = 0.15, gap = 0.15) =>
  ([...str].reduce((a, ch, i) => a + advance(ch, w, gap, str[i + 1]), 0) - gap) * h;
// Writes one line in the geometric font. x, y = alignment point and bottom edge of the characters; h = character height
// (px); w = stroke width (fraction of the height); slant = lean to the right
export function glyphs(
  g,
  str,
  x,
  y,
  h,
  { color = C.ink, w = 0.15, gap = 0.15, align = 'left', slant = 0, alpha = 1 } = {},
) {
  str = String(str);
  const W = glyphWidth(str, h, w, gap);
  let u = (align === 'center' ? x - W / 2 : align === 'right' ? x - W : x) / h;
  g.save();
  g.globalAlpha *= alpha;
  g.strokeStyle = color;
  g.lineWidth = w;
  g.lineJoin = 'miter';
  g.miterLimit = 2.2;
  g.lineCap = 'butt';
  g.transform(h, 0, -slant * h, h, slant * h, y - h);
  for (let i = 0; i < str.length; i++) {
    const ch = str[i];
    if (ch !== ' ') {
      g.translate(u, 0);
      g.stroke(glyphPath(ch, w));
      g.translate(-u, 0);
    }
    u += advance(ch, w, gap, str[i + 1]);
  }
  g.restore();
  return W;
}
// Gear P: a hollow italic letter like the official one, with thin inner and outer outlines
export function gearP(g, cx, cy, h, color, { line = Math.max(2, h * 0.035), fill = null, slant = 0.16 } = {}) {
  g.save();
  g.translate(cx, cy);
  g.transform(h, 0, -slant * h, h, -0.35 * h + slant * h * 0, 0);
  g.beginPath();
  [
    [0, 0.5],
    [0, -0.5],
    [0.52, -0.5],
    [0.7, -0.33],
    [0.7, -0.02],
    [0.52, 0.16],
    [0.23, 0.16],
    [0.23, 0.5],
  ].forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y)));
  g.closePath();
  g.moveTo(0.23, -0.28);
  g.lineTo(0.47, -0.28);
  g.lineTo(0.47, -0.06);
  g.lineTo(0.23, -0.06);
  g.closePath();
  if (fill) {
    g.fillStyle = fill;
    g.fill('evenodd');
  }
  g.strokeStyle = color;
  g.lineWidth = line / h;
  g.lineJoin = 'round';
  g.stroke();
  g.restore();
}

// ---------- Shapes ----------
export function trace(g, pts, close = true) {
  g.beginPath();
  pts.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y)));
  if (close) g.closePath();
}
// Flat-topped hexagon: w = width from point to point, h = height, k = fraction of the width taken by each slanted side
export const hexPts = (cx, cy, w, h, k = 0.24) => [
  [cx - w / 2 + w * k, cy - h / 2],
  [cx + w / 2 - w * k, cy - h / 2],
  [cx + w / 2, cy],
  [cx + w / 2 - w * k, cy + h / 2],
  [cx - w / 2 + w * k, cy + h / 2],
  [cx - w / 2, cy],
];
// Rectangle with cut corners: cut = amount cut off at [top left, top right, bottom right, bottom left]
export const cutPts = (x, y, w, h, [a, b, d, e]) => [
  [x + a, y],
  [x + w - b, y],
  [x + w, y + b],
  [x + w, y + h - d],
  [x + w - d, y + h],
  [x + e, y + h],
  [x, y + h - e],
  [x, y + a],
];
export const inside = (pts, x, y) => {
  let r = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const [ax, ay] = pts[i];
    const [bx, by] = pts[j];
    if (ay > y !== by > y && x < ((bx - ax) * (y - ay)) / (by - ay) + ax) r = !r;
  }
  return r;
};
// Glowing line: strokes the same path a few extra times with wide, faint lines instead of using an expensive shadow
// blur
export function glow(g, color, width, k = 1) {
  const lw = g.lineWidth;
  const col = rgbOf(color);
  for (const [m, a] of [
    [5, 0.06],
    [3, 0.12],
    [1.8, 0.22],
  ]) {
    g.lineWidth = width * m;
    g.strokeStyle = rgba(col, a * k);
    g.stroke();
  }
  g.lineWidth = width;
  g.strokeStyle = color;
  g.stroke();
  g.lineWidth = lw;
}
export function vgrad(g, y0, y1, ...stops) {
  const gr = g.createLinearGradient(0, y0, 0, y1);
  stops.forEach((s, i) => gr.addColorStop(i / (stops.length - 1), s));
  return gr;
}
// Sprite cache: key defines the content, and as long as key has not changed the last image is reused. Each slot keeps
// its 3 latest images, so blinking hazard lights or switching back and forth needs no redraw.
export function spriteCache(keep = 3) {
  const slots = {};
  return (slot, w, h, key, draw) => {
    const l = (slots[slot] ??= []);
    const i = l.findIndex((s) => s.key === key);
    if (i === 0) return l[0].cv;
    if (i > 0) {
      l.unshift(...l.splice(i, 1));
      return l[0].cv;
    }
    const s = l.length >= keep ? l.pop() : { cv: layer(w, h, () => {}) };
    const g = s.cv.getContext('2d');
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalAlpha = 1;
    g.clearRect(0, 0, w, h);
    draw(g);
    s.key = key;
    l.unshift(s);
    return s.cv;
  };
}
export function layer(w, h, draw) {
  const cv = document.createElement('canvas');
  cv.width = w;
  cv.height = h;
  draw(cv.getContext('2d'), w, h);
  return cv;
}

// Hexagon texture: r = cell radius, mask(x, y) returns the density 0..1. Drawn only once per theme change.
export function honeycomb(g, w, h, { r = 13, tex, mask, skew = 0 }) {
  const dx = r * 1.5;
  const dy = r * Math.sqrt(3);
  const q = r * 0.84;
  for (let i = -1, x = -r; x < w + r; x += dx, i++)
    for (let y = (i & 1 ? dy / 2 : 0) - r, j = 0; y < h + r; y += dy, j++) {
      const X = x + (y - h / 2) * skew;
      const a = mask(X, y);
      if (a < 0.02) continue;
      const v = 0.72 + 0.28 * Math.sin(i * 12.9898 + j * 78.233) ** 2;
      const A = Math.min(1, a) * v;
      g.beginPath();
      for (let k = 0; k < 6; k++) {
        const t = (k * Math.PI) / 3;
        g.lineTo(X + Math.cos(t) * q, y + Math.sin(t) * q);
      }
      g.closePath();
      g.fillStyle = rgba(
        tex.map((n) => n * (0.45 + 0.55 * A)),
        A * 0.92,
      );
      g.fill();
      g.beginPath();
      g.moveTo(X - q, y);
      g.lineTo(X - q / 2, y - q * 0.866);
      g.lineTo(X + q / 2, y - q * 0.866);
      g.strokeStyle = rgba(
        tex.map((n) => n * 1.4 + 30),
        A * 0.5,
      );
      g.lineWidth = 1;
      g.stroke();
    }
}

// ---------- Icons: all drawn in an s×s square centered on (x, y) ----------
const ICON = {
  low(g) {
    g.moveTo(1, -7);
    g.lineTo(4, -7);
    g.bezierCurveTo(13, -7, 13, 7, 4, 7);
    g.lineTo(1, 7);
    g.closePath();
    for (const y of [-6, -1.5, 3]) {
      g.moveTo(-3, y);
      g.lineTo(-11, y + 3.4);
    }
  },
  drl(g) {
    g.moveTo(3, -5);
    g.bezierCurveTo(9, -5, 9, 5, 3, 5);
    g.closePath();
    g.moveTo(-3, -5);
    g.bezierCurveTo(-9, -5, -9, 5, -3, 5);
    g.closePath();
    for (const s of [1, -1])
      for (const a of [-0.55, 0, 0.55]) {
        g.moveTo(s * (8.6 - Math.abs(a) * 2), a * 11);
        g.lineTo(s * (12 - Math.abs(a) * 2), a * 17);
      }
  },
  lampOff(g) {
    ICON.low(g);
    g.moveTo(-10, -10);
    g.lineTo(11, 10);
  },
  hazard(g) {
    g.moveTo(0, -10);
    g.lineTo(11, 9);
    g.lineTo(-11, 9);
    g.closePath();
    g.moveTo(0, -3);
    g.lineTo(5, 5.6);
    g.lineTo(-5, 5.6);
    g.closePath();
  },
  back(g) {
    g.moveTo(5, -9);
    g.lineTo(-5, 0);
    g.lineTo(5, 9);
  },
  next(g) {
    g.moveTo(-5, -9);
    g.lineTo(5, 0);
    g.lineTo(-5, 9);
  },
  home(g) {
    g.moveTo(-9, -5);
    g.lineTo(9, -5);
    g.lineTo(12, 0);
    g.lineTo(9, 5);
    g.lineTo(-9, 5);
    g.lineTo(-12, 0);
    g.closePath();
  },
  sound(g) {
    ICON.speaker(g);
    g.moveTo(3, -4);
    g.quadraticCurveTo(6, 0, 3, 4);
    g.moveTo(6.5, -8);
    g.quadraticCurveTo(12.5, 0, 6.5, 8);
  },
  mute(g) {
    ICON.speaker(g);
    g.moveTo(4, -4.5);
    g.lineTo(12, 4.5);
    g.moveTo(12, -4.5);
    g.lineTo(4, 4.5);
  },
  speaker(g) {
    g.moveTo(-11, -4);
    g.lineTo(-6, -4);
    g.lineTo(-0.5, -9.5);
    g.lineTo(-0.5, 9.5);
    g.lineTo(-6, 4);
    g.lineTo(-11, 4);
    g.closePath();
  },
  sun(g) {
    g.moveTo(5, 0);
    g.arc(0, 0, 5, 0, 7);
    for (let i = 0; i < 8; i++) {
      const a = (i * Math.PI) / 4;
      g.moveTo(Math.cos(a) * 8, Math.sin(a) * 8);
      g.lineTo(Math.cos(a) * 11.5, Math.sin(a) * 11.5);
    }
  },
  moon(g) {
    g.moveTo(3, -10);
    g.bezierCurveTo(-9, -8, -10, 8, 3, 10);
    g.bezierCurveTo(6, 10.4, 9, 9, 10.5, 6.4);
    g.bezierCurveTo(1, 7, -1.5, -4, 3, -10);
    g.closePath();
  },
  brightness(g) {
    g.moveTo(-11, -8);
    g.lineTo(11, -8);
    g.lineTo(11, 7);
    g.lineTo(-11, 7);
    g.closePath();
    g.moveTo(3.2, -0.5);
    g.arc(0, -0.5, 3.2, 0, 7);
    for (const [x, y] of [
      [0, -5.6],
      [0, 4.6],
      [-6, -0.5],
      [6, -0.5],
    ]) {
      g.moveTo(x - 0.7, y);
      g.lineTo(x + 0.7, y);
    }
    g.moveTo(-5, 10.5);
    g.lineTo(5, 10.5);
  },
  paint(g) {
    g.moveTo(-11, -9);
    g.lineTo(7, -9);
    g.lineTo(7, -3);
    g.lineTo(-11, -3);
    g.closePath();
    g.moveTo(7, -6);
    g.lineTo(11, -6);
    g.lineTo(11, 1);
    g.lineTo(-2, 3);
    g.lineTo(-2, 5);
    g.moveTo(-4, 5);
    g.lineTo(0, 5);
    g.lineTo(0, 11);
    g.lineTo(-4, 11);
    g.closePath();
  },
  ambient(g) {
    g.moveTo(-11, 6);
    g.bezierCurveTo(-6, -8, 6, -8, 11, 6);
    g.moveTo(-6, 8);
    g.bezierCurveTo(-3, -1, 3, -1, 6, 8);
    g.moveTo(0, -11);
    g.lineTo(0, -8);
    g.moveTo(-9, -8);
    g.lineTo(-7.2, -5.6);
    g.moveTo(9, -8);
    g.lineTo(7.2, -5.6);
  },
  drive(g) {
    g.moveTo(10, 0);
    g.arc(0, 0, 10, 0, 7);
    g.moveTo(3, 0);
    g.arc(0, 0, 3, 0, 7);
    g.moveTo(-10, -1);
    g.lineTo(-3, -0.6);
    g.moveTo(10, -1);
    g.lineTo(3, -0.6);
    g.moveTo(-1.6, 3);
    g.lineTo(-3.4, 9.4);
    g.moveTo(1.6, 3);
    g.lineTo(3.4, 9.4);
  },
  bolt(g) {
    g.moveTo(2, -11);
    g.lineTo(-6, 1.5);
    g.lineTo(-0.5, 1.5);
    g.lineTo(-2, 11);
    g.lineTo(6, -2);
    g.lineTo(0.6, -2);
    g.closePath();
  },
  wing(g) {
    g.moveTo(-12, -5);
    g.lineTo(-9, -8);
    g.lineTo(9, -8);
    g.lineTo(12, -5);
    g.lineTo(9, -4);
    g.lineTo(-9, -4);
    g.closePath();
    g.moveTo(-5, -4);
    g.lineTo(-4, 4);
    g.moveTo(5, -4);
    g.lineTo(4, 4);
    g.moveTo(-10, 8);
    g.lineTo(-4, 4);
    g.lineTo(4, 4);
    g.lineTo(10, 8);
  },
  door(g) {
    g.moveTo(-10, 9);
    g.lineTo(9, 9);
    g.lineTo(11, 3);
    g.lineTo(3, 1);
    g.moveTo(-10, 9);
    g.lineTo(-10, 3);
    g.lineTo(-7, 2);
    g.moveTo(5, 2);
    g.lineTo(-8, -10);
    g.lineTo(-11, -6);
    g.lineTo(-1, 5);
  },
  doors(g) {
    g.moveTo(-3, -9);
    g.lineTo(3, -9);
    g.lineTo(4, 9);
    g.lineTo(-4, 9);
    g.closePath();
    g.moveTo(-4, -2);
    g.lineTo(-11, 5);
    g.moveTo(4, -2);
    g.lineTo(11, 5);
    g.moveTo(-2.5, -4);
    g.lineTo(2.5, -4);
  },
  power(g) {
    g.moveTo(-6, -6);
    g.arc(0, 0, 8.5, -2.36, -0.78, true);
    g.moveTo(0, -11);
    g.lineTo(0, -1);
  },
  minus(g) {
    g.moveTo(-8, 0);
    g.lineTo(8, 0);
  },
  plus(g) {
    g.moveTo(-8, 0);
    g.lineTo(8, 0);
    g.moveTo(0, -8);
    g.lineTo(0, 8);
  },
  check(g) {
    g.moveTo(-8, 0);
    g.lineTo(-2.5, 6);
    g.lineTo(9, -7);
  },
  engine(g) {
    g.moveTo(-5, -6);
    g.lineTo(5, -6);
    g.lineTo(5, -3);
    g.lineTo(9, -3);
    g.lineTo(9, 6);
    g.lineTo(3, 6);
    g.lineTo(1, 8);
    g.lineTo(-6, 8);
    g.lineTo(-6, 4);
    g.lineTo(-9, 4);
    g.moveTo(-9, 0);
    g.lineTo(-9, 7);
    g.moveTo(-9, 3);
    g.lineTo(-6, 3);
    g.lineTo(-6, -2);
    g.lineTo(-5, -2);
    g.closePath();
    g.moveTo(-3, -9);
    g.lineTo(3, -9);
    g.moveTo(0, -9);
    g.lineTo(0, -6);
  },
};
export function icon(g, name, x, y, s, color = C.ink, w = 2) {
  g.save();
  g.translate(x, y);
  g.scale(s / 24, s / 24);
  g.beginPath();
  ICON[name]?.(g);
  g.strokeStyle = color;
  g.lineWidth = w;
  g.lineJoin = 'round';
  g.lineCap = 'round';
  g.stroke();
  g.restore();
}
// Turn signal arrow: dir = -1 left, 1 right
export function arrow(g, x, y, s, dir, on) {
  trace(g, [
    [x + dir * s * 0.55, y],
    [x, y - s * 0.5],
    [x, y - s * 0.22],
    [x - dir * s * 0.5, y - s * 0.22],
    [x - dir * s * 0.5, y + s * 0.22],
    [x, y + s * 0.22],
    [x, y + s * 0.5],
  ]);
  if (on) {
    g.fillStyle = C.green;
    g.fill();
    g.strokeStyle = rgba(C.green, 0.35);
    g.lineWidth = 7;
    g.stroke();
  } else {
    g.strokeStyle = 'rgba(150,175,185,.20)';
    g.lineWidth = 2;
    g.stroke();
  }
}
