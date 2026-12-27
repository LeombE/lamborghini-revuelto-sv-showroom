// Offline V12 synthesis: 12 cylinders actually blow into an exhaust system in firing order, the pressure waves bounce
// back and forth in the pipes, and what leaves the tailpipes is the exhaust sound.
// Built from digital waveguides (each pipe section = two delay lines, one per direction). Each loop has one fixed
// engine speed, and its end joins its start exactly. Everything is pure computation and yields after every small step.
import { SR, NOISE, rng, clamp, lerp, coef, filter, loudness, scale } from './dsp.js';

// Firing order 1-12-4-9-2-11-6-7-3-10-5-8: the two banks fire alternately, one cylinder every 60° of crank rotation.
// Below, "firing slots" are numbered j = 0..11: the parity of j gives the bank, and every other slot within a bank
// gives three cylinders exactly 240° apart, which feed the same 3-into-1 collector.
const CYL = [1, 12, 4, 9, 2, 11, 6, 7, 3, 10, 5, 8];
// Small inherent differences between the cylinders (shared by all clips, so that clips at different engine speeds line
// up)
const TRAIT = (() => {
  const r = rng(631);
  return CYL.map((c) => ({
    amp: r.gauss() * 0.03,
    deg: r.gauss() * 0.6,
    len: 1 + r.gauss() * 0.009 + (((c - 1) % 6) - 2.5) * 0.002,
  }));
})();

// 256 cells per delay line (5.3 ms, about 3 m of pipe) is enough
const N = 256;
const M = N - 1;
const LINES = 22;
// Exhaust pulse table: the 256° of crank angle after the exhaust valve opens, one entry per 0.25°
const TN = 1024;
const SPAN = 256;
const TS = TN / SPAN;
// Yield after this many samples (the JS engine is still cold right after page load; bigger steps would drop frames)
const STEP = 128;

// Gas flow after the exhaust valve opens: first a steep spike as the high-pressure gas bursts out, then a gentle swell
// as the piston pushes upward.
// At high load the wavefront piles up into a near shock wave that rises in only ~0.1 ms; at idle the flow is weak, the
// rise slow and the spike small, and it may even suck back a little first.
function pulseTable(rpm, load, riseMs) {
  const rise = Math.max(1.2, (riseMs ?? lerp(0.75, 0.1, Math.sqrt(load))) * rpm * 0.006);
  const fall = lerp(24, 34, clamp((rpm - 900) / 8400, 0, 1));
  const t = new Float32Array(TN + 2);
  const lift = new Float32Array(TN + 2);
  for (let i = 0; i < TN; i++) {
    const a = i / TS;
    const push = a > 44 ? Math.sin((Math.PI * (a - 44)) / (SPAN - 44)) ** 2 : 0;
    const fade = Math.min(1, (SPAN - a) / 12);
    t[i] =
      (lerp(0.34, 1, load) * (1 - Math.exp(-((a / rise) ** 2))) * Math.exp(-a / fall) +
        lerp(0.26, 0.24, load) * push -
        (1 - load) * 0.1 * Math.exp(-(((a - 7) / 5) ** 2))) *
      fade;
    // Near-total reflection while the exhaust valve is closed; while it is open, the cylinder absorbs part of the wave
    lift[i] = 0.9 - 0.42 * Math.sin((Math.PI * a) / SPAN) ** 0.8;
  }
  lift[TN] = lift[TN + 1] = 0.9;
  return [t, lift];
}

