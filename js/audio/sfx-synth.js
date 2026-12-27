// Offline synthesis of all short sound effects: footsteps, buttons, doors, seats, motors, chimes, reverb.
// Method: each sound = a number of "impacts"; one impact = a few decaying sines (the object's own resonances) + a small
// burst of noise (friction at the contact surface). Pure computation that never touches AudioContext.
import { SR, NOISE, rng, coef, filter, lerp, clamp, peak, scale } from './dsp.js';
import { exhaust } from './engine-synth.js';

const TAU = Math.PI * 2;

// Two hot loops. They are written as plain standalone functions so that the JS engine quickly compiles them to machine
// code.
// Decaying sine: complex rotation recurrence, so no sin per sample; the pitch is updated every 32 samples
function ring(l, r, i0, len, f, bend, d, ka, a, gl, gr, ph) {
  let x = Math.cos(ph) * a;
  let y = Math.sin(ph) * a;
  let u = 0;
  let lev = 1;
  for (let i = 0; i < len; i += 32) {
    const w = (TAU * f * (1 + bend * (1 - lev))) / SR;
    const cr = Math.cos(w) * d;
    const ci = Math.sin(w) * d;
    const m = Math.min(len, i + 32);
    for (let k = i; k < m; k++) {
      const nx = x * cr - y * ci;
      y = x * ci + y * cr;
      x = nx;
      u += ka * (1 - u);
      const v = y * u;
      l[i0 + k] += v * gl;
      if (gr !== 0) r[i0 + k] += v * gr;
    }
    lev *= d ** 32;
  }
}
function puff(l, r, i0, len, k, o, h, ka, d, gl, gr) {
  // Filtered noise × envelope
  const b0 = k[0];
  const b1 = k[1];
  const b2 = k[2];
  const a1 = k[3];
  const a2 = k[4];
  let z1 = 0;
  let z2 = 0;
  let e = 0;
  for (let i = 0; i < len; i++) {
    const x = NOISE[(o + i) & 65535];
    const y = b0 * x + z1;
    z1 = b1 * x - a1 * y + z2;
    z2 = b2 * x - a2 * y;
    e = i < h ? e + ka * (1 - e) : e * d;
    const v = y * e;
    l[i0 + i] += v * gl;
    if (gr !== 0) r[i0 + i] += v * gr;
  }
}

// A sound being drawn. The things to draw are first collected in a list, then render() draws them one by one and yields
// after each. Times are in seconds, strength 1 = full scale.
class Clip {
  constructor(sec, seed, ch = 1) {
    this.n = Math.round(sec * SR);
    this.c = Array.from({ length: ch }, () => new Float32Array(this.n));
    this.r = rng(seed);
    this.ops = [];
  }
  sides(pan) {
    return this.c.length > 1 ? [Math.cos(((pan + 1) * Math.PI) / 4), Math.sin(((pan + 1) * Math.PI) / 4)] : [1, 0];
  }
  // Decaying sine: t = start, f = frequency, tau = decay time constant (ms), a = strength; bend = relative pitch change
  // over the decay; att = attack (ms); pan = -1..1 (for two-channel clips)
  tone(t, f, tau, a, { bend = 0, att = 0.15, pan = 0, ph = 0 } = {}) {
    const i0 = Math.round(t * SR);
    const len = Math.min(this.n - i0, Math.round(tau * 7.5 * 0.001 * SR));
    const [gl, gr] = this.sides(pan);
    if (len > 0 && Math.abs(a) > 1e-5)
      this.ops.push(() =>
        ring(
          this.c[0],
          this.c[1] ?? this.c[0],
          i0,
          len,
          f,
          bend,
          Math.exp(-1000 / (tau * SR)),
          1 - Math.exp(-1000 / (att * SR)),
          a,
          gl,
          gr,
          ph * TAU,
        ),
      );
    return this;
  }
  // Filtered noise burst: att = attack, tau = decay (ms), hold = how long it holds in between (ms)
  hiss(t, a, { f = 1000, q = 0.7, type = 'bp', att = 0.3, tau = 10, hold = 0, pan = 0 } = {}) {
    const i0 = Math.round(t * SR);
    const len = Math.min(this.n - i0, Math.round((att * 3 + hold + tau * 7) * 0.001 * SR));
    const o = (this.r() * 65536) | 0;
    const [gl, gr] = this.sides(pan);
    const g =
      0.6 *
      a *
      (type === 'bp'
        ? 1 / Math.sqrt(Math.min(1, ((f / q) * 2.6) / SR))
        : type === 'lp'
          ? 1 / Math.sqrt(Math.min(1, (f * 2.2) / SR))
          : 1);
    if (len > 0)
      this.ops.push(() =>
        puff(
          this.c[0],
          this.c[1] ?? this.c[0],
          i0,
          len,
          coef(type, f, q),
          o,
          Math.round((att * 3 + hold) * 0.001 * SR),
          1 - Math.exp(-1000 / (att * SR)),
          Math.exp(-1000 / (tau * SR)),
          g * gl,
          g * gr,
        ),
      );
    return this;
  }
  // Custom drawing sample by sample: fn(from, to), run in small chunks
  draw(fn) {
    for (let i = 0; i < this.n; i += 2048) this.ops.push(() => fn(i, Math.min(this.n, i + 2048)));
    return this;
  }
  // One impact: modes = [[frequency, decay in ms, strength], ...], vary = size of the random deviation applied each
  // time
  hit(t, a, modes, { k = 1, vary = 0.05, noise = null, pan = 0 } = {}) {
    // Real resonances are far denser than the table: every frequency above 300 Hz gets a weak, offset partner so it
    // does not sound electronic
    for (const [f, tau, g] of modes) {
      const w = f * k * (1 + (this.r() * 2 - 1) * vary);
      const v = a * g * (1 + (this.r() * 2 - 1) * vary * 2);
      this.tone(t + this.r() * 0.0002, w, tau, v, { pan });
      if (f > 300)
        this.tone(t + this.r() * 0.0004, w * this.r.range(1.09, 1.31), tau * 0.75, v * this.r.range(0.35, 0.6), {
          pan,
          ph: this.r(),
        });
    }
    if (noise) this.hiss(t, a * noise[2], { f: noise[0] * k, tau: noise[1], att: 0.08, pan });
    return this;
  }
  // Leather creak: stick-slip-stick, an uneven train of small pulses hitting a few fixed resonances
  creak(t, dur, a, { r0 = 40, r1 = 90, k = 1, pan = 0 } = {}) {
    let x = t;
    while (x < t + dur) {
      const p = (x - t) / dur;
      const e = Math.sin(Math.PI * Math.min(1, p * 1.02)) ** 0.7 * a * this.r.range(0.45, 1.1);
      this.hit(
        x,
        e,
        [
          [610, 4.5, 0.55],
          [1130, 3.2, 0.5],
          [2050, 2, 0.3],
          [3300, 1.2, 0.14],
        ],
        { k: k * (1 + p * 0.12), vary: 0.04, pan },
      );
      x += (1 / lerp(r0, r1, p)) * this.r.range(0.72, 1.35);
    }
    return this;
  }
  done(pk = 0.5, fadeMs = 8) {
    this.pk = pk;
    this.fade = fadeMs;
    return this;
  }
  *render() {
    // Run the list → remove DC, fade out the end, normalize the peak
    for (const op of this.ops) {
      op();
      yield;
    }
    const k = coef('hp', 24, 0.7);
    const f = Math.round(this.fade * 0.001 * SR);
    for (const c of this.c) {
      filter(c, k);
      for (let i = 0; i < f; i++) c[this.n - 1 - i] *= i / f;
      yield;
    }
    return scale(this.c, this.pk / (peak(this.c) + 1e-9));
  }
}
// Render one recipe to completion: works for list-style recipes and for those written as generators
export function* cook(fn) {
  const v = fn();
  return v instanceof Clip ? yield* v.render() : v && typeof v.next === 'function' ? yield* v : v;
}

