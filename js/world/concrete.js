// Generates the concrete texture in code: a single RGBA texture that tiles seamlessly.
// R = lightness (cloudy mottling, cement skin, fine sand, air holes), G = roughness variation, B and A = x and y of the
// normal
// Pure array math with no dependency on three; 1024×1024 takes about 0.15–0.3 s. Formwork joints, tie holes and large
// water stains are drawn in the shader from wall coordinates (see surfaces.js), so no repetition shows.
export function createConcrete(N = 1024, seed = 7) {
  let s = seed >>> 0;
  const rnd = () => {
    s = (Math.imul(s, 1664525) + 1013904223) >>> 0;
    return s / 4294967296;
  };
  const M = N - 1;
  const wrap = (v, n) => ((v % n) + n) % n;
  // Cubic B-spline noise: the larger the cells, the softer the result. cx and cy are the number of cells across and
  // down; they may differ (which stretches the noise into streaks)
  const noise = (out, cx, cy, amp) => {
    const lat = new Float32Array(cx * cy);
    for (let i = 0; i < lat.length; i++) lat[i] = (rnd() * 2 - 1) * amp;
    const w4 = (t, o, k) => {
      const u = 1 - t;
      o[k] = (u * u * u) / 6;
      o[k + 1] = (3 * t * t * t - 6 * t * t + 4) / 6;
      o[k + 2] = (3 * u * u * u - 6 * u * u + 4) / 6;
      o[k + 3] = (t * t * t) / 6;
    };
    const wx = new Float32Array(N * 4);
    const ix = new Int32Array(N);
    for (let x = 0; x < N; x++) {
      const f = (x * cx) / N;
      const i = Math.floor(f);
      ix[x] = i;
      w4(f - i, wx, x * 4);
    }
    const rows = new Map();
    const row = (j) => {
      j = wrap(j, cy);
      let r = rows.get(j);
      if (!r) {
        r = new Float32Array(N);
        const o = j * cx;
        for (let x = 0; x < N; x++) {
          const i = ix[x];
          const k = x * 4;
          r[x] =
            lat[o + wrap(i - 1, cx)] * wx[k] +
            lat[o + (i % cx)] * wx[k + 1] +
            lat[o + ((i + 1) % cx)] * wx[k + 2] +
            lat[o + ((i + 2) % cx)] * wx[k + 3];
        }
        rows.set(j, r);
        if (rows.size > 8) rows.delete(rows.keys().next().value);
      }
      return r;
    };
    const w = new Float32Array(4);
    for (let y = 0, p = 0; y < N; y++) {
      const f = (y * cy) / N;
      const j = Math.floor(f);
      w4(f - j, w, 0);
      const a = row(j - 1);
      const b = row(j);
      const c = row(j + 1);
      const d = row(j + 2);
      const w0 = w[0];
      const w1 = w[1];
      const w2 = w[2];
      const w3 = w[3];
      for (let x = 0; x < N; x++, p++) out[p] += a[x] * w0 + b[x] * w1 + c[x] * w2 + d[x] * w3;
    }
    return out;
  };
  const F = () => new Float32Array(N * N);
  const smooth = (a, b, v) => {
    const t = Math.min(1, Math.max(0, (v - a) / (b - a)));
    return t * t * (3 - 2 * t);
  };
  // 1. Cloudy base tone: low-frequency noise warped by another set of noise, for the look of troweled concrete and
  //    flowing slurry
  const base = F();
  const wa = F();
  const wb = F();
  for (const [c, a] of [
    [4, 0.42],
    [9, 0.62],
    [19, 0.74],
    [37, 0.66],
    [75, 0.52],
    [151, 0.4],
  ])
    noise(base, c, c, a * 1.7);
  for (const [c, a] of [
    [5, 0.8],
    [11, 0.7],
    [27, 0.45],
  ]) {
    noise(wa, c, c, a);
    noise(wb, c, c, a);
  }
  const cloud = F();
  const wk = N * 0.034;
  for (let y = 0, p = 0; y < N; y++)
    for (let x = 0; x < N; x++, p++) cloud[p] = base[((y + wb[p] * wk) & M) * N + ((x + wa[p] * wk) & M)];
  // 2. Fine grain and relief
  const grain = F();
  const relief = F();
  for (const [d, a] of [
    [8, 0.5],
    [4, 0.8],
    [2, 1],
  ])
    noise(grain, N / d, N / d, a);
  for (const [c, a] of [
    [7, 5],
    [17, 2.6],
    [41, 1.3],
    [N / 12, 0.42],
    [N / 6, 0.3],
    [N / 3, 0.22],
  ])
    noise(relief, Math.round(c), Math.round(c), a);
  // 3. Cement skin: a thin, lighter film with ragged edges
  const tone = F();
  const rough = F();
  for (let p = 0; p < N * N; p++) {
    const c = cloud[p];
    const g = grain[p];
    const skin = smooth(0.05, 0.4, c + g * 0.13);
    const pit = smooth(0.3, 0.85, -c + g * 0.22);
    tone[p] = c * 0.13 + skin * 0.085 - pit * 0.075 + g * 0.05;
    rough[p] = 0.5 - skin * 0.2 + pit * 0.16 + g * 0.07 + c * 0.05;
    relief[p] += skin * 0.8 + g * 0.42;
  }
  // 4. Air holes: small pits of varying size, crisp at the rim and dark inside
  const k = N / 1024;
  const stamp = (cx, cy, rx, ry, depth, dark) => {
    const R = Math.ceil(Math.max(rx, ry) + 1.5);
    for (let y = -R; y <= R; y++)
      for (let x = -R; x <= R; x++) {
        const d = Math.hypot((x - (cx % 1)) / rx, (y - (cy % 1)) / ry);
        const v = 1 - smooth(0.55, 1.15, d);
        if (v <= 0) continue;
        const p = ((Math.floor(cy) + y) & M) * N + ((Math.floor(cx) + x) & M);
        relief[p] -= v * depth;
        tone[p] -= v * dark;
        rough[p] += v * 0.3;
      }
  };
  for (let i = 0; i < 560; i++) {
    const r = (0.55 + 2.7 * rnd() ** 7) * k;
    const e = 0.7 + rnd() * 0.6;
    stamp(rnd() * N, rnd() * N, r * e, r / e, 0.5 + (0.8 * r) / k, 0.08 + 0.14 * rnd());
  }
  for (let i = 0; i < 26; i++) {
    const x = rnd() * N;
    const y = rnd() * N;
    for (let j = 0, n = 3 + rnd() * 9; j < n; j++) {
      const r = (0.6 + 1.7 * rnd() ** 2) * k;
      stamp(x + (rnd() - 0.5) * 34 * k, y + (rnd() - 0.5) * 22 * k, r, r, 0.9, 0.13);
    }
  }
  // 5. Fine scratches
  for (let i = 0; i < 90; i++) {
    let x = rnd() * N;
    let y = rnd() * N;
    let a = rnd() * 6.283;
    const n = (30 + 260 * rnd() ** 3) * k;
    const v = (rnd() - 0.42) * 0.1;
    const da = (rnd() - 0.5) * 0.012;
    for (let j = 0; j < n; j++) {
      x += Math.cos(a);
      y += Math.sin(a);
      a += da;
      const f = Math.sin((j / n) * 3.1416);
      const p = (y & M) * N + (x & M);
      tone[p] += v * f;
      rough[p] += 0.1 * f;
      relief[p] -= 0.25 * f;
    }
  }
  // 6. Convert height to normals and write the 8-bit texture
  const out = new Uint8Array(N * N * 4);
  const ns = 0.21 / k ** 0;
  let mean = 0;
  for (let p = 0; p < N * N; p++) mean += tone[p];
  mean /= N * N;
  for (let y = 0, p = 0; y < N; y++) {
    const yu = ((y + 1) & M) * N;
    const yd = ((y - 1) & M) * N;
    const y0 = y * N;
    for (let x = 0; x < N; x++, p++) {
      const nx = (relief[y0 + ((x - 1) & M)] - relief[y0 + ((x + 1) & M)]) * ns;
      const ny = (relief[yd + x] - relief[yu + x]) * ns;
      const q = p * 4;
      out[q] = Math.max(0, Math.min(255, (0.5 + tone[p] - mean) * 255));
      out[q + 1] = Math.max(0, Math.min(255, rough[p] * 255));
      out[q + 2] = Math.max(0, Math.min(255, (nx * 0.5 + 0.5) * 255));
      out[q + 3] = Math.max(0, Math.min(255, (ny * 0.5 + 0.5) * 255));
    }
  }
  return { size: N, data: out };
}