// A dual exhaust system. opt = {
//      frames, loop, cycles,      clip length (samples); with loop, frames must span exactly
//                                 cycles engine cycles (see loopSize)
//      rpm, load,                 engine speed (a number, or a function time → rpm), load 0..1
//      fire(j, k),                optional: strength multiplier for firing slot j in cycle k
//                                 (used for starting, misfires and stopping)
//      jitter, wobble, spread,    firing time jitter (degrees), strength jitter per firing,
//                                 multiplier for the inherent cylinder differences
//      seed }
//    Returns two channels: left bank tailpipe, right bank tailpipe
export function* exhaust(opt) {
  const {
    frames,
    loop = true,
    load = 1,
    fire = null,
    jitter = 0.4,
    wobble = 0.03,
    spread = 1,
    seed = 1,
    warm = loop ? 5120 : 0,
    hiss = 1,
  } = opt;
  const rpmAt = typeof opt.rpm === 'function' ? opt.rpm : null;
  const r = rng(seed);
  // Engine speed curve, one entry per 64 samples
  const speed = new Float64Array(rpmAt ? (frames >> 6) + 3 : 1);
  let turned = 0;
  if (rpmAt)
    for (let i = 0; i < speed.length; i++) {
      speed[i] = (rpmAt((i << 6) / SR) * 6) / SR;
      turned += speed[i] * 64;
    }
  const cycles = loop ? opt.cycles : Math.ceil((rpmAt ? turned : (opt.rpm * 6 * frames) / SR) / 720) + 2;
  const rpm0 = rpmAt ? rpmAt(0) : loop ? (cycles * 120 * SR) / frames : opt.rpm;
  const ref = opt.shapeRpm ?? rpm0;
  // Speed of sound: the hotter, the faster
  const heat = clamp(load * 0.75 + ref / 24000, 0, 1);
  const c1 = lerp(500, 650, heat);
  const c2 = lerp(455, 590, heat);
  const cells = (m, c) => clamp(Math.round((m / c) * SR), 2, N - 30);
  // Pipe lengths (m): primaries ~0.56; the two secondaries of a bank differ slightly, as do the left and right main
  // pipes. That bit of asymmetry leaves a "chorus" component at 1.5 and 3 times engine speed; if they differ too much,
  // high rpm turns from a "scream" into a "coarse roar".
  const D = new Int32Array(LINES);
  const SEC = [0.287, 0.301, 0.29, 0.298];
  const MAIN = [0.61, 0.65];
  const BOX = [0.295, 0.274];
  const TAIL = [0.275, 0.304];
  for (let j = 0; j < 12; j++) D[j] = cells(0.56 * TRAIT[j].len, c1);
  for (let k = 0; k < 4; k++) D[12 + k] = cells(SEC[k], c1);
  for (let b = 0; b < 2; b++) {
    D[16 + b] = cells(MAIN[b], c2);
    D[18 + b] = cells(BOX[b], c2);
    D[20 + b] = cells(TAIL[b], c2);
  }
  // Strength and timing of each firing: inherent difference + random jitter. All of it is computed into arrays first,
  // so the hot loop only does table lookups.
  const evA = new Float64Array(cycles * 12);
  const evD = new Float64Array(cycles * 12);
  for (let i = 0; i < cycles * 12; i++) {
    const t = TRAIT[i % 12];
    evA[i] = Math.max(0.1, (1 + r.gauss() * wobble) * (1 + t.amp * spread)) * (fire ? fire(i % 12, (i / 12) | 0) : 1);
    evD[i] = r.gauss() * jitter + t.deg * spread + 60 * (i % 12);
  }
  const [tab, lift] = pulseTable(ref, load, opt.rise);
  const open = clamp((ref - 1500) / 5000, 0, 1) * load;
  const S = {
    frames,
    wrap: loop ? frames : 65536,
    cycles,
    tab,
    lift,
    D,
    evA,
    evD,
    speed,
    vary: !!rpmAt,
    step: (rpm0 * 6) / SR,
    load,
    open,
    hiss,
    noise: (r() * 65536) | 0,
    theta: -warm * rpm0 * (6 / SR),
    fw: new Float32Array(LINES * N),
    bw: new Float32Array(LINES * N),
    lp: new Float64Array(LINES * 2),
    tail: new Float64Array(4),
    ang: new Float64Array(12),
    amp: new Float64Array(12),
    next: new Float64Array(12),
    cyc: new Int32Array(12),
    out: [new Float32Array(frames), new Float32Array(frames)],
  };
  const id = (j, k) => (((k % cycles) + cycles) % cycles) * 12 + j;
  const at = (j, k) => evD[id(j, k)] + 720 * k;
  for (let j = 0; j < 12; j++) {
    let k = Math.floor((S.theta - 60 * j) / 720) + 1;
    while (at(j, k) > S.theta) k--;
    S.cyc[j] = k;
    S.amp[j] = loop ? evA[id(j, k)] : 0;
    S.ang[j] = S.theta - at(j, k);
    S.next[j] = at(j, k + 1);
  }
  for (let n = -warm; n < frames; n += STEP) {
    blow(S, n, Math.min(frames, n + STEP));
    yield;
  }
  return S.out;
}