// ---------- Footsteps ----------
// Heel lands → sole slaps down → forefoot lifts off and kicks up grit
function step(seed, side, run) {
  const c = new Clip(run ? 0.34 : 0.42, 7000 + seed * 13 + side * 101 + (run ? 977 : 0));
  const r = c.r;
  const k = (side ? 0.94 : 1.02) * r.range(0.94, 1.06);
  const t = 0.003;
  const heel = r.range(0.8, 1.1);
  const toe = t + (run ? r.range(0.035, 0.055) : r.range(0.078, 0.118));
  const soft = r.range(0.75, 1.25);
  c.tone(t, 84 * k, 14, 0.36 * heel, { bend: -0.18, att: 1 }).tone(t, 150 * k, 10, 0.34 * heel, {
    bend: -0.1,
    att: 0.5,
  });
  c.hit(
    t,
    heel,
    [
      [290, 7, 0.26],
      [430, 5.5, 0.3],
      [890, 3.6, 0.23],
      [1680, 2.2, 0.13],
      [3150, 1.3, 0.07],
    ],
    { k, vary: 0.09, noise: [2300, 2.6, 0.36] },
  );
  c.hiss(t + 0.002, 0.3 * soft, { f: 640 * k, q: 0.6, att: 1.2, tau: 15 });
  c.tone(toe, 108 * k, 11, 0.2 * soft, { att: 1.2 })
    .hiss(toe, 0.17 * soft, { f: 930 * k, q: 0.55, att: 1.5, tau: 18 })
    .hiss(toe, 0.06, { f: 3100, q: 0.8, tau: 2 });
  // Fine grit on the floor
  for (let i = 0, m = run ? 26 : 18; i < m; i++)
    c.hiss(t + r() * (run ? 0.12 : 0.17), r.range(0.006, 0.034), {
      f: r.range(3200, 7200),
      q: 1.6,
      att: 0.1,
      tau: r.range(0.5, 1.5),
    });
  // Forefoot pushing off
  c.hiss(t + (run ? 0.15 : 0.22) + r() * 0.03, r.range(0.012, 0.034), {
    f: r.range(1700, 2600),
    q: 0.5,
    att: 14,
    tau: 26,
  });
  return c.done(run ? 0.62 : 0.5);
}

// ---------- Buttons ----------
const PLASTIC = [
  [158, 12, 0.1],
  [262, 9, 0.18],
  [1350, 4, 0.25],
  [2720, 3, 0.22],
  [4320, 2, 0.14],
  [6800, 1.2, 0.07],
];
const button = (seed, k = 1, gap = 0.088) => {
  const c = new Clip(0.22, 300 + seed);
  return c
    .hiss(0.002, 0.05, { f: 520, tau: 3, att: 0.6 })
    .hit(0.009, 1, PLASTIC, { k, noise: [3500, 1.2, 0.22] })
    .hit(0.009 + gap * c.r.range(0.9, 1.12), 0.5, PLASTIC, { k: k * 1.12, noise: [4200, 1, 0.2] })
    .done(0.4);
};
const DETENT = [
  [230, 12, 0.1],
  [480, 8, 0.14],
  [2350, 3, 0.22],
  [3900, 2.4, 0.2],
  [5700, 1.6, 0.12],
];
const knob = (seed) => {
  const c = new Clip(0.09, 340 + seed);
  return c
    .hit(0.003, 1, DETENT, { noise: [5000, 0.8, 0.22] })
    .hit(0.003 + c.r.range(0.0065, 0.0085), 0.55, DETENT, { k: 0.93, noise: [4600, 0.8, 0.2] })
    .done(0.34);
};
const startButton = () =>
  new Clip(0.34, 360)
    .hiss(0.002, 0.1, { f: 420, tau: 5, att: 1 })
    .hit(
      0.014,
      1,
      [
        [116, 24, 0.55],
        [212, 16, 0.32],
        [780, 8, 0.26],
        [1560, 5.5, 0.22],
        [2650, 3.5, 0.16],
        [4700, 2, 0.08],
      ],
      { noise: [2600, 1.8, 0.24] },
    )
    .hit(
      0.15,
      0.45,
      [
        [130, 18, 0.4],
        [240, 12, 0.3],
        [900, 7, 0.26],
        [1820, 4.5, 0.22],
        [3100, 3, 0.14],
      ],
      { noise: [3000, 1.4, 0.2] },
    )
    .done(0.55);
