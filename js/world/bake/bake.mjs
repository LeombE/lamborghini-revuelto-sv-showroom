// Offline light bake: precomputes the diffuse light on the concrete from the sky, bounced sunlight and the night lights
// (with multiple bounces and soft shadows) and saves it to js/world/lightmap.bin.
//   node js/world/bake/bake.mjs [--threads 4] [--spp 12288] [--raw tempfile] [--pack]
// The default sample count takes about 9 minutes on 4 cores; for a rough look use --spp 256, which takes 10–20 s. With
// too few samples the shadows turn blotchy.
// A rerun is only needed after changing the dimensions in layout.js. When only the colors and intensities in LIGHTS
// change, add --pack: it recolors the existing temp file in a few seconds.
import { Worker, isMainThread, parentPort, workerData } from 'node:worker_threads';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';
import {
  ROOM,
  ROOF,
  ROOF_PARTS,
  OCULUS,
  SLABS,
  RIBS,
  SUN,
  SUN_RADIUS,
  buildFaces,
  packCharts,
  slabCorners,
  vec as V,
} from '../layout.js';
import { LIGHTS } from '../lights.js';

export const GROUPS = ['oculus', 'slots', 'sun', 'ring', 'washAC', 'washBD'];
export const G = GROUPS.length;
export const VOX = [44, 12, 48];
export const CAR_ALBEDO = 0;
const faces = buildFaces();
const atlas = packCharts(faces);
const byName = Object.fromEntries(faces.map((f) => [f.name, f]));
const { x: X, z: Z, h: H, top: T } = ROOM;

// ---------- Scene: list of convex polyhedra ----------
const solids = [];
const near = (a, b) => Math.abs(a - b) < 1e-6;
for (const s of SLABS) {
  const planes = s.faces.map((id) => {
    const f = faces[id];
    return [...f.n, V.dot(f.n, f.o), id];
  });
  solids.push([...planes, [0, 1, 0, H, -1], [0, -1, 0, 0, -1]]);
}
const onEdge = (p, q) => {
  // Which face an edge of the ceiling slab belongs to
  for (let i = 0; i < 4; i++) {
    const a = OCULUS[i];
    const b = OCULUS[(i + 1) % 4];
    const d = (r) =>
      Math.abs((b[0] - a[0]) * (r[1] - a[1]) - (b[1] - a[1]) * (r[0] - a[0])) < 1e-6 &&
      Math.min(a[0], b[0]) - 1e-6 <= r[0] &&
      r[0] <= Math.max(a[0], b[0]) + 1e-6 &&
      Math.min(a[1], b[1]) - 1e-6 <= r[1] &&
      r[1] <= Math.max(a[1], b[1]) + 1e-6;
    if (d(p) && d(q)) return byName['reveal' + i].id;
  }
  if (near(p[0], ROOF.x0) && near(q[0], ROOF.x0)) return byName.edgeA.id;
  if (near(p[0], ROOF.x1) && near(q[0], ROOF.x1)) return byName.edgeC.id;
  if (near(p[1], ROOF.z0) && near(q[1], ROOF.z0)) return byName.edgeB.id;
  if (near(p[1], ROOF.z1) && near(q[1], ROOF.z1)) return byName.edgeD.id;
  return -1;
};
for (const poly of ROOF_PARTS)
  solids.push([
    ...poly.map((p, i) => {
      const q = poly[(i + 1) % poly.length];
      const n = V.norm(V.cross([q[0] - p[0], 0, q[1] - p[1]], [0, 1, 0]));
      return [...n, n[0] * p[0] + n[2] * p[1], onEdge(p, q)];
    }),
    [0, -1, 0, -H, byName.ceiling.id],
    [0, 1, 0, T + 0.01, -1],
  ]);
