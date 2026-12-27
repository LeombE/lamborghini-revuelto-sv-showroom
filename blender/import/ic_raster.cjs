// ID-buffer rasterizer: takes a set of triangles and a camera and works out which face each pixel sees. Started by
// ic_draw.py, stays resident and talks over stdin/stdout.
// Commands (one JSON object per line):
//   {op:'load', id, file, nv, nf}  file = vertices float32 xyz × nv + faces uint32 × 3 × nf
//   {op:'shoot', id, w, h, pos, r, u, f, height | fov | pano, out}  result written as int32 × w × h, -1 where empty
//   {op:'free', id}
const fs = require('fs');
const scenes = new Map();
const NEAR = 0.005;
function load({ id, file, nv, nf }) {
  const b = fs.readFileSync(file);
  const a = b.buffer.slice(b.byteOffset, b.byteOffset + b.length);
  scenes.set(id, {
    P: new Float32Array(a, 0, nv * 3),
    F: new Uint32Array(a, nv * 12, nf * 3),
    nv,
    nf,
    X: new Float64Array(nv),
    Y: new Float64Array(nv),
    Z: new Float64Array(nv),
  });
}

// height: orthographic; k: perspective focal length in px. Depth always means "larger = nearer" and is linear in screen
// space: -z for orthographic, 1/z for perspective.
function draw(s, w, h, pos, r, u, f, height, k) {
  const { P, F, nv, nf, X, Y, Z } = s;
  const id = new Int32Array(w * h).fill(-1);
  const dep = new Float64Array(w * h).fill(-Infinity);
  const ortho = height > 0;
  const m = ortho ? h / height : k;
  const cx = w / 2;
  const cy = h / 2;
  for (let i = 0, j = 0; i < nv; i++, j += 3) {
    const a = P[j] - pos[0];
    const b = P[j + 1] - pos[1];
    const c = P[j + 2] - pos[2];
    const x = a * r[0] + b * r[1] + c * r[2];
    const y = a * u[0] + b * u[1] + c * u[2];
    const z = a * f[0] + b * f[1] + c * f[2];
    if (ortho) {
      X[i] = cx + x * m;
      Y[i] = cy - y * m;
      Z[i] = -z;
    } else {
      X[i] = x;
      Y[i] = y;
      Z[i] = z;
    }
  }
  let lo = 0;
  let hi = 0;
  const cut = (a, c) => {
    if (a > 0) {
      const v = Math.ceil(-c / a - 0.5);
      if (v > lo) lo = v;
    } else if (a < 0) {
      const v = Math.floor(-c / a - 0.5);
      if (v < hi) hi = v;
    } else if (c < 0) hi = -1;
  };
  const tri = (t, x0, y0, d0, x1, y1, d1, x2, y2, d2) => {
    let ar = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0);
    if (ar === 0 || ar !== ar) return;
    if (ar < 0) {
      let q = x1;
      x1 = x2;
      x2 = q;
      q = y1;
      y1 = y2;
      y2 = q;
      q = d1;
      d1 = d2;
      d2 = q;
      ar = -ar;
    }
    const minx = Math.max(0, Math.ceil(Math.min(x0, x1, x2) - 0.5));
    const maxx = Math.min(w - 1, Math.floor(Math.max(x0, x1, x2) - 0.5));
    const miny = Math.max(0, Math.ceil(Math.min(y0, y1, y2) - 0.5));
    const maxy = Math.min(h - 1, Math.floor(Math.max(y0, y1, y2) - 0.5));
    if (minx > maxx || miny > maxy) return;
    const ax = -(y2 - y1);
    const ay = x2 - x1;
    const bx = -(y0 - y2);
    const by = x0 - x2;
    const dx = ((y2 - y0) * (d1 - d0) - (y1 - y0) * (d2 - d0)) / ar;
    const dy = ((x1 - x0) * (d2 - d0) - (x2 - x0) * (d1 - d0)) / ar;
    for (let y = miny; y <= maxy; y++) {
      // Solve for the span of this row that lies inside all three edges
      const py = y + 0.5;
      const wa = ax * -x1 + ay * (py - y1);
      const wb = bx * -x2 + by * (py - y2);
      lo = minx;
      hi = maxx;
      cut(ax, wa);
      cut(bx, wb);
      cut(-ax - bx, ar - wa - wb);
      if (lo > hi) continue;
      let d = d0 + (lo + 0.5 - x0) * dx + (py - y0) * dy;
      for (let i = y * w + lo, e = y * w + hi; i <= e; i++, d += dx)
        if (d > dep[i]) {
          dep[i] = d;
          id[i] = t;
        }
    }
  };
  if (ortho)
    for (let t = 0, j = 0; t < nf; t++, j += 3) {
      const a = F[j];
      const b = F[j + 1];
      const c = F[j + 2];
      tri(t, X[a], Y[a], Z[a], X[b], Y[b], Z[b], X[c], Y[c], Z[c]);
    }
  else {
    const q = [];
    const sx = (x, z) => cx + (x / z) * m;
    const sy = (y, z) => cy - (y / z) * m;
    for (let t = 0, j = 0; t < nf; t++, j += 3) {
      const a = F[j];
      const b = F[j + 1];
      const c = F[j + 2];
      const za = Z[a];
      const zb = Z[b];
      const zc = Z[c];
      if (za > NEAR && zb > NEAR && zc > NEAR) {
        tri(
          t,
          sx(X[a], za),
          sy(Y[a], za),
          1 / za,
          sx(X[b], zb),
          sy(Y[b], zb),
          1 / zb,
          sx(X[c], zc),
          sy(Y[c], zc),
          1 / zc,
        );
        continue;
      }
      if (za <= NEAR && zb <= NEAR && zc <= NEAR) continue;
      // Clip away the part behind the camera
      q.length = 0;
      const v = [a, b, c];
      for (let i = 0; i < 3; i++) {
        const p = v[i];
        const n = v[(i + 1) % 3];
        const z0 = Z[p];
        const z1 = Z[n];
        if (z0 > NEAR) q.push([X[p], Y[p], z0]);
        if (z0 > NEAR !== z1 > NEAR) {
          const g = (NEAR - z0) / (z1 - z0);
          q.push([X[p] + g * (X[n] - X[p]), Y[p] + g * (Y[n] - Y[p]), NEAR]);
        }
      }
      for (let i = 2; i < q.length; i++) {
        const [A, B, C] = [q[0], q[i - 1], q[i]];
        tri(
          t,
          sx(A[0], A[2]),
          sy(A[1], A[2]),
          1 / A[2],
          sx(B[0], B[2]),
          sy(B[1], B[2]),
          1 / B[2],
          sx(C[0], C[2]),
          sy(C[1], C[2]),
          1 / C[2],
        );
      }
    }
  }
  return id;
}
// Panorama: draw six 90-degree cube faces first, then look up each pixel by its direction
function pano(s, w, h, pos, r, u, f) {
  const n = Math.round(w / 2);
  const neg = (v) => v.map((x) => -x);
  const faces = [
    [r, u, f],
    [neg(f), u, r],
    [neg(r), u, neg(f)],
    [f, u, neg(r)],
    [r, neg(f), u],
    [r, f, neg(u)],
  ].map(([a, b, c]) => ({ a, b, c, id: draw(s, n, n, pos, a, b, c, 0, n / 2) }));
  const out = new Int32Array(w * h);
  const dot = (p, q) => p[0] * q[0] + p[1] * q[1] + p[2] * q[2];
  for (let y = 0; y < h; y++) {
    const b = ((1 - ((y + 0.5) / h) * 2) * Math.PI) / 2;
    const cb = Math.cos(b);
    const sb = Math.sin(b);
    for (let x = 0; x < w; x++) {
      const a = (((x + 0.5) / w) * 2 - 1) * Math.PI;
      const p = cb * Math.sin(a);
      const q = sb;
      const z = cb * Math.cos(a);
      const d = [p * r[0] + q * u[0] + z * f[0], p * r[1] + q * u[1] + z * f[1], p * r[2] + q * u[2] + z * f[2]];
      const ap = Math.abs(p);
      const aq = Math.abs(q);
      const az = Math.abs(z);
      const g = faces[az >= ap && az >= aq ? (z > 0 ? 0 : 2) : ap >= aq ? (p > 0 ? 1 : 3) : q > 0 ? 4 : 5];
      const c = dot(d, g.c);
      out[y * w + x] =
        g.id[
          Math.min(n - 1, Math.max(0, Math.floor((0.5 - (dot(d, g.b) / c) * 0.5) * n))) * n +
            Math.min(n - 1, Math.max(0, Math.floor((0.5 + (dot(d, g.a) / c) * 0.5) * n)))
        ];
    }
  }
  return out;
}
require('readline')
  .createInterface({ input: process.stdin })
  .on('line', (l) => {
    try {
      const q = JSON.parse(l);
      if (q.op === 'load') load(q);
      else if (q.op === 'free') scenes.delete(q.id);
      else {
        const s = scenes.get(q.id);
        const k = q.fov ? q.h / 2 / Math.tan((q.fov * Math.PI) / 360) : 0;
        const id = q.pano
          ? pano(s, q.w, q.h, q.pos, q.r, q.u, q.f)
          : draw(s, q.w, q.h, q.pos, q.r, q.u, q.f, q.height || 0, k);
        fs.writeFileSync(q.out, Buffer.from(id.buffer));
      }
      process.stdout.write('ok\n');
    } catch (e) {
      process.stdout.write('error ' + String(e && e.message).replace(/\s+/g, ' ') + '\n');
    }
  })
  .on('close', () => process.exit(0));