// Start button cover with a spring hinge: latch releases → spring twangs → flips all the way and knocks at 0.155 s
// (matches the overshoot of the animation) → residual bounces
const METAL = [
  [245, 12, 0.24],
  [980, 14, 0.4],
  [1730, 10, 0.34],
  [2960, 7, 0.24],
  [4800, 4, 0.15],
  [7600, 3, 0.09],
];
const spring = (c, t, a, bend) => {
  for (const [f, tau, g] of [
    [1480, 85, 1],
    [2230, 70, 0.8],
    [3340, 55, 0.55],
    [5120, 38, 0.35],
  ])
    c.tone(t, f, tau, a * g, { bend, att: 6 });
  for (let i = 0; i < 7; i++)
    c.hit(
      t + 0.012 + i * 0.019,
      a * (1.2 - i * 0.15),
      [
        [2900, 4, 0.7],
        [4700, 3, 0.6],
      ],
      { vary: 0.08 },
    );
};
const coverOpen = () => {
  const c = new Clip(0.5, 380);
  c.hit(
    0.004,
    0.5,
    [
      [2100, 5, 0.4],
      [3700, 4, 0.35],
      [5900, 2.5, 0.2],
    ],
    { noise: [5000, 1, 0.3] },
  );
  spring(c, 0.012, 0.05, 0.06);
  return c
    .hit(0.158, 0.95, METAL, { noise: [4000, 1.5, 0.28] })
    .hit(0.213, 0.3, METAL, { k: 1.04, noise: [4400, 1, 0.2] })
    .hit(0.247, 0.12, METAL, { k: 1.07 })
    .done(0.5);
};
const coverClose = () => {
  const c = new Clip(0.42, 381);
  spring(c, 0.01, 0.028, -0.05);
  c.hit(
    0.105,
    1,
    [
      [188, 16, 0.42],
      [720, 12, 0.36],
      [1390, 9, 0.32],
      [2480, 6, 0.22],
      [4100, 4, 0.13],
    ],
    { noise: [3400, 1.5, 0.28] },
  ).hit(0.139, 0.34, METAL, { k: 0.86, noise: [3800, 1, 0.2] });
  return c.done(0.48);
};
const paddle = () =>
  new Clip(0.24, 390)
    .hit(
      0.004,
      1,
      [
        [300, 10, 0.2],
        [1650, 10, 0.3],
        [3120, 7, 0.28],
        [4700, 4.5, 0.18],
        [7300, 3, 0.1],
      ],
      { noise: [5200, 1, 0.25] },
    )
    .hit(
      0.1,
      0.5,
      [
        [340, 8, 0.2],
        [1820, 8, 0.3],
        [3400, 5, 0.26],
        [5100, 3, 0.16],
      ],
      { noise: [5600, 0.8, 0.2] },
    )
    .done(0.42);
// Screen: a fingertip lightly touching the glass + a couple of cycles from the linear haptic motor (~165 Hz), so it
// sounds like a "boop", not a "click"
const screenTap = () =>
  new Clip(0.09, 395)
    .hiss(0.002, 0.16, { f: 900, q: 0.6, tau: 3, att: 0.4 })
    .tone(0.004, 165, 8, 0.7, { att: 2.4 })
    .tone(0.004, 331, 5, 0.12, { att: 1.5 })
    .tone(0.002, 2150, 2, 0.05)
    .done(0.36);
const RELAY = [
  [390, 10, 0.16],
  [1420, 6, 0.25],
  [2650, 4.5, 0.22],
  [4200, 3, 0.12],
];
const blinkOn = () => new Clip(0.08, 400).hit(0.003, 1, RELAY, { vary: 0.01, noise: [3000, 1, 0.16] }).done(0.3);
const blinkOff = () =>
  new Clip(0.08, 401)
    .hit(0.003, 0.8, RELAY, { k: 0.86, vary: 0.01, noise: [2600, 1, 0.14] })
    .hit(0.0075, 0.35, RELAY, { k: 0.9, vary: 0.01 })
    .done(0.25);

// ---------- Doors ----------
const LATCH = [
  [126, 28, 0.55],
  [610, 16, 0.42],
  [1160, 12, 0.38],
  [2030, 9, 0.28],
  [3280, 6, 0.17],
  [5150, 4, 0.1],
];
const handleOut = () => {
  const c = new Clip(0.42, 420);
  c.hiss(0.002, 0.14, { f: 700, tau: 8, att: 0.8 }).tone(0.004, 520, 9, 0.12);
  for (let i = 0; i < 5; i++) c.tone(0.05, 312 * (i + 1), 13, 0.05 / (i + 1), { att: 5, bend: 0.12 });
  return c
    .hiss(0.05, 0.07, { f: 1900, q: 2, att: 4, tau: 12, hold: 14 })
    .hit(0.098, 1, LATCH, { noise: [2600, 2.2, 0.24] })
    .hit(0.127, 0.55, LATCH, { k: 1.08, noise: [3000, 1.6, 0.2] })
    .done(0.6);
};
const handleIn = () =>
  new Clip(0.36, 421)
    .hiss(0.002, 0.1, { f: 850, tau: 7, att: 0.8 })
    .hit(0.05, 0.75, LATCH, { k: 1.16, noise: [3000, 1.8, 0.2] })
    .hit(0.081, 0.45, LATCH, { k: 1.27, noise: [3400, 1.4, 0.2] })
    .done(0.45);