for (const r of RIBS) {
  const [x0, x1, z0, z1] = r.box;
  const side = r.faces.slice(1).map((id) => [...faces[id].n, V.dot(faces[id].n, faces[id].o), id]);
  const along = r.side === 'A' || r.side === 'C';
  solids.push([
    [0, -1, 0, -H, r.faces[0]],
    [0, 1, 0, T + 0.01, -1],
    ...side,
    ...(along
      ? [
          [1, 0, 0, x1, -1],
          [-1, 0, 0, -x0, -1],
        ]
      : [
          [0, 0, 1, z1, -1],
          [0, 0, -1, -z0, -1],
        ]),
  ]);
}
// The next two stand in for the car: they block light only for the walls and ceiling; the page computes the floor live
const NSTATIC = solids.length;
const box = (x0, x1, y0, y1, z0, z1) =>
  solids.push([
    [1, 0, 0, x1, -1],
    [-1, 0, 0, -x0, -1],
    [0, 1, 0, y1, -1],
    [0, -1, 0, -y0, -1],
    [0, 0, 1, z1, -1],
    [0, 0, -1, -z0, -1],
  ]);
box(-0.98, 0.98, 0.12, 0.74, -2.38, 2.4);
box(-0.62, 0.62, 0.74, 1.14, -1.7, 1.25);
const start = [];
const P = [];
for (const s of solids) {
  start.push(P.length / 5);
  for (const p of s) P.push(...p);
}
start.push(P.length / 5);
// Bounding spheres, for a quick first rejection
const PL = Float64Array.from(P);
const ST = Int32Array.from(start);
const NS = solids.length;
const bound = solids
  .map((s, k) => {
    let pts;
    if (k < SLABS.length) pts = [0, H].flatMap((y) => slabCorners(SLABS[k], y).map(([x, z]) => [x, y, z]));
    else if (k >= SLABS.length + ROOF_PARTS.length && k < NSTATIC) {
      const [x0, x1, z0, z1] = RIBS[k - SLABS.length - ROOF_PARTS.length].box;
      pts = [H, T + 0.01].flatMap((y) => [
        [x0, y, z0],
        [x1, y, z0],
        [x0, y, z1],
        [x1, y, z1],
      ]);
    } else if (k < NSTATIC)
      pts = ROOF_PARTS[k - SLABS.length].flatMap(([x, z]) => [
        [x, H, z],
        [x, T + 0.01, z],
      ]);
    else
      pts = [
        [-1.3, 0, -2.5],
        [1.3, 1.2, 2.5],
      ];
    const c = V.mul(
      pts.reduce((a, b) => V.add(a, b)),
      1 / pts.length,
    );
    return [...c, Math.max(...pts.map((p) => V.len(V.sub(p, c)))) ** 2];
  })
  .flat();
const BS = Float64Array.from(bound);

// Ray intersection. Returns the id of the face that was hit: >=0 is a face in faces, -1 black (seams, car), -2 sky
// (skylight), -3 sky (light slots). The hit point is written to hit
const hit = new Float64Array(3);
const WALL = { a: byName.wallA.id, b: byName.wallB.id, c: byName.wallC.id, d: byName.wallD.id, f: byName.floor.id };
function trace(ox, oy, oz, dx, dy, dz, car, tmax = 1e9) {
  let best = tmax;
  let id = -9;
  const n = car ? NS : NSTATIC;
  // Room shell (the viewer is inside, so take the face where the ray exits)
  let t = dx > 0 ? (X - ox) / dx : dx < 0 ? (-X - ox) / dx : 1e9;
  if (t < best) {
    best = t;
    id = dx > 0 ? WALL.c : WALL.a;
  }
  t = dz > 0 ? (Z - oz) / dz : dz < 0 ? (-Z - oz) / dz : 1e9;
  if (t < best) {
    best = t;
    id = dz > 0 ? WALL.d : WALL.b;
  }
  t = dy > 0 ? (T - oy) / dy : dy < 0 ? -oy / dy : 1e9;
  if (t < best) {
    best = t;
    id = dy > 0 ? -4 : WALL.f;
  }
  for (let k = 0; k < n; k++) {
    const cx = BS[k * 4] - ox;
    const cy = BS[k * 4 + 1] - oy;
    const cz = BS[k * 4 + 2] - oz;
    const b = cx * dx + cy * dy + cz * dz;
    const c2 = cx * cx + cy * cy + cz * cz;
    if (c2 - b * b > BS[k * 4 + 3] || (b < 0 && c2 > BS[k * 4 + 3])) continue;
    let t0 = 0;
    let t1 = best;
    let f = -9;
    let i = ST[k] * 5;
    const e = ST[k + 1] * 5;
    for (; i < e; i += 5) {
      const den = PL[i] * dx + PL[i + 1] * dy + PL[i + 2] * dz;
      const dist = PL[i] * ox + PL[i + 1] * oy + PL[i + 2] * oz - PL[i + 3];
      if (den < -1e-12) {
        const q = -dist / den;
        if (q > t0) {
          t0 = q;
          f = PL[i + 4];
        }
      } else if (den > 1e-12) {
        const q = -dist / den;
        if (q < t1) t1 = q;
      } else if (dist > 0) {
        t1 = -1;
      }
      if (t0 > t1) break;
    }
    if (t0 <= t1 && t0 < best && t0 > 0) {
      best = t0;
      id = f;
    }
  }
  hit[0] = ox + dx * best;
  hit[1] = oy + dy * best;
  hit[2] = oz + dz * best;
  if (id === -4) return hit[0] > ROOF.x0 && hit[0] < ROOF.x1 && hit[2] > ROOF.z0 && hit[2] < ROOF.z1 ? -2 : -3;
  return id;
}
const insideSolid = (p) => {
  for (let k = 0; k < NSTATIC; k++) {
    let ok = true;
    for (let i = ST[k] * 5; i < ST[k + 1] * 5; i += 5)
      if (PL[i] * p[0] + PL[i + 1] * p[1] + PL[i + 2] * p[2] > PL[i + 3] - 1e-4) {
        ok = false;
        break;
      }
    if (ok) return true;
  }
  return false;
};

