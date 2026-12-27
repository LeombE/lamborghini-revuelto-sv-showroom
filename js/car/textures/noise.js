// Math tools for generating textures. Everything tiles seamlessly; the result is a size × size Float32Array (size must
// be a power of 2).
export const random = (seed) => () => {
  seed = (seed + 0x6d2b79f5) | 0;
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
export const smooth = (a, b, x) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

// Gradient noise: cells = undulations per side; accumulated into out, amplitude about ±amp
export function perlin(size, cells, seed, amp = 1, out = new Float32Array(size * size)) {
  const r = random(seed);
  const gx = new Float32Array(cells * cells);
  const gy = new Float32Array(cells * cells);
  for (let i = 0; i < gx.length; i++) {
    const a = r() * 6.2831853;
    gx[i] = Math.cos(a) * amp * 1.5;
    gy[i] = Math.sin(a) * amp * 1.5;
  }
  const c0 = new Int32Array(size);
  const c1 = new Int32Array(size);
  const t = new Float32Array(size);
  const s = new Float32Array(size);
  for (let i = 0; i < size; i++) {
    const f = (i * cells) / size;
    const k = Math.floor(f);
    const d = f - k;
    c0[i] = k % cells;
    c1[i] = (k + 1) % cells;
    t[i] = d;
    s[i] = d * d * d * (d * (d * 6 - 15) + 10);
  }
  for (let y = 0, o = 0; y < size; y++) {
    const r0 = c0[y] * cells;
    const r1 = c1[y] * cells;
    const ty = t[y];
    const sy = s[y];
    for (let x = 0; x < size; x++, o++) {
      const x0 = c0[x];
      const x1 = c1[x];
      const tx = t[x];
      const sx = s[x];
      const a = r0 + x0;
      const b = r0 + x1;
      const c = r1 + x0;
      const d = r1 + x1;
      const n0 = gx[a] * tx + gy[a] * ty;
      const n1 = gx[b] * (tx - 1) + gy[b] * ty;
      const n2 = gx[c] * tx + gy[c] * (ty - 1);
      const n3 = gx[d] * (tx - 1) + gy[d] * (ty - 1);
      const u = n0 + (n1 - n0) * sx;
      const v = n2 + (n3 - n2) * sx;
      out[o] += u + (v - u) * sy;
    }
  }
  return out;
}

// Cellular noise: one point scattered in each cell. f1/f2 = distance to the nearest/second-nearest point (in cells), id
// = index of the nearest point. warp = position offset (px) that makes the cell shapes irregular.
export function cells(size, n, seed, jitter = 0.9, warp = null) {
  const r = random(seed);
  const px = new Float32Array(n * n);
  const py = new Float32Array(n * n);
  const f1 = new Float32Array(size * size);
  const f2 = new Float32Array(size * size);
  const id = new Uint16Array(size * size);
  const k = n / size;
  for (let i = 0; i < px.length; i++) {
    px[i] = 0.5 + (r() - 0.5) * jitter;
    py[i] = 0.5 + (r() - 0.5) * jitter;
  }
  for (let y = 0, o = 0; y < size; y++)
    for (let x = 0; x < size; x++, o++) {
      const w = warp ? warp[o] : 0;
      const u = (x + w) * k;
      const v = (y - w) * k;
      const cx = Math.floor(u);
      const cy = Math.floor(v);
      const fx = u - cx;
      const fy = v - cy;
      let a = 9;
      let b = 9;
      let best = 0;
      for (let j = -1; j < 2; j++) {
        const row = ((cy + j + n) % n) * n;
        const by = j - fy;
        for (let i = -1; i < 2; i++) {
          const c = row + ((cx + i + n) % n);
          const dx = i + px[c] - fx;
          const dy = by + py[c];
          const d = dx * dx + dy * dy;
          if (d < a) {
            b = a;
            a = d;
            best = c;
          } else if (d < b) b = d;
        }
      }
      f1[o] = Math.sqrt(a);
      f2[o] = Math.sqrt(b);
      id[o] = best;
    }
  return { f1, f2, id };
}

// Stretches white noise into short fibers that follow the direction field angle (suede, nap). len = steps on each side,
// step = px per step.
export function fibres(size, angle, seed, len = 7, step = 1.4) {
  const r = random(seed);
  const n = size * size;
  const m = size - 1;
  const white = new Float32Array(n);
  const out = new Float32Array(n);
  for (let i = 0; i < n; i++) white[i] = r();
  for (let y = 0, o = 0; y < size; y++)
    for (let x = 0; x < size; x++, o++) {
      const a = angle[o];
      const dx = Math.cos(a) * step;
      const dy = Math.sin(a) * step;
      let v = white[o];
      for (let i = 1; i <= len; i++)
        v +=
          white[((y + dy * i + size) & m) * size + ((x + dx * i + size) & m)] +
          white[((y - dy * i + size) & m) * size + ((x - dx * i + size) & m)];
      out[o] = v / (2 * len + 1);
    }
  return out;
}

// Packs into RGBA8: RG = height slope (128 = flat), B and A = extra channels (0..1). h is measured in pixel widths, so
// the slope is the true steepness.
export function pack(size, h, gain, b, a) {
  const px = new Uint8Array(size * size * 4);
  const m = size - 1;
  const q = (v) => (v < 0 ? 0 : v > 1 ? 255 : (v * 255 + 0.5) | 0);
  const s = (v) => {
    v = 128 + v * 127 * gain;
    return v < 1 ? 1 : v > 255 ? 255 : (v + 0.5) | 0;
  };
  for (let y = 0, o = 0; y < size; y++) {
    const up = ((y + 1) & m) * size;
    const dn = ((y + m) & m) * size;
    for (let x = 0; x < size; x++, o++) {
      const i = o * 4;
      const row = y * size;
      px[i] = s((h[row + ((x + 1) & m)] - h[row + ((x + m) & m)]) * 0.5);
      px[i + 1] = s((h[up + x] - h[dn + x]) * 0.5);
      px[i + 2] = q(b ? b[o] : 0.5);
      px[i + 3] = q(a ? a[o] : 0.5);
    }
  }
  return px;
}