const unseal = () =>
  new Clip(0.34, 422)
    .hiss(0.004, 0.34, { f: 470, q: 0.8, att: 11, tau: 42 })
    .hiss(0.004, 0.13, { f: 1450, q: 0.7, att: 7, tau: 24 })
    .tone(0.01, 640, 26, 0.03, { bend: -0.25, att: 9 })
    .done(0.3);
const doorTop = () =>
  new Clip(0.5, 423)
    .tone(0.004, 88, 46, 0.46, { bend: -0.08, att: 2 })
    .tone(0.004, 171, 30, 0.26, { att: 1.2 })
    .tone(0.005, 322, 16, 0.12)
    .tone(0.005, 612, 9, 0.06)
    .hiss(0.004, 0.14, { f: 360, tau: 13, att: 2 })
    .hit(0.068, 0.1, [
      [1120, 9, 0.4],
      [1850, 16, 0.25],
      [2350, 6, 0.3],
    ])
    .tone(0.15, 76, 60, 0.1, { att: 8 })
    .done(0.5);
const doorSeal = () =>
  new Clip(0.6, 424)
    .tone(0.004, 57, 62, 0.62, { bend: -0.12, att: 4 })
    .tone(0.004, 96, 46, 0.52, { bend: -0.08, att: 3 })
    .tone(0.005, 149, 32, 0.3, { att: 2 })
    .tone(0.005, 238, 18, 0.16, { att: 1.5 })
    .hiss(0.002, 0.42, { f: 420, type: 'lp', att: 9, tau: 38 })
    .hiss(0.002, 0.09, { f: 1150, q: 0.5, att: 9, tau: 28 })
    .done(0.8);
const doorLatch = () =>
  new Clip(0.4, 425)
    .hit(0.003, 0.8, LATCH, { k: 0.95, noise: [2300, 2.2, 0.24] })
    .hit(0.047, 1, LATCH, { k: 0.87, noise: [2100, 2.6, 0.24] })
    .tone(0.047, 78, 40, 0.4, { att: 1.5 })
    .done(0.6);

// ---------- Person and seat ----------
// Split into small pieces that are arranged at run time to fit the actual length of the move: several rustles of
// clothing + landing on the seat cushion + leather creaks. The combination is different every time.
function cloth(i) {
  const c = new Clip(0.46, 500 + i, 2);
  const r = c.r;
  for (let k = 0, n = 2 + (i & 1); k < n; k++) {
    const t = 0.01 + k * r.range(0.08, 0.13);
    c.hiss(t, r.range(0.5, 1), {
      f: r.range(1500, 4600),
      q: r.range(0.5, 1),
      att: r.range(9, 26),
      tau: r.range(20, 44),
      pan: r.range(-0.7, 0.7),
    }).hiss(t + r() * 0.05, r.range(0.2, 0.6), {
      f: r.range(350, 900),
      q: 0.6,
      att: 14,
      tau: 34,
      pan: r.range(-0.5, 0.5),
    });
  }
  return c.done(0.3, 30);
}
// Position of the cushion sound in the clip (s); playback starts this much earlier, so it lands exactly when the player
// sits down
export const LAND_AT = 0.07;
const sitLand = () =>
  new Clip(0.95, 510, 2)
    .hiss(LAND_AT - 0.05, 0.22, { f: 250, type: 'lp', att: 26, tau: 90 })
    .tone(LAND_AT, 54, 55, 0.34, { att: 12, bend: -0.15 })
    .tone(LAND_AT, 97, 32, 0.18, { att: 8 })
    .hiss(LAND_AT, 0.09, { f: 720, q: 0.5, att: 50, tau: 120, pan: 0.1 })
    .hiss(LAND_AT + 0.01, 0.07, { f: 2300, q: 0.5, att: 9, tau: 38, pan: -0.3 })
    .hit(LAND_AT + 0.02, 0.06, [
      [205, 18, 1],
      [430, 9, 0.6],
    ])
    .creak(LAND_AT + 0.05, 0.25, 0.1, { r0: 48, r1: 110, pan: -0.25 })
    .creak(LAND_AT + 0.44, 0.15, 0.045, { r0: 70, r1: 44, k: 1.15, pan: 0.3 })
    .done(0.36, 30);
const sitRise = () =>
  new Clip(0.8, 511, 2)
    .creak(0.02, 0.24, 0.085, { r0: 95, r1: 46, pan: 0.2 })
    .hiss(0.16, 0.1, { f: 260, type: 'lp', att: 50, tau: 100 })
    .hiss(0.2, 0.05, { f: 800, q: 0.5, att: 45, tau: 90 })
    .creak(0.4, 0.13, 0.04, { r0: 60, r1: 90, k: 1.12, pan: -0.3 })
    .done(0.28, 30);
const leather = (i) =>
  new Clip(0.36, 515 + i, 2)
    .creak(0.01, [0.12, 0.2, 0.15][i], 0.1, {
      r0: [50, 82, 66][i],
      r1: [66, 48, 104][i],
      k: [0.9, 1, 1.12][i],
      pan: [0.2, -0.3, 0.1][i],
    })
    .done(0.24, 20);