// ---------- Texture coordinates ----------
const inv = faces.map((f) => {
  const a = V.dot(f.eu, f.eu);
  const b = V.dot(f.eu, f.ev);
  const c = V.dot(f.ev, f.ev);
  const d = a * c - b * b;
  return {
    a: V.sub(V.mul(f.eu, c / d), V.mul(f.ev, b / d)),
    b: V.sub(V.mul(f.ev, a / d), V.mul(f.eu, b / d)),
    oa: 0,
    ob: 0,
  };
});
inv.forEach((q, i) => {
  q.oa = V.dot(q.a, faces[i].o);
  q.ob = V.dot(q.b, faces[i].o);
});
const texelAt = (id, x, y, z) => {
  const q = inv[id];
  const c = faces[id].chart;
  const a = q.a[0] * x + q.a[1] * y + q.a[2] * z - q.oa;
  const b = q.b[0] * x + q.b[1] * y + q.b[2] * z - q.ob;
  return (
    (c.y + Math.min(c.h - 1, Math.max(0, (b * c.h) | 0))) * atlas.width +
    c.x +
    Math.min(c.w - 1, Math.max(0, (a * c.w) | 0))
  );
};
const texels = [];
for (const f of faces) for (let j = 0; j < f.chart.h; j++) for (let i = 0; i < f.chart.w; i++) texels.push(f.id, i, j);

// ---------- Night lights ----------
// A strip around the skylight (facing down), and wall washers hidden in the light slots along the outer edge of the
// ceiling slab (facing the outer walls)
const lines = [];
for (let i = 0; i < 4; i++) {
  const a = OCULUS[i];
  const b = OCULUS[(i + 1) % 4];
  lines.push({ g: 3, a: [a[0], H - 0.01, a[1]], d: [b[0] - a[0], 0, b[1] - a[1]], n: [0, -1, 0] });
}
{
  const { x0, x1, z0, z1 } = ROOF;
  const y = 6.12;
  const k = Math.SQRT1_2;
  lines.push(
    { g: 4, a: [x0 - 0.03, y, z0], d: [0, 0, z1 - z0], n: [-k, -k, 0] },
    { g: 4, a: [x1 + 0.03, y, z0], d: [0, 0, z1 - z0], n: [k, -k, 0] },
    { g: 5, a: [x0, y, z0 - 0.03], d: [x1 - x0, 0, 0], n: [0, -k, -k] },
    { g: 5, a: [x0, y, z1 + 0.03], d: [x1 - x0, 0, 0], n: [0, -k, k] },
  );
}
for (const l of lines) l.len = V.len(l.d);

// ---------- Random numbers ----------
let seed = 1;
const rnd = () => {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return seed / 4294967296;
};
const PHI = 1.1673039782614187;
const A1 = 1 / PHI;
const A2 = A1 / PHI;
const A3 = A2 / PHI;
const A4 = A3 / PHI;
const fr = (x) => x - Math.floor(x);
const sunT = V.norm(V.cross(SUN, [0, 1, 0]));
const sunB = V.cross(SUN, sunT);