// Hot loop: compute from sample n0 to sample n1
function blow(S, n0, n1) {
  const { tab, lift, D, fw, bw, lp, tail, ang, amp, next, cyc, evA, evD, speed, vary, cycles, load, open, hiss, wrap } =
    S;
  const outA = S.out[0];
  const outB = S.out[1];
  const F = lp.subarray(0, LINES);
  const B = lp.subarray(LINES);
  // Cross-sectional areas: primary, secondary, main pipe, muffler, tailpipe
  const A1 = 1;
  const A2 = 2.1;
  const A3 = 3.2;
  const A4 = lerp(9, 6, load);
  const A5 = 3.0;
  const j1 = 2 / (3 * A1 + A2);
  const j2 = 2 / (2 * A2 + A3);
  const j3 = 2 / (A3 + A4);
  const j4 = 2 / (A4 + A5);
  const kp = 0.56;
  const ks = 0.66;
  const km = lerp(0.42, 0.8, open);
  const kx = lerp(0.3, 0.72, open);
  const cat = lerp(0.7, 0.82, load);
  const cross = 0.28;
  const steep = 40 * load;
  const gust = hiss * lerp(0.1, 0.04, open);
  const spit = hiss * 0.012;
  const noise = S.noise;
  const still = (180 * 6) / SR;
  let gate = 1;
  let theta = S.theta;
  let dA = S.step;
  let pA = tail[0];
  let hA = tail[1];
  let pB = tail[2];
  let hB = tail[3];
  for (let n = n0; n < n1; n++) {
    if (vary) {
      const i = n >> 6;
      const f = (n & 63) / 64;
      dA = speed[i] + f * (speed[i + 1] - speed[i]);
      gate = dA < still ? dA / still : 1;
    }
    theta += dA;
    const w = n & M;
    let flowA = 0;
    let flowB = 0;
    for (let j = 0; j < 12; j++) {
      let a = ang[j] + dA;
      if (theta >= next[j]) {
        const k = ++cyc[j];
        let m = k % cycles;
        if (m < 0) m += cycles;
        amp[j] = evA[m * 12 + j];
        a = theta - next[j];
        m = m + 1 === cycles ? 0 : m + 1;
        next[j] = evD[m * 12 + j] + 720 * (k + 1);
      }
      ang[j] = a;
      const L = j << 8;
      const back = bw[L + ((n - D[j]) & M)];
      if (a < SPAN) {
        const x = a * TS;
        const i = x | 0;
        const t = tab[i];
        const e = (t + (x - i) * (tab[i + 1] - t)) * amp[j] * gate;
        if (j & 1) flowB += e;
        else flowA += e;
        fw[L + w] = e + back * lift[i];
      } else fw[L + w] = back * 0.9;
    }
    const ni = ((n < 0 ? n + wrap : n) + noise) & 65535;
    // 3-into-1 collector: three primaries merge into one secondary. The faster the flow, the louder the hiss.
    for (let k = 0; k < 4; k++) {
      const x = ((k & 1) << 1) + (k >> 1);
      const y = x + 4;
      const z = x + 8;
      const s = 12 + k;
      const flow = k < 2 ? flowA : flowB;
      const fx = (F[x] += kp * (fw[(x << 8) + ((n - D[x]) & M)] - F[x]));
      const fy = (F[y] += kp * (fw[(y << 8) + ((n - D[y]) & M)] - F[y]));
      const fz = (F[z] += kp * (fw[(z << 8) + ((n - D[z]) & M)] - F[z]));
      const b = bw[(s << 8) + ((n - D[s]) & M)];
      const p = j1 * (A1 * (fx + fy + fz) + A2 * b);
      bw[(x << 8) + w] = p - fx;
      bw[(y << 8) + w] = p - fy;
      bw[(z << 8) + w] = p - fz;
      fw[(s << 8) + w] = p - b + NOISE[(ni + k * 9973) & 65535] * gust * (flow < 0 ? -flow : flow) * flow;
    }
    // The two secondaries of each bank merge into its main pipe; part of the energy is lost in the three-way catalytic
    // converter
    for (let b = 0; b < 2; b++) {
      const s = 12 + b * 2;
      const u = s + 1;
      const m = 16 + b;
      const f1 = (F[s] += ks * (fw[(s << 8) + ((n - D[s]) & M)] - F[s]));
      const f2 = (F[u] += ks * (fw[(u << 8) + ((n - D[u]) & M)] - F[u]));
      const bk = cat * (B[m] += km * (bw[(m << 8) + ((n - D[m]) & M)] - B[m]));
      const p = j2 * (A2 * (f1 + f2) + A3 * bk);
      bw[(s << 8) + w] = p - f1;
      bw[(u << 8) + w] = p - f2;
      fw[(m << 8) + w] = cat * (p - bk);
    }
    // Main pipe: higher pressure travels faster, so the wavefront keeps getting steeper (the same reason brass
    // instruments sound "brighter" when played loudly). This is where the tearing edge at high rpm and high load comes
    // from.
    const d0 = D[16];
    const d1 = D[17];
    const s0 = d0 - clamp(steep * fw[4096 + ((n - d0) & M)], -26, 26);
    const s1 = d1 - clamp(steep * fw[4352 + ((n - d1) & M)], -26, 26);
    const i0 = s0 | 0;
    const i1 = s1 | 0;
    const v0 = fw[4096 + ((n - i0) & M)];
    const v1 = fw[4352 + ((n - i1) & M)];
    const g0 = v0 + (s0 - i0) * (fw[4096 + ((n - i0 - 1) & M)] - v0);
    const g1 = v1 + (s1 - i1) * (fw[4352 + ((n - i1 - 1) & M)] - v1);
    for (let b = 0; b < 2; b++) {
      // Left-right crossover → muffler → tailpipe
      const m = 16 + b;
      const x = 18 + b;
      const t = 20 + b;
      const X = x << 8;
      const T = t << 8;
      const f = (F[m] += km * ((b ? g1 + cross * (g0 - g1) : g0 + cross * (g1 - g0)) - F[m]));
      const bx = (B[x] += kx * (bw[X + ((n - D[x]) & M)] - B[x]));
      const p = j3 * (A3 * f + A4 * bx);
      bw[(m << 8) + w] = p - f;
      fw[X + w] = (p - bx) * 0.9;
      const fx = (F[x] += kx * (fw[X + ((n - D[x]) & M)] - F[x]));
      const bt = bw[T + ((n - D[t]) & M)];
      const pt = j4 * (A4 * fx + A5 * bt);
      bw[X + w] = (pt - fx) * 0.9;
      fw[T + w] = pt - bt;
      // Tailpipe opening: low frequencies reflect back, high frequencies radiate straight out
      const o = fw[T + ((n - D[t]) & M)];
      const q = (F[t] += 0.3 * (o - F[t]));
      bw[T + w] = -0.82 * q;
      const v = o + 0.82 * q;
      const air = v + NOISE[(ni + 7919 * (b + 1)) & 65535] * spit * (v < 0 ? -v : v);
      if (b) {
        hB = 0.955 * (hB + air - pB);
        pB = air;
        if (n >= 0) outB[n] = hB;
      } else {
        hA = 0.955 * (hA + air - pA);
        pA = air;
        if (n >= 0) outA[n] = hA;
      }
    }
  }
  S.theta = theta;
  tail[0] = pA;
  tail[1] = hA;
  tail[2] = pB;
  tail[3] = hB;
}