// ---------- Electrics ----------
// High-voltage power-up: two contactors close one after the other, and the thin whine of the inverter climbs
function powerOn() {
  const c = new Clip(1.1, 520, 2);
  const CLUNK = [
    [188, 18, 0.32],
    [420, 12, 0.26],
    [985, 7, 0.16],
    [2300, 3, 0.08],
  ];
  c.hit(0.006, 0.9, CLUNK, { noise: [1800, 1.6, 0.16], pan: -0.1 }).hit(0.115, 0.7, CLUNK, {
    k: 1.09,
    noise: [1900, 1.4, 0.16],
    pan: 0.15,
  });
  let p = 0;
  let q = 0;
  c.draw((i0, i1) => {
    for (let i = i0; i < i1; i++) {
      const t = i / SR;
      const k = clamp((t - 0.1) / 0.75, 0, 1);
      const f = 1500 * (5100 / 1500) ** (1 - (1 - k) ** 2);
      const e = Math.min(1, Math.max(0, t - 0.1) * 6) * (1 - clamp((t - 0.55) / 0.5, 0, 1)) * 0.028;
      p += (TAU * f) / SR;
      q += (TAU * f * 1.507) / SR;
      c.c[0][i] += e * (Math.sin(p) + 0.45 * Math.sin(q));
      c.c[1][i] += e * (Math.sin(p + 0.9) + 0.45 * Math.sin(q + 2));
    }
  });
  return c.done(0.36);
}
const powerOff = () => {
  const c = new Clip(0.9, 521, 2);
  c.hit(
    0.25,
    0.8,
    [
      [165, 20, 0.34],
      [380, 13, 0.26],
      [870, 7, 0.16],
      [2050, 3, 0.07],
    ],
    { noise: [1600, 1.6, 0.16] },
  );
  let p = 0;
  c.draw((i0, i1) => {
    for (let i = i0; i < i1; i++) {
      const t = i / SR;
      const f = 5100 * Math.exp(-t * 2.1);
      const e = Math.min(1, t * 40) * Math.exp(-t * 4.5) * 0.022;
      p += (TAU * f) / SR;
      c.c[0][i] += e * Math.sin(p);
      c.c[1][i] += e * Math.sin(p + 0.9);
    }
  });
  return c.done(0.3);
};
// Driver display self-test chime: two soft rising electronic bells, slightly detuned between left and right, with a
// tail that spreads out naturally
function chime(notes, seed, pk) {
  const c = new Clip(Math.max(...notes.map((n) => n[0] + n[2] * 0.0055)) + 0.05, seed, 2);
  for (const [t, f, tau, a] of notes)
    for (const [m, g, d, s] of [
      [1, 1, 1, 0.12],
      [1.0016, 0.55, 0.9, -0.5],
      [2, 0.16, 0.55, 0.4],
      [3.01, 0.06, 0.3, -0.3],
      [5.02, 0.025, 0.14, 0.2],
    ])
      c.tone(t, f * m, tau * d, a * g, { att: 4.5, pan: s });
  return c.done(pk, 40);
}
// Rear wing motor: a small geared DC motor, with a knock at start and at stop
function wingMotor() {
  const c = new Clip(1.15, 550);
  let p = 0;
  const o = [
    [1, 0.1],
    [2, 0.13],
    [3, 0.06],
    [4, 0.04],
    [8, 0.055],
    [11.03, 0.035],
    [16.1, 0.018],
  ];
  c.draw((i0, i1) => {
    for (let i = i0; i < i1; i++) {
      const t = i / SR;
      const sp = clamp((t - 0.02) / 0.09, 0, 1) * clamp((0.95 - t) / 0.07, 0, 1);
      if (sp <= 0) continue;
      p += (TAU * 204 * (0.35 + 0.65 * sp) * (1 + 0.012 * Math.sin(t * 107))) / SR;
      let v = 0;
      for (const [m, g] of o) v += g * Math.sin(p * m);
      c.c[0][i] += v * sp ** 0.6 * (0.8 + 0.2 * Math.sin(t * 34)) + NOISE[i & 65535] * 0.012 * sp;
    }
  });
  c.ops.push(() => filter(c.c[0], coef('lp', 3400, 0.7)));
  return c
    .hit(0.014, 0.16, [
      [330, 9, 0.5],
      [1250, 5, 0.4],
      [2600, 3, 0.3],
    ])
    .hit(
      0.93,
      0.42,
      [
        [96, 26, 0.6],
        [240, 14, 0.4],
        [760, 8, 0.24],
        [1700, 5, 0.14],
      ],
      { noise: [1500, 2, 0.14] },
    )
    .done(0.34);
}