// ---------- Per texel ----------
// rad: irradiance E/π from the previous pass (one number per group); out: E/π of this pass; the last pass also records
// the incoming light direction in dir and the direct sun mask in sun
function gather(k, spp, final, rad, direct, out, dir, sun) {
  const id = texels[k * 3];
  const f = faces[id];
  const c = f.chart;
  const i = texels[k * 3 + 1];
  const j = texels[k * 3 + 2];
  const idx = (c.y + j) * atlas.width + c.x + i;
  const car = id !== WALL.f;
  const r1 = rnd();
  const r2 = rnd();
  const r3 = rnd();
  const r4 = rnd();
  const { n, t, b, o, eu, ev } = f;
  const acc = new Float64Array(G * 3);
  let ok = 0;
  for (let s = 0; s < spp; s++) {
    const a = (i + fr(r1 + s * A1)) / c.w;
    const bb = (j + fr(r2 + s * A2)) / c.h;
    const u1 = fr(r3 + s * A3);
    const u2 = fr(r4 + s * A4);
    const px = o[0] + eu[0] * a + ev[0] * bb + n[0] * 1e-3;
    const py = o[1] + eu[1] * a + ev[1] * bb + n[1] * 1e-3;
    const pz = o[2] + eu[2] * a + ev[2] * bb + n[2] * 1e-3;
    if (
      insideSolid([px + n[0] * 2e-3, py + n[1] * 2e-3, pz + n[2] * 2e-3]) ||
      (f.name === 'ceiling' && !insideSolid([px, H + 0.05, pz]))
    )
      continue;
    ok++;
    const r = Math.sqrt(u1);
    const ph = 6.283185307179586 * u2;
    const lt = r * Math.cos(ph);
    const lb = r * Math.sin(ph);
    const ln = Math.sqrt(1 - u1);
    const h = trace(
      px,
      py,
      pz,
      t[0] * lt + b[0] * lb + n[0] * ln,
      t[1] * lt + b[1] * lb + n[1] * ln,
      t[2] * lt + b[2] * lb + n[2] * ln,
      car,
    );
    const w = 1 / Math.max(ln, 0.12);
    if (h === -2 || h === -3) {
      const g = h === -2 ? 0 : 1;
      acc[g] += 1;
      acc[G + g] += lt * w;
      acc[2 * G + g] += lb * w;
    } else if (h >= 0) {
      const e = texelAt(h, hit[0], hit[1], hit[2]) * G;
      const al = faces[h].albedo;
      for (let g = 0; g < G; g++) {
        const v = rad[e + g] * al;
        acc[g] += v;
        acc[G + g] += v * lt * w;
        acc[2 * G + g] += v * lb * w;
      }
    }
  }
  if (!ok) {
    out[idx * G] = -1;
    return;
  }
  for (let g = 0; g < G; g++) {
    out[idx * G + g] = acc[g] / ok + direct[idx * (G * 3 + 1) + g];
    if (final) {
      dir[idx * G * 2 + g * 2] = acc[G + g] / ok + direct[idx * (G * 3 + 1) + G + g];
      dir[idx * G * 2 + g * 2 + 1] = acc[2 * G + g] / ok + direct[idx * (G * 3 + 1) + 2 * G + g];
    }
  }
  if (final) sun[idx] = direct[idx * (G * 3 + 1) + 3 * G];
}
// Direct light: the sun (sampled as a disc of its angular radius) and the light strips. Direct sun only goes into the
// mask, and the web page adds it in real time; its bounces count toward group 2
function directAt(k, spp, direct, rad) {
  const id = texels[k * 3];
  const f = faces[id];
  const c = f.chart;
  const i = texels[k * 3 + 1];
  const j = texels[k * 3 + 2];
  const idx = (c.y + j) * atlas.width + c.x + i;
  const base = idx * (G * 3 + 1);
  const car = id !== WALL.f;
  const { n, t, b, o, eu, ev } = f;
  const r1 = rnd();
  const r2 = rnd();
  const r3 = rnd();
  const r4 = rnd();
  let ok = 0;
  let vis = 0;
  const cs = V.dot(n, SUN);
  const acc = new Float64Array(G * 3);
  for (let s = 0; s < spp; s++) {
    const a = (i + fr(r1 + s * A1)) / c.w;
    const bb = (j + fr(r2 + s * A2)) / c.h;
    const px = o[0] + eu[0] * a + ev[0] * bb + n[0] * 1e-3;
    const py = o[1] + eu[1] * a + ev[1] * bb + n[1] * 1e-3;
    const pz = o[2] + eu[2] * a + ev[2] * bb + n[2] * 1e-3;
    if (
      insideSolid([px + n[0] * 2e-3, py + n[1] * 2e-3, pz + n[2] * 2e-3]) ||
      (f.name === 'ceiling' && !insideSolid([px, H + 0.05, pz]))
    )
      continue;
    ok++;
    if (cs > 0) {
      const r = Math.sqrt(fr(r3 + s * A3)) * SUN_RADIUS;
      const ph = 6.283185307179586 * fr(r4 + s * A4);
      const q = V.norm([0, 1, 2].map((m) => SUN[m] + sunT[m] * r * Math.cos(ph) + sunB[m] * r * Math.sin(ph)));
      const h = trace(px, py, pz, q[0], q[1], q[2], car);
      if (h === -2 || h === -3) vis++;
    }
    for (const l of lines) {
      const u = fr(r3 + (s * lines.length + lines.indexOf(l)) * 0.6180339887);
      const x = l.a[0] + l.d[0] * u - px;
      const y = l.a[1] + l.d[1] * u - py;
      const z = l.a[2] + l.d[2] * u - pz;
      const d2 = x * x + y * y + z * z;
      const d = Math.sqrt(d2);
      const cp = (x * n[0] + y * n[1] + z * n[2]) / d;
      const cl = -(x * l.n[0] + y * l.n[1] + z * l.n[2]) / d;
      if (cp <= 0 || cl <= 0) continue;
      const h = trace(px, py, pz, x / d, y / d, z / d, car, d - 0.02);
      if (h !== -9) continue;
      const e = (l.len * cl) / Math.max(d2, 0.02) / Math.PI;
      const w = e / 1;
      acc[l.g] += w * cp;
      acc[G + l.g] += (w * (x * t[0] + y * t[1] + z * t[2])) / d;
      acc[2 * G + l.g] += (w * (x * b[0] + y * b[1] + z * b[2])) / d;
    }
  }
  // E/π counts as 1 when facing the sun head-on
  if (!ok) return;
  for (let g = 0; g < 3 * G; g++) direct[base + g] = acc[g] / ok;
  direct[base + 3 * G] = vis / ok;
  for (let g = 0; g < G; g++) rad[idx * G + g] = direct[base + g];
  rad[idx * G + 2] = (vis / ok) * Math.max(0, cs);
}
// Light in the air: sun visibility and average brightness per cell, used to draw the light shafts and haze
function voxel(k, spp, rad, vox) {
  const [nx, ny, nz] = VOX;
  const ix = k % nx;
  const iy = ((k / nx) | 0) % ny;
  const iz = (k / nx / ny) | 0;
  const o = k * (G + 1);
  const acc = new Float64Array(G + 1);
  const r = [rnd(), rnd(), rnd(), rnd(), rnd()];
  let ok = 0;
  for (let s = 0; s < spp; s++) {
    const p = [
      -X + ((ix + fr(r[0] + s * 0.8191725134)) / nx) * 2 * X,
      ((iy + fr(r[1] + s * 0.6710436067)) / ny) * H,
      -Z + ((iz + fr(r[2] + s * 0.5497004779)) / nz) * 2 * Z,
    ];
    if (insideSolid(p)) continue;
    ok++;
    const z = 1 - 2 * fr(r[3] + s * A3);
    const q = Math.sqrt(1 - z * z);
    const ph = 6.283185307 * fr(r[4] + s * A4);
    const h = trace(p[0], p[1], p[2], q * Math.cos(ph), z, q * Math.sin(ph), true);
    if (h === -2 || h === -3) acc[h === -2 ? 0 : 1] += 1;
    else if (h >= 0) {
      const e = texelAt(h, hit[0], hit[1], hit[2]) * G;
      for (let g = 0; g < G; g++) acc[g] += rad[e + g] * faces[h].albedo;
    }
    if (s % 4 === 0) {
      const a = Math.sqrt(rnd()) * SUN_RADIUS;
      const b = rnd() * 6.2831853;
      const d = V.norm([0, 1, 2].map((m) => SUN[m] + sunT[m] * a * Math.cos(b) + sunB[m] * a * Math.sin(b)));
      const v = trace(p[0], p[1], p[2], d[0], d[1], d[2], true);
      if (v === -2 || v === -3) acc[G] += 4;
    }
  }
  for (let g = 0; g <= G; g++) vox[o + g] = ok ? acc[g] / ok : -1;
}