// Number of samples a loop needs at a fixed engine speed: a whole number of engine cycles (one cycle = two crank
// revolutions)
export function loopSize(rpm, seconds) {
  const cycles = Math.max(4, Math.round((seconds * rpm) / 120));
  const frames = Math.round((cycles * 120 * SR) / rpm);
  return { cycles, frames, rpm: (cycles * 120 * SR) / frames };
}

// Engine bay side: induction noise of the left and right intakes + mechanical noise of the valves, injectors and
// chains. Returns three channels: left intake, right intake, mechanical.
//    Uses the same crank angle as the exhaust, so the two can loop in exact alignment.
// [resonant frequency, Q, strength]
const INTAKE = [
  [128, 2.2, 1.0],
  [268, 4.5, 0.9],
  [525, 5.5, 0.75],
  [840, 5, 0.5],
  [1420, 4, 0.32],
];
const METAL = [
  [1180, 9, 0.7],
  [2150, 12, 1],
  [3480, 14, 0.9],
  [5200, 12, 0.7],
  [7900, 9, 0.5],
];
export function* bay({ frames, cycles, seed = 1, warm = 4096 }) {
  const dA = (720 * cycles) / frames;
  const r = rng(seed);
  const out = [0, 1, 2].map(() => new Float32Array(frames));
  const flow = [new Float32Array(frames), new Float32Array(frames)];
  const ticks = new Float32Array(frames);
  // Induction: for the ~230° that the intake valve is open, the cylinder draws air out of the intake tract; when the
  // valve closes, the flow hits a wall and a small pulse bounces back, which makes the tract resonate
  const T = 1024;
  const suck = new Float32Array(T + 2);
  for (let i = 0; i <= T; i++) {
    const a = i / 4;
    suck[i] = (a < 230 ? -(Math.sin((Math.PI * a) / 230) ** 2) : 0) + 1.1 * Math.exp(-(((a - 236) / 7) ** 2));
  }
  const at = (deg) => Math.round(((((deg / 720) % cycles) + cycles) % cycles) * (frames / cycles)) % frames;
  const hit = (deg, a) => {
    const n = at(deg);
    ticks[n] += a;
    ticks[(n + 1) % frames] -= a * 0.6;
  };
  for (let k = 0; k < cycles; k++) {
    for (let j = 0; j < 12; j++) {
      const b = 720 * k + 60 * j;
      splat(
        flow[j & 1],
        suck,
        at(b + 366 + TRAIT[j].deg * 3),
        dA * 4,
        (1 + r.gauss() * 0.05) * (1 + TRAIT[j].amp * 2.4),
        T,
      );
      // Exhaust valve seating, intake valve seating, injector
      hit(b + 262 + r.gauss() * 1.2, 0.8 * r.range(0.6, 1.3));
      hit(b + 596 + r.gauss() * 1.2, r.range(0.6, 1.4));
      hit(b + 480 + r.gauss() * 2, 0.55 * r.range(0.3, 1.6));
    }
    if ((k & 3) === 0) yield;
  }
  const pack = (list, k) =>
    Float64Array.from(
      list.flatMap(([f, q, g]) => {
        const c = coef('bp', f * k, q);
        return [c[0], c[2], c[3], c[4], g];
      }),
    );
  const h = coef('bp', 1500, 0.55);
  const w = (2 * Math.PI * cycles * 2) / frames;
  const S = {
    frames,
    flow,
    ticks,
    out,
    kA: pack(INTAKE, 1),
    kB: pack(INTAKE, 0.955),
    kM: pack(METAL, 1),
    h,
    z: new Float64Array(34),
    noise: (r() * 65536) | 0,
    w1: w * 23,
    w2: w * 31.5,
    w0: w,
  };
  for (let n = -warm; n < frames; n += STEP * 2) {
    breathe(S, n, Math.min(n < 0 ? 0 : frames, n + STEP * 2));
    yield;
  }
  return out;
}
// Add one pulse to a loop, wrapping past the end back to the start
function splat(out, tab, n0, step, a, T) {
  const N = out.length;
  for (let x = 0, n = n0; x < T; x += step) {
    const i = x | 0;
    out[n] += a * (tab[i] + (x - i) * (tab[i + 1] - tab[i]));
    if (++n === N) n = 0;
  }
}
// Five parallel resonators
function reson(k, z, o, x) {
  let y = 0;
  for (let i = 0, c = 0; i < 10; i += 2, c += 5) {
    const v = k[c] * x + z[o + i];
    z[o + i] = z[o + i + 1] - k[c + 2] * v;
    z[o + i + 1] = k[c + 1] * x - k[c + 3] * v;
    y += v * k[c + 4];
  }
  return y;
}
function breathe(S, n0, n1) {
  const { frames, ticks, kA, kB, kM, h, z, noise, w0, w1, w2 } = S;
  const [fa, fb] = S.flow;
  const [oA, oB, oM] = S.out;
  const h0 = h[0];
  const h2 = h[2];
  const h3 = h[3];
  const h4 = h[4];
  for (let n = n0; n < n1; n++) {
    const m = n < 0 ? n + frames : n;
    const fA = fa[m];
    const fB = fb[m];
    const x = NOISE[(m + noise) & 65535];
    const x2 = NOISE[(m + noise + 20011) & 65535];
    const hA = h0 * x + z[30];
    z[30] = z[31] - h3 * hA;
    z[31] = h2 * x - h4 * hA;
    const hB = h0 * x2 + z[32];
    z[32] = z[33] - h3 * hB;
    z[33] = h2 * x2 - h4 * hB;
    const a = reson(kA, z, 0, fA + hA * 0.5 * (0.3 - fA));
    const b = reson(kB, z, 10, fB + hB * 0.5 * (0.3 - fB));
    const c = reson(kM, z, 20, ticks[m] + x * 0.012);
    if (n >= 0) {
      oA[n] = a + hA * 0.1 * (0.3 - fA);
      oB[n] = b + hB * 0.1 * (0.3 - fB);
      oM[n] = c + 0.01 * Math.sin(w1 * n) + 0.006 * Math.sin(w2 * n + 0.4 * Math.sin(w0 * n));
    }
  }
}