// ---------- One-shot engine clips ----------
// All rendered through the same exhaust model, so their tone matches the loops
// Starter motor: the whine of the engaged pinion, dragged down in pulses by cylinder compression; the exhaust carries
// only the chuffing of pumped air
function* crank() {
  const sec = 1.25;
  const rpm = (t) => 250 * (1 - Math.exp(-(t + 0.02) * 14));
  const g = exhaust({
    frames: sec * SR,
    loop: false,
    rpm,
    shapeRpm: 900,
    load: 0,
    wobble: 0.18,
    spread: 2,
    fire: () => 0.9,
    seed: 77,
  });
  let x;
  while (!(x = g.next()).done) yield;
  const c = new Clip(sec, 540, 2);
  let th = 0;
  let p = 0;
  const o = [
    [1, 0.1],
    [2, 0.085],
    [3, 0.05],
    [5, 0.03],
    [7.02, 0.018],
  ];
  c.draw((i0, i1) => {
    for (let i = i0; i < i1; i++) {
      const t = i / SR;
      const up = clamp(t / 0.09, 0, 1);
      const w = rpm(t);
      th += (w * 6) / SR;
      const comp = Math.sin((th * Math.PI) / 30);
      const sp = up * (1 - 0.06 * comp);
      p += (TAU * 612 * sp) / SR;
      let v = 0;
      for (const [m, a] of o) v += a * Math.sin(p * m + 0.25 * Math.sin(th * 0.105));
      v = (v + NOISE[(i * 3) & 65535] * 0.045 * (0.6 + 0.4 * Math.sin(p * 0.5))) * up * (0.72 + 0.28 * comp);
      for (const k of [0, 1]) c.c[k][i] += v + x.value[k][i] * 5;
    }
  });
  return yield* c
    .hit(
      0.004,
      0.5,
      [
        [240, 12, 0.5],
        [900, 7, 0.4],
        [2100, 4, 0.3],
      ],
      { noise: [2500, 1.5, 0.2] },
    )
    .done(0.42)
    .render();
}
// First half second after ignition: the first few cylinders catch one after another with very uneven strength, and the
// first charge of mixture is especially strong
function* ignite() {
  const r = rng(91);
  const kick = Array.from({ length: 60 }, (_, i) =>
    i < 2
      ? 0
      : i < 5
        ? r.range(0.5, 1.5)
        : i < 12
          ? r.range(1.05, 1.7)
          : r.range(0.85, 1.15) * Math.max(0.6, 1.25 - i * 0.012),
  );
  const g = exhaust({
    frames: Math.round(0.9 * SR),
    loop: false,
    rpm: startRpm,
    shapeRpm: 1700,
    load: 0.85,
    wobble: 0.06,
    spread: 2,
    jitter: 1.5,
    seed: 78,
    fire: (j, k) => kick[Math.min(59, k * 12 + j)],
  });
  let x;
  while (!(x = g.next()).done) yield;
  // The "whoomp" of the car body and the air together
  const c = new Clip(0.9, 92, 2);
  c.tone(0.045, 54, 85, 0.075, { att: 9, bend: -0.2 }).tone(0.045, 88, 55, 0.055, { att: 6 });
  for (const op of c.ops) {
    op();
    yield;
  }
  for (const k of [0, 1]) for (let i = 0; i < c.n; i++) x.value[k][i] += c.c[k][i];
  return finish(x.value, 0.8, 0.5);
}
// Engine speed t seconds after ignition: shoots from the starter's 250 up to 2800, then falls back to idle. It matches
// the integrated engine model in car.js, so this sound and the loops that take over have the same pitch.
export const startRpm = (t) => {
  const idle = 950 + 240 * Math.exp(-t / 2.2);
  const up = 250 + 13500 * t;
  const down = 6254 * Math.exp(-0.55 * Math.max(0, t - 0.189)) - 3454;
  const over = Math.min(up, down) - idle;
  return up < down ? up : idle + 0.5 * (over + Math.hypot(over, 90));
};
// Shutdown tail: no combustion, only the pistons pumping air, slowing down in jerks from 640 rpm. It also follows the
// deceleration law in car.js.
export const STOP_FROM = 640;
export const STOP_SEC = 0.6;
function* stopTail() {
  const g = exhaust({
    frames: Math.round(0.95 * SR),
    loop: false,
    rpm: (t) => Math.max(0, (STOP_FROM + 538.5) * Math.exp(-1.3 * t) - 538.5),
    shapeRpm: 900,
    load: 0,
    wobble: 0.12,
    spread: 2.5,
    seed: 79,
    fire: (j, k) => Math.max(0, 1 - (k * 12 + j) * 0.012),
  });
  let x;
  while (!(x = g.next()).done) yield;
  return finish(x.value, 0.42, 0.06);
}
// Final shudder: a piston fails to get over top dead center on compression and the whole engine springs back twice,
// with a light rattle of the heat shields
const shudder = () => {
  const c = new Clip(0.75, 545);
  [
    [0.004, 1],
    [0.118, 0.55],
    [0.222, 0.26],
  ].forEach(([t, a], i) =>
    c
      .tone(t, 47 - i * 2, 70, 0.62 * a, { att: 7, bend: -0.12 })
      .tone(t, 91, 38, 0.36 * a, { att: 4 })
      .tone(t + 0.004, 176, 18, 0.14 * a, { att: 2 })
      .hiss(t + 0.012, 0.055 * a, { f: 2100, q: 2.5, att: 1, tau: 9 }),
  );
  return c.done(0.62);
};
// Backfire: unburned fuel explodes in the exhaust. The spike from the pipe model lasts only a few tenths of a
// millisecond and sounds like a "tick" on its own; flattening it brings out the puff of gas behind it, and a little low
// end underneath finally makes it a "bang".
function* pop(i) {
  const r = rng(860 + i * 7);
  const n = 1 + ((r() * 3) | 0);
  const at = Array.from({ length: n }, (_, k) => (k ? 6 + ((r() * 14) | 0) : 5));
  const big = r.range(2.6, 5);
  const dull = i / 5;
  const c = new Clip(0.36, 890 + i, 2);
  const g = exhaust({
    frames: c.n,
    loop: false,
    rpm: 3600,
    shapeRpm: 2600 + r() * 1500,
    rise: r.range(0.06, 0.2),
    load: 1,
    wobble: 0.3,
    seed: 870 + i,
    hiss: 6,
    fire: (j, k) => (at.includes(k * 12 + j) ? big * (k * 12 + j === 5 ? 1 : r.range(0.3, 0.8)) : 0),
  });
  let x;
  while (!(x = g.next()).done) yield;
  const k = 5 / peak(x.value);
  for (const ch of x.value) for (let j = 0; j < c.n; j++) ch[j] = Math.tanh(ch[j] * k);
  yield;
  at.forEach((e, m) => {
    const t = e / 360 + 0.003;
    const a = m ? 0.45 : 1;
    c.tone(t, r.range(76, 124), r.range(20, 34), 0.55 * a, { att: 1.4, bend: -0.25 }).hiss(t, 0.4 * a, {
      f: lerp(1500, 520, dull),
      q: 0.5,
      att: 0.5,
      tau: lerp(9, 20, dull),
    });
  });
  for (const op of c.ops) {
    op();
    yield;
  }
  for (const e of [0, 1]) for (let j = 0; j < c.n; j++) x.value[e][j] += c.c[e][j];
  return finish(x.value, 0.8, 0.05);
}
function finish(ch, pk, fade) {
  const n = ch[0].length;
  const f = Math.round(fade * SR);
  for (const c of ch) for (let i = 0; i < f; i++) c[n - 1 - i] *= i / f;
  return scale(ch, pk / (peak(ch) + 1e-9));
}
// The "ting" of the exhaust contracting as it cools after shutdown
const cool = (i) => {
  const c = new Clip(0.2, 560 + i);
  return c
    .hit(
      0.003,
      1,
      [
        [3150, 24, 0.4],
        [5320, 15, 0.32],
        [8240, 8, 0.16],
        [1410, 10, 0.12],
      ],
      { k: 0.86 + i * 0.13, vary: 0.05 },
    )
    .done(0.3);
};
const contactor = () =>
  new Clip(0.5, 570)
    .hit(
      0.004,
      1,
      [
        [108, 34, 0.5],
        [262, 20, 0.36],
        [735, 12, 0.24],
        [1680, 7, 0.14],
      ],
      { noise: [1500, 3, 0.2] },
    )
    .hit(
      0.052,
      0.5,
      [
        [121, 26, 0.45],
        [300, 16, 0.32],
        [820, 9, 0.22],
      ],
      { noise: [1700, 2, 0.18] },
    )
    .done(0.5);
