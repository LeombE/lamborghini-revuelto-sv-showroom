// Detail textures for the materials, all generated in code. Each is created on first use; the test quality level
// creates none.
// Convention: mm = how many mm one texture tile covers; RG = height slope (except weave), B = relief/shading, A = tone
// variation.
import * as THREE from 'three';
import { cells, fibres, pack, perlin, random, smooth } from './noise.js';

const clamp = (v) => (v < 0 ? 0 : v > 1 ? 1 : v);
const MAKERS = {
  // General-purpose noise: RG smooth undulation (orange peel, nap direction), B large mottling, A fine grain
  noise: {
    size: 256,
    mm: 100,
    make(S) {
      const h = perlin(S, 13, 11, 3.2);
      perlin(S, 29, 12, 0.9, h);
      const b = perlin(S, 4, 13, 0.34);
      perlin(S, 9, 14, 0.22, b);
      perlin(S, 21, 15, 0.12, b);
      perlin(S, 50, 16, 0.06, b);
      const r = random(17);
      const w = Float32Array.from({ length: S * S }, r);
      const a = new Float32Array(S * S);
      const m = S - 1;
      for (let y = 0, o = 0; y < S; y++)
        for (let x = 0; x < S; x++, o++)
          a[o] =
            0.5 +
            ((w[o] + w[y * S + ((x + 1) & m)] + w[((y + 1) & m) * S + x] + w[((y + 1) & m) * S + ((x + 1) & m)]) / 4 -
              0.5) *
              1.5;
      return pack(
        S,
        h,
        1.15,
        b.map((v) => 0.5 + v),
        a,
      );
    },
  },
  // Leather: small irregular grains + shallow grooves + pores. One grain is about 1.1 mm.
  leather: {
    size: 512,
    mm: 64,
    make(S) {
      const w = perlin(S, 9, 21, 7);
      perlin(S, 23, 22, 3, w);
      const c = cells(S, 58, 23, 0.95, w);
      const r = random(24);
      const tone = Float32Array.from({ length: 58 * 58 }, r);
      const n = S * S;
      const h = perlin(S, 70, 25, 0.35);
      const b = new Float32Array(n);
      const a = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        const e = c.f2[i] - c.f1[i];
        const k = smooth(0.02, 0.34, e);
        const t = tone[c.id[i]];
        h[i] += k * (1.1 + t * 0.7) - c.f1[i] * c.f1[i] * 0.5;
        b[i] = k;
        a[i] = clamp(0.5 + (t - 0.5) * 0.7 + (k - 0.8) * 0.2);
      }
      return pack(S, h, 1.5, b, a);
    },
  },
  // Suede: short fibers lying with the nap + clumps. The fibers are about 2 mm long and their direction changes slowly.
  suede: {
    size: 512,
    mm: 64,
    make(S) {
      const ang = perlin(S, 3, 31, 1.5);
      perlin(S, 7, 32, 0.7, ang);
      for (let i = 0; i < ang.length; i++) ang[i] += 1.4;
      const f = fibres(S, ang, 33, 5, 1.4);
      const n = S * S;
      const clump = perlin(S, 34, 34, 0.5);
      perlin(S, 75, 35, 0.4, clump);
      const h = new Float32Array(n);
      const b = new Float32Array(n);
      const a = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        const v = (f[i] - 0.5) * 4.2;
        h[i] = v * 1.1 + clump[i] * 1.6;
        b[i] = clamp(0.5 + v * 0.42 + clump[i] * 0.22);
        a[i] = clamp(0.5 + clump[i] * 0.55 + v * 0.12);
      }
      return pack(S, h, 1.0, b, a);
    },
  },
  // 2×2 twill carbon fiber: 16 tows of 2 mm each. R = which set of fibers is on top (1 vertical, 0 horizontal), G/B =
  // slope
  // along u/v, A = light and dark (gaps between tows, filament streaks).
  weave: {
    size: 512,
    mm: 32,
    make(S) {
      const N = 16;
      const T = S / N;
      const r = random(41);
      const px = new Uint8Array(S * S * 4);
      const q = (v) => Math.max(1, Math.min(255, 128 + v * 254)) | 0;
      const streak = [];
      const tone = [];
      const bend = [];
      for (let k = 0; k < N * 2; k++) {
        const s = new Float32Array(T);
        let v = 0;
        for (let i = 0; i < T; i++) {
          v = v * 0.45 + (r() - 0.5) * 1.1;
          s[i] = v;
        }
        streak.push(s);
        tone.push(0.9 + r() * 0.2);
        bend.push((r() - 0.5) * 0.05);
      }
      for (let y = 0, o = 0; y < S; y++)
        for (let x = 0; x < S; x++, o += 4) {
          const i = (x / T) | 0;
          const j = (y / T) | 0;
          const fx = x % T;
          const fy = y % T;
          const k = (i - j + N) & 3;
          const up = k < 2;
          const tow = up ? i : N + j;
          const a = (up ? fx : fy) + 0.5;
          const c = (a / T) * 2 - 1;
          const t = up ? 1 - k + (fy + 0.5) / T - 1 : k - 2 + (fx + 0.5) / T - 1;
          const at = Math.abs(t);
          const ac = Math.abs(c);
          const along = -Math.sign(t) * (0.34 * at ** 3.2 + 0.05 * at) + bend[tow] * 0.4;
          const across = -Math.sign(c) * 0.24 * ac ** 3 + bend[tow];
          const st = streak[tow][a | 0];
          const s = clamp(
            (0.8 + st * 0.22) * tone[tow] * (1 - 0.6 * smooth(0.84, 1, ac)) * (1 - 0.4 * smooth(0.9, 1, at)),
          );
          px[o] = up ? 255 : 0;
          px[o + 1] = q(up ? across + st * 0.05 : along);
          px[o + 2] = q(up ? along : across + st * 0.05);
          px[o + 3] = s * 255;
        }
      return px;
    },
  },
  // Carpet: tufts of short pile, about 2.4 mm each
  carpet: {
    size: 256,
    mm: 48,
    make(S) {
      const w = perlin(S, 12, 51, 3);
      const c = cells(S, 20, 52, 0.95, w);
      const r = random(53);
      const tone = Float32Array.from({ length: 400 }, r);
      const n = S * S;
      const h = perlin(S, 64, 54, 0.9);
      const b = new Float32Array(n);
      const a = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        const d = clamp(1 - c.f1[i] * c.f1[i] * 1.25);
        const t = tone[c.id[i]];
        b[i] = clamp(d * 0.75 + 0.2 + h[i] * 0.2);
        a[i] = clamp(0.25 + t * 0.5 + h[i] * 0.3);
        h[i] = h[i] * 1.2 + d * 4 + t * 1.2;
      }
      return pack(S, h, 0.8, b, a);
    },
  },
  // Seat belt: fine crosswise ribs (1.2 mm) + alternating light and dark lengthwise bands, with the light bands in the
  // middle and along both edges (photo 13). u runs across the belt, 0 on the centerline; v runs along it.
  belt: {
    size: 256,
    mm: 19.2,
    make(S) {
      const n = S * S;
      const h = new Float32Array(n);
      const b = new Float32Array(n);
      const a = new Float32Array(n);
      const f = perlin(S, 64, 61, 0.35);
      for (let y = 0, o = 0; y < S; y++)
        for (let x = 0; x < S; x++, o++) {
          const u = x / S;
          const v = y / S;
          const band = 1 - smooth(0.24, 0.27, Math.min(u, 1 - u));
          const yarn = Math.floor(u * 20);
          const rib = Math.sin((v * 16 + (yarn & 1) * 0.5 * band) * 6.2832);
          const y2 = Math.sin(u * 20 * 6.2832);
          h[o] = rib * (1.0 + 0.5 * (1 - band)) + y2 * 0.6 * band + f[o];
          b[o] = clamp(0.5 + rib * 0.32 + y2 * 0.12 * band + f[o] * 0.3);
          a[o] = clamp(0.24 + band * 0.5 + f[o] * 0.25);
        }
      return pack(S, h, 0.9, b, a);
    },
  },
};

export function createMaps() {
  const made = new Map();
  const stat = { ms: 0, bytes: 0, count: 0 };
  return {
    // Repeats per meter
    stat,
    scale: (name) => 1000 / MAKERS[name].mm,
    get(name) {
      if (made.has(name)) return made.get(name);
      const t = performance.now();
      const { size, make } = MAKERS[name];
      const tex = new THREE.DataTexture(make(size), size, size, THREE.RGBAFormat, THREE.UnsignedByteType);
      tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
      tex.magFilter = THREE.LinearFilter;
      tex.minFilter = THREE.LinearMipmapLinearFilter;
      tex.generateMipmaps = true;
      tex.anisotropy = name === 'weave' ? 16 : 8;
      tex.name = 'mat_' + name;
      tex.needsUpdate = true;
      stat.ms += performance.now() - t;
      stat.bytes += (size * size * 4 * 4) / 3;
      stat.count++;
      made.set(name, tex);
      return tex;
    },
  };
}