// List of loops: three layers × a number of engine speeds. on = exhaust on throttle, off = exhaust off throttle and at
// idle, bay = engine bay.
//    Low speeds have long clips (idle must not sound repetitive). In the `on` layer the high speeds are spaced tightly:
//    little pitch shifting, so the formants do not move with it.
//    The first few are rendered first: if the user is quick, a sparse set is already usable, and the gaps are filled in
//    later.
const POINTS = {
  on: [
    [900, 1.0],
    [1350, 1.0],
    [2000, 1.0],
    [2800, 0.9],
    [3700, 0.8],
    [4700, 0.75],
    [5700, 0.75],
    [6700, 0.75],
    [7700, 0.75],
    [8700, 0.75],
    [9700, 0.75],
  ],
  off: [
    [620, 1.2],
    [800, 1.4],
    [960, 2.5],
    [1300, 1.2],
    [1900, 1.0],
    [2800, 0.9],
    [4000, 0.75],
    [5600, 0.75],
    [7400, 0.75],
    [9500, 0.75],
  ],
  bay: [
    [800, 1.2],
    [1000, 1.8],
    [1700, 1.0],
    [2900, 0.8],
    [4700, 0.75],
    [7000, 0.75],
    [9500, 0.75],
  ],
};
const FIRST = ['off960', 'bay1000', 'on2000', 'off2800', 'on4700', 'on8700', 'off5600', 'bay4700'];
export const LOOPS = Object.entries(POINTS)
  .flatMap(([set, list]) => list.map(([rpm, sec]) => ({ name: set + rpm, set, rpm, sec })))
  .sort((a, b) => {
    const i = FIRST.indexOf(a.name);
    const j = FIRST.indexOf(b.name);
    return (i < 0 ? 99 : i) - (j < 0 ? 99 : j);
  });