const tick = (k) =>
  new Clip(0.06, 580)
    .hit(
      0.002,
      1,
      [
        [620, 7, 0.3],
        [1240, 4, 0.3],
        [2480, 2, 0.14],
      ],
      { k, vary: 0.01, noise: [3000, 0.8, 0.08] },
    )
    .done(0.24);

// ---------- Reverb ----------
// Hall: a 22 × 24 × 4.6 m concrete box. Early reflections use the image source method, followed by a diffuse tail that
// gradually darkens (low frequencies ~1.7 s, high frequencies ~0.75 s).
function* hall() {
  const n = Math.round(1.2 * SR);
  const r = rng(601);
  const out = [0, 1].map(() => new Float32Array(n));
  const RX = 11;
  const RZ = 12;
  const H = 4.6;
  const src = [0.2, 0.8, -1.8];
  const ear = [2.7, 1.6, 2.4];
  const C = 343;
  for (const e of [0, 1]) {
    const lay = [0, 1, 2, 3].map(() => new Float32Array(6000));
    for (let a = -2; a <= 2; a++)
      for (let b = -2; b <= 2; b++)
        for (let c = -2; c <= 2; c++) {
          const o = Math.abs(a) + Math.abs(b) + Math.abs(c);
          if (!o || o > 4) continue;
          const x = 2 * a * RX + (a % 2 ? -1 : 1) * src[0];
          const z = 2 * b * RZ + (b % 2 ? -1 : 1) * src[2];
          const y = c % 2 ? 2 * Math.ceil(c / 2) * H - src[1] : c * H + src[1];
          const d = Math.hypot(x - ear[0] - (e ? 0.12 : -0.12), y - ear[1], z - ear[2]);
          const i = Math.round((d / C) * SR) - 280;
          if (i > 0 && i < 6000) lay[Math.min(3, o - 1)][i] += (0.8 ** o * (r() < 0.5 ? -1 : 1) * 3.2) / d;
        }
    for (let i = 0; i < 4; i++) {
      filter(lay[i], coef('lp', [7500, 5200, 3600, 2600][i], 0.6));
      for (let k = 0; k < 6000; k++) out[e][k] += lay[i][k];
      yield;
    }
    for (const [type, f, t60, g] of [
      ['lp', 260, 1.7, 0.03],
      ['bp', 900, 1.5, 0.034],
      ['hp', 2600, 0.75, 0.01],
    ]) {
      const S = { z1: 0, z2: 0, v: g };
      const k = coef(type, f, type === 'bp' ? 0.45 : 0.6);
      const d = Math.exp(-6.91 / (t60 * SR));
      const o = (r() * 65536) | 0;
      for (let i = 0; i < n; i += 2048) {
        tailNoise(out[e], i, Math.min(n, i + 2048), k, d, o, S);
        yield;
      }
    }
  }
  // The energy sits below 3 kHz; with this factor, direct sound and reverb are equally loud about 3 m from the source
  // (right for a concrete hall this big)
  return unit(out, 0.12, 0.68);
}
function tailNoise(out, i0, i1, k, d, o, S) {
  const [b0, b1, b2, a1, a2] = k;
  let { z1, z2, v } = S;
  for (let i = i0; i < i1; i++) {
    const x = NOISE[(o + i * 3 + (i >> 14) * 977) & 65535] * v * (i < 1700 ? i / 1700 : 1);
    const y = b0 * x + z1;
    z1 = b1 * x - a1 * y + z2;
    z2 = b2 * x - a2 * y;
    v *= d;
    out[i] += y;
  }
  S.z1 = z1;
  S.z2 = z2;
  S.v = v;
}
// Cabin: leather and suede everywhere, so a few milliseconds of dense reflections die away quickly; the low end has a
// touch of small-room boxiness
function* cabinRoom() {
  const n = Math.round(0.16 * SR);
  const r = rng(602);
  const out = [0, 1].map(() => new Float32Array(n));
  for (const e of [0, 1]) {
    puff(
      out[e],
      out[e],
      0,
      n,
      coef('lp', 4300, 0.6),
      (r() * 65536) | 0,
      90,
      0.03,
      Math.exp(-1 / (0.0135 * SR)),
      0.35,
      0,
    );
    yield;
    const tap = new Float32Array(400);
    for (let k = 0; k < 9; k++)
      tap[Math.round(r.range(0.0009, 0.0062) * SR)] += r.range(0.3, 0.9) * (r() < 0.5 ? -1 : 1);
    filter(tap, coef('lp', 4300, 0.6));
    for (let i = 0; i < 400; i++) out[e][i] += tap[i];
    yield;
    for (const [f, tau, g] of [
      [63, 0.04, 0.013],
      [104, 0.032, 0.014],
      [151, 0.026, 0.014],
    ]) {
      ring(out[e], out[e], 0, n, f, 0, Math.exp(-1 / (tau * SR)), 1, g, 1, 0, e * 0.7);
      yield;
    }
  }
  return unit(out, 0.02);
}
// Normalize the energy: reverb volume then depends only on the send level
const unit = (ch, fade, amount = 1) => {
  let s = 0;
  const n = ch[0].length;
  const f = Math.round(fade * SR);
  for (const c of ch)
    for (let i = 0; i < n; i++) {
      if (i >= n - f) c[i] *= (n - i) / f;
      s += c[i] * c[i];
    }
  return scale(ch, (amount * Math.SQRT2) / Math.sqrt(s));
};