// ---------- Threads ----------
if (!isMainThread && workerData?.bake) {
  const S = workerData;
  const f32 = (b) => new Float32Array(b);
  const radA = f32(S.radA);
  const radB = f32(S.radB);
  const direct = f32(S.direct);
  const dir = f32(S.dir);
  const sun = f32(S.sun);
  const vox = f32(S.vox);
  const n = texels.length / 3;
  const next = new Int32Array(S.next);
  parentPort.on('message', ({ job, spp, flip, final }) => {
    const total = job === 'vox' ? VOX[0] * VOX[1] * VOX[2] : n;
    const src = flip ? radB : radA;
    const dst = flip ? radA : radB;
    for (;;) {
      const a = Atomics.add(next, 0, 256);
      if (a >= total) break;
      seed = (a * 2654435761 + spp) >>> 0;
      for (let k = a; k < Math.min(total, a + 256); k++) {
        if (job === 'direct') directAt(k, spp, direct, radA);
        else if (job === 'gather') gather(k, spp, final, src, direct, dst, dir, sun);
        else voxel(k, spp, src, vox);
      }
    }
    parentPort.postMessage('ok');
  });
} else if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) await main();

async function main() {
  const arg = (k, d) => {
    const i = process.argv.indexOf('--' + k);
    return i < 0 ? d : (process.argv[i + 1] ?? true);
  };
  const has = (k) => process.argv.includes('--' + k);
  const N = atlas.width * atlas.height;
  const spp = +arg('spp', 12288);
  const rawFile = arg('raw', path.join(os.tmpdir(), 'showroom-lightmap.raw'));
  const out = path.resolve(arg('out', fileURLToPath(new URL('../lightmap.bin', import.meta.url))));
  const nvox = VOX[0] * VOX[1] * VOX[2];
  const sizes = [N * G, N * G * 2, N, nvox * (G + 1)];
  let E, D, S, VX;
  const t0 = Date.now();
  const log = (...a) => console.log(((Date.now() - t0) / 1000).toFixed(1) + 's', ...a);
  if (!has('pack')) {
    log(
      `atlas ${atlas.width}x${atlas.height}: ${texels.length / 3} texels, ${faces.length} faces, ${solids.length} solids`,
    );
    const sab = (n) => new SharedArrayBuffer(n * 4);
    const B = {
      bake: true,
      radA: sab(N * G),
      radB: sab(N * G),
      direct: sab(N * (G * 3 + 1)),
      dir: sab(N * G * 2),
      sun: sab(N),
      vox: sab(nvox * (G + 1)),
      next: sab(1),
    };
    const ws = Array.from(
      { length: +arg('threads', os.cpus().length) },
      () => new Worker(fileURLToPath(import.meta.url), { workerData: B }),
    );
    const run = async (m) => {
      new Int32Array(B.next)[0] = 0;
      await Promise.all(
        ws.map(
          (w) =>
            new Promise((r, j) => {
              w.once('message', r);
              w.once('error', j);
              w.postMessage(m);
            }),
        ),
      );
      log(m.job, m.spp);
    };
    await run({ job: 'direct', spp: Math.max(32, spp >> 2) });
    let flip = false;
    for (const k of [spp >> 3, spp >> 3, spp >> 2, spp]) {
      await run({ job: 'gather', spp: Math.max(32, k), flip, final: k === spp });
      flip = !flip;
    }
    await run({ job: 'vox', spp: Math.max(64, spp >> 1), flip });
    ws.forEach((w) => w.terminate());
    E = new Float32Array(flip ? B.radB : B.radA);
    D = new Float32Array(B.dir);
    S = new Float32Array(B.sun);
    VX = new Float32Array(B.vox);
    fs.writeFileSync(rawFile, Buffer.concat([E, D, S, VX].map((a) => Buffer.from(a.buffer.slice(0)))));
    log('raw data ' + rawFile);
  } else {
    const b = fs.readFileSync(rawFile);
    const f = new Float32Array(b.buffer, b.byteOffset, b.length / 4);
    let o = 0;
    [E, D, S, VX] = sizes.map((n) => {
      const a = f.slice(o, o + n);
      o += n;
      return a;
    });
  }

  // ---------- Combine day / night, fill in invalid texels, encode ----------
  const mixG = (w) => (get) => {
    const r = [0, 0, 0];
    for (let g = 0; g < G; g++) {
      const c = w[GROUPS[g]];
      if (c) {
        const v = get(g);
        r[0] += v * c[0];
        r[1] += v * c[1];
        r[2] += v * c[2];
      }
    }
    return r;
  };
  const lum = (c) => c[0] * 0.2126 + c[1] * 0.7152 + c[2] * 0.0722;
  const L = [LIGHTS.day, LIGHTS.night].map((m) => mixG(m));
  const data = [0, 1, 2].map(() => new Float32Array(N * 4));
  const valid = new Uint8Array(N);
  for (let i = 0; i < N; i++) {
    if (E[i * G] < 0) continue;
    let any = 0;
    for (let g = 0; g < G; g++) any += E[i * G + g];
    if (!any) continue;
    valid[i] = 1;
    for (const m of [0, 1]) {
      const c = L[m]((g) => E[i * G + g]);
      const d = [0, 1].map((q) => lum(L[m]((g) => D[i * G * 2 + g * 2 + q])) / Math.max(1e-5, lum(c)));
      data[m].set(c, i * 4);
      data[2][i * 4 + m * 2] = d[0];
      data[2][i * 4 + m * 2 + 1] = d[1];
    }
    data[0][i * 4 + 3] = S[i];
    data[1][i * 4 + 3] = 1;
  }
  for (let pass = 0; pass < 24; pass++) {
    const add = [];
    for (let y = 0; y < atlas.height; y++)
      for (let x = 0; x < atlas.width; x++) {
        const i = y * atlas.width + x;
        if (valid[i]) continue;
        const nb = [];
        for (const [dx, dy] of [
          [1, 0],
          [-1, 0],
          [0, 1],
          [0, -1],
          [1, 1],
          [-1, 1],
          [1, -1],
          [-1, -1],
        ]) {
          const X2 = x + dx;
          const Y2 = y + dy;
          if (X2 >= 0 && Y2 >= 0 && X2 < atlas.width && Y2 < atlas.height && valid[Y2 * atlas.width + X2])
            nb.push(Y2 * atlas.width + X2);
        }
        if (nb.length) add.push([i, nb]);
      }
    for (const [i, nb] of add)
      for (const d of data)
        for (let q = 0; q < 4; q++) {
          let s = 0;
          for (const j of nb) s += d[j * 4 + q];
          d[i * 4 + q] = s / nb.length;
        }
    for (const [i] of add) valid[i] = 1;
    if (!add.length) break;
  }
  const vx = [new Float32Array(nvox * 4)];
  {
    const [nx, ny, nz] = VOX;
    const at = (x, y, z) => (z * ny + y) * nx + x;
    const ok = new Uint8Array(nvox);
    for (let k = 0; k < nvox; k++) {
      if (VX[k * (G + 1)] < 0) continue;
      ok[k] = 1;
      const o = k * (G + 1);
      const d = L[0]((g) => (g === 2 ? 0 : VX[o + g]));
      const d2 = L[0]((g) => (g === 2 ? VX[o + g] : 0));
      const n = L[1]((g) => VX[o + g]);
      vx[0].set([lum(d) + lum(d2), VX[o + G], lum(n), 1], k * 4);
    }
    for (let pass = 0; pass < 4; pass++) {
      const add = [];
      for (let z = 0; z < nz; z++)
        for (let y = 0; y < ny; y++)
          for (let x = 0; x < nx; x++) {
            const k = at(x, y, z);
            if (ok[k]) continue;
            const nb = [];
            for (const [a, b, c] of [
              [1, 0, 0],
              [-1, 0, 0],
              [0, 1, 0],
              [0, -1, 0],
              [0, 0, 1],
              [0, 0, -1],
            ]) {
              const q = [x + a, y + b, z + c];
              if (q[0] >= 0 && q[1] >= 0 && q[2] >= 0 && q[0] < nx && q[1] < ny && q[2] < nz && ok[at(...q)])
                nb.push(at(...q));
            }
            if (nb.length) add.push([k, nb]);
          }
      for (const [k, nb] of add)
        for (let q = 0; q < 4; q++) vx[0][k * 4 + q] = nb.reduce((s, j) => s + vx[0][j * 4 + q], 0) / nb.length;
      for (const [k] of add) ok[k] = 1;
    }
  }
  const half = (v) => {
    const f = new Float32Array([Math.min(v, 65000)]);
    const i = new Uint32Array(f.buffer)[0];
    const s = (i >>> 16) & 0x8000;
    const e = ((i >>> 23) & 255) - 112;
    const m = i & 0x7fffff;
    return e <= 0 ? (e < -10 ? s : s | ((m | 0x800000) >> (14 - e))) : s | (e << 10) | (m >> 13);
  };
  const head = new Uint32Array([0x4c4d3031, atlas.width, atlas.height, ...VOX]);
  const u16 = (a) => Uint16Array.from(a, half);
  const s8 = (a) => Uint8Array.from(a, (v) => Math.round((Math.max(-1, Math.min(1, v / 2)) * 0.5 + 0.5) * 255));
  const vmax = Math.max(
    ...[0, 1, 2].map((q) => {
      let m = 0;
      for (let k = q; k < nvox * 4; k += 4) m = Math.max(m, vx[0][k]);
      return m;
    }),
  );
  const body = Buffer.concat(
    [
      head,
      new Float32Array([vmax]),
      u16(data[0]),
      u16(data[1]),
      s8(data[2]),
      Uint8Array.from(vx[0], (v) => Math.round(Math.sqrt(Math.max(0, v) / vmax) * 255)),
    ].map((a) => Buffer.from(a.buffer, a.byteOffset, a.byteLength)),
  );
  const z = zlib.deflateRawSync(body, { level: 9 });
  fs.writeFileSync(out, z);
  log(`wrote ${out}  ${(z.length / 1024).toFixed(0)} KB (${(body.length / 1024).toFixed(0)} KB before compression)`);
  // Report the brightness at a few key points, to check against the target "0.18 gray next to the car lands at 45–55%
  // in the final image"
  const probe = (name, a, b) => {
    const f = byName[name] ?? faces.find((q) => q.name === name);
    const c = f.chart;
    const i =
      (c.y + Math.min(c.h - 1, Math.floor(b * c.h))) * atlas.width + c.x + Math.min(c.w - 1, Math.floor(a * c.w));
    const q = (d) => [0, 1, 2].map((k) => data[d][i * 4 + k].toFixed(3)).join(' ');
    console.log(`  ${name.padEnd(8)} (${a}, ${b})  day ${q(0)}  sun ${data[0][i * 4 + 3].toFixed(2)}  night ${q(1)}`);
  };
  const fl = (x, z) => [(x + X) / (2 * X), (Z - z) / (2 * Z)];
  for (const [x, z] of [
    [1.8, 1.0],
    [0, 3.4],
    [-2, 0],
    [3.6, 6.2],
    [6.5, 0],
    [-6, 0],
    [-10.2, 0],
    [0, -10.5],
  ])
    probe('floor', ...fl(x, z));
  for (const v of [0.1, 0.4, 0.8]) for (const w of ['wallA', 'wallB', 'wallC', 'wallD']) probe(w, 0.45, v);
  probe('ceiling', 0.2, 0.5);
  for (const f of faces.filter((q) => q.kind === 1).slice(0, 8)) {
    const c = f.chart;
    const i = (c.y + (c.h >> 1)) * atlas.width + c.x + (c.w >> 1);
    console.log(
      `  ${f.name}#${f.id} n=${f.n.map((v) => v.toFixed(2))}  day ${data[0][i * 4 + 1].toFixed(3)}` +
        `  night ${data[1][i * 4 + 1].toFixed(3)}`,
    );
  }
}