// Render one loop and normalize its loudness to -20 (the real loudness curve is applied at run time from engine speed
// and load, so the level does not jump up and down during an rpm sweep)
export function* cookLoop({ set, rpm, sec }) {
  const size = loopSize(rpm, sec);
  const hi = clamp((rpm - 1500) / 6500, 0, 1);
  let ch;
  if (set === 'bay') ch = yield* bay({ ...size, seed: rpm * 3 + 1 });
  else {
    // Idle: small-throttle combustion, each firing slightly different in strength and timing; this gives idle its
    // "grain"
    const idle = set === 'off' && rpm < 1500;
    ch = yield* exhaust({
      ...size,
      load: set === 'on' ? 1 : idle ? 0.2 : 0,
      jitter: idle ? 1.8 : lerp(0.8, 0.35, hi),
      wobble: idle ? 0.14 : set === 'on' ? lerp(0.05, 0.025, hi) : 0.06,
      spread: idle ? 4.6 : set === 'on' ? 1.2 : 1.8,
      seed: rpm * 7 + (set === 'on' ? 1 : 2),
    });
    const eq =
      set === 'on'
        ? [coef('hs', 2100, 0.6, lerp(2, 7, hi)), coef('ls', 210, 0.6, lerp(3.5, 1.5, hi))]
        : idle
          ? [coef('pk', 520, 0.45, 5), coef('hs', 2000, 0.6, 5)]
          : [coef('hs', 2600, 0.6, 2), coef('ls', 170, 0.6, 1.5)];
    for (const k of eq)
      for (const c of ch) {
        filter(c, k, true);
        yield;
      }
  }
  for (const part of set === 'bay' ? [[ch[0], ch[1]], [ch[2]]] : [ch]) {
    scale(part, 10 ** ((-20 - loudness(part)) / 20));
    yield;
  }
  return { chans: ch, rpm: size.rpm };
}