// Pink noise loop (two uncorrelated channels): air conditioning, background noise and gas struts are all filtered from
// it. A warm-up run comes before the recording, so the end joins the start naturally.
function* air() {
  const n = Math.round(4.7 * SR);
  const out = [new Float32Array(n), new Float32Array(n)];
  for (const [ch, seed] of [
    [0, 0x5bd1e995],
    [1, 0x1b873593],
  ]) {
    const S = { a: 0, b: 0, d: 0 };
    for (let i = -16384; i < n; i += 2048) {
      pink(out[ch], i, Math.min(i < 0 ? 0 : n, i + 2048), n, seed, S);
      yield;
    }
  }
  return out;
}
function pink(out, i0, i1, n, seed, S) {
  let { a, b, d } = S;
  for (let i = i0; i < i1; i++) {
    let h = Math.imul((i < 0 ? i + n : i) ^ seed, 0x9e3779b1);
    h ^= h >>> 15;
    h = Math.imul(h, 0x85ebca77);
    h ^= h >>> 13;
    h = Math.imul(h, 0xc2b2ae3d);
    const w = ((h ^ (h >>> 16)) | 0) / 2147483648;
    a = 0.99765 * a + w * 0.099046;
    b = 0.963 * b + w * 0.2965164;
    d = 0.57 * d + w * 1.0526913;
    if (i >= 0) out[i] = (a + b + d + w * 0.1848) * 0.12;
  }
  S.a = a;
  S.b = b;
  S.d = d;
}

// Name → synthesis function. Earlier entries are rendered first (footsteps and doors are needed as soon as the player
// walks in).
export const RECIPES = [
  ['cabin', cabinRoom],
  ['hall', hall],
  ['air', air],
  ...[0, 1, 2, 3, 4, 5, 6, 7].map((i) => ['step' + i, () => step(i, i & 1, false)]),
  ...[0, 1, 2, 3, 4, 5].map((i) => ['run' + i, () => step(i, i & 1, true)]),
  ['handle_out', handleOut],
  ['handle_in', handleIn],
  ['unseal', unseal],
  ['door_top', doorTop],
  ['door_seal', doorSeal],
  ['door_latch', doorLatch],
  ...[0, 1, 2, 3, 4].map((i) => ['cloth' + i, () => cloth(i)]),
  ['sit_land', sitLand],
  ['sit_rise', sitRise],
  ...[0, 1, 2].map((i) => ['leather' + i, () => leather(i)]),
  ['cover_open', coverOpen],
  ['cover_close', coverClose],
  ['btn_start', startButton],
  ...[0, 1, 2].map((i) => ['btn' + i, () => button(i, 1 + (i - 1) * 0.07)]),
  ['btn_soft', () => button(8, 0.72, 0.1)],
  ...[0, 1, 2].map((i) => ['knob' + i, () => knob(i)]),
  ['paddle', paddle],
  ['screen', screenTap],
  ['blink_on', blinkOn],
  ['blink_off', blinkOff],
  ['power_on', powerOn],
  ['power_off', powerOff],
  [
    'chime',
    () =>
      chime(
        [
          [0.004, 659.3, 150, 0.55],
          [0.004, 987.8, 130, 0.25],
          [0.135, 1318.5, 210, 0.5],
        ],
        530,
        0.3,
      ),
  ],
  [
    'mode',
    () =>
      chime(
        [
          [0.004, 587.3, 60, 0.4],
          [0.055, 880, 95, 0.4],
        ],
        531,
        0.22,
      ),
  ],
  ['crank', crank],
  ['ignite', ignite],
  ['stop_tail', stopTail],
  ['shudder', shudder],
  ...[0, 1, 2, 3, 4, 5].map((i) => ['pop' + i, () => pop(i)]),
  ...[0, 1, 2].map((i) => ['cool' + i, () => cool(i)]),
  ['wing', wingMotor],
  ['contactor', contactor],
  ['ui', () => tick(1)],
  ['ui_soft', () => tick(1.5)],
];
