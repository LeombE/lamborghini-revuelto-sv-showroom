// Small synthesis helpers: random numbers, noise, filters, loudness. All pure computation that
// never touches AudioContext, so it can run before the user clicks and be tested on its own in Node.
// Offline clips are all rendered at 48 kHz; on playback the browser resamples to the sound card's rate
export const SR = 48000;
const TAU = Math.PI * 2;
export const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
export const lerp = (a, b, k) => a + (b - a) * k;
export const db = (d) => 10 ** (d / 20);
export const smooth = (a, b, v) => {
  const k = clamp((v - a) / (b - a), 0, 1);
  return k * k * (3 - 2 * k);
};

// Repeatable random numbers (the same seed always gives the same sequence, handy for comparison tests)
export function rng(seed) {
  let a = seed >>> 0;
  const r = () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  r.range = (lo, hi) => lo + (hi - lo) * r();
  r.gauss = () => Math.sqrt(-2 * Math.log(r() + 1e-12)) * Math.cos(TAU * r());
  return r;
}

// One shared table of white noise: anything that needs noise reads it by index, which saves a lot of random number
// generation
export const NOISE = (() => {
  const r = rng(20261);
  const t = new Float32Array(65536);
  for (let i = 0; i < t.length; i++) t[i] = r() * 2 - 1;
  return t;
})();

// Biquad filter coefficients (RBJ formulas)
export function coef(type, f, q = 0.707, gain = 0) {
  const w = (TAU * Math.min(f, SR * 0.49)) / SR;
  const c = Math.cos(w);
  const s = Math.sin(w);
  const al = s / (2 * q);
  const A = 10 ** (gain / 40);
  const rt = 2 * Math.sqrt(A) * al;
  let b0, b1, b2, a0, a1, a2;
  if (type === 'lp') [b0, b1, b2, a0, a1, a2] = [(1 - c) / 2, 1 - c, (1 - c) / 2, 1 + al, -2 * c, 1 - al];
  else if (type === 'hp') [b0, b1, b2, a0, a1, a2] = [(1 + c) / 2, -1 - c, (1 + c) / 2, 1 + al, -2 * c, 1 - al];
  else if (type === 'bp') [b0, b1, b2, a0, a1, a2] = [al, 0, -al, 1 + al, -2 * c, 1 - al];
  else if (type === 'pk') [b0, b1, b2, a0, a1, a2] = [1 + al * A, -2 * c, 1 - al * A, 1 + al / A, -2 * c, 1 - al / A];
  else if (type === 'ls')
    [b0, b1, b2, a0, a1, a2] = [
      A * (A + 1 - (A - 1) * c + rt),
      2 * A * (A - 1 - (A + 1) * c),
      A * (A + 1 - (A - 1) * c - rt),
      A + 1 + (A - 1) * c + rt,
      -2 * (A - 1 + (A + 1) * c),
      A + 1 + (A - 1) * c - rt,
    ];
  else if (type === 'hs')
    [b0, b1, b2, a0, a1, a2] = [
      A * (A + 1 + (A - 1) * c + rt),
      -2 * A * (A - 1 + (A + 1) * c),
      A * (A + 1 + (A - 1) * c - rt),
      A + 1 - (A - 1) * c + rt,
      2 * (A - 1 - (A + 1) * c),
      A + 1 - (A - 1) * c - rt,
    ];
  else throw new Error('Unknown filter: ' + type);
  return [b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0];
}

// Filter in place. loop = the clip plays end to end as a loop: a warm-up run first brings the filter to steady state,
// so the seam has no discontinuity.
export function filter(x, k, loop = false) {
  const [b0, b1, b2, a1, a2] = k;
  const n = x.length;
  let z1 = 0;
  let z2 = 0;
  if (loop)
    for (let i = Math.max(0, n - 6000); i < n; i++) {
      const v = x[i];
      const y = b0 * v + z1;
      z1 = b1 * v - a1 * y + z2;
      z2 = b2 * v - a2 * y;
    }
  for (let i = 0; i < n; i++) {
    const v = x[i];
    const y = b0 * v + z1;
    z1 = b1 * v - a1 * y + z2;
    z2 = b2 * v - a2 * y;
    x[i] = y;
  }
  return x;
}

// Loudness weighted by the sensitivity of the ear (dB, approximates the K-weighting of LUFS). The clips are very
// uniform, so the first half second is enough for an estimate.
const KW = [coef('hs', 1682, 0.707, 4), coef('hp', 38, 0.5)];
export function loudness(chans, max = 30000) {
  let s = 0;
  const n = Math.min(max, chans[0].length);
  for (const c of chans) {
    const y = c.slice(0, n);
    for (const k of KW) filter(y, k, true);
    for (let i = 0; i < n; i++) s += y[i] * y[i];
  }
  return 10 * Math.log10(s / n + 1e-12) - 0.7;
}
export const peak = (chans) => {
  let m = 0;
  for (const c of chans)
    for (let i = 0; i < c.length; i++) {
      const v = Math.abs(c[i]);
      if (v > m) m = v;
    }
  return m;
};
export function scale(chans, g) {
  for (const c of chans) for (let i = 0; i < c.length; i++) c[i] *= g;
  return chans;
}
