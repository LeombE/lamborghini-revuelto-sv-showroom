// Computes UVs (m) unrolled along the strap for strip-like meshes such as seat belts: u runs across, 0 on the
// centerline; v runs lengthwise, measured from one end to the other.
// One mesh can hold several straps, because each connected piece is handled separately. The weave follows the strap
// through bends and over the shoulder.
export function stripUv(geo) {
  const P = geo.attributes.position;
  const n = P.count;
  const ids = new Map();
  const at = new Int32Array(n);
  const x = [];
  const near = [];
  // Merge coincident points
  for (let i = 0; i < n; i++) {
    const p = [P.getX(i), P.getY(i), P.getZ(i)];
    const k = p.map((v) => Math.round(v * 5000)).join();
    if (!ids.has(k)) {
      ids.set(k, x.length);
      x.push(p);
      near.push([]);
    }
    at[i] = ids.get(k);
  }
  const dist = (a, b) => Math.hypot(x[a][0] - x[b][0], x[a][1] - x[b][1], x[a][2] - x[b][2]);
  const ix = geo.index;
  const N = x.length;
  const seen = new Uint8Array(N);
  const u = new Float32Array(N);
  const v = new Float32Array(N);
  for (let i = 0, c = ix ? ix.count : n; i < c; i += 3) {
    const t = [0, 1, 2].map((k) => at[ix ? ix.getX(i + k) : i + k]);
    for (let k = 0; k < 3; k++) {
      const a = t[k];
      const b = t[(k + 1) % 3];
      if (a !== b) {
        near[a].push(b);
        near[b].push(a);
      }
    }
  }
  // Shortest distance from src along the mesh edges
  const walk = (set, src) => {
    const d = new Map(set.map((i) => [i, Infinity]));
    const todo = new Set(src);
    src.forEach((i) => d.set(i, 0));
    while (todo.size) {
      let a = -1;
      let m = Infinity;
      for (const i of todo)
        if (d.get(i) < m) {
          m = d.get(i);
          a = i;
        }
      todo.delete(a);
      for (const b of near[a]) {
        const e = m + dist(a, b);
        if (e < d.get(b) - 1e-7) {
          d.set(b, e);
          todo.add(b);
        }
      }
    }
    return d;
  };
  const far = (d) => [...d].reduce((a, b) => (b[1] > a[1] ? b : a))[0];
  for (let s = 0; s < N; s++) {
    if (seen[s]) continue;
    const set = [s];
    seen[s] = 1;
    for (let i = 0; i < set.length; i++)
      for (const b of near[set[i]])
        if (!seen[b]) {
          seen[b] = 1;
          set.push(b);
        }
    const end = far(walk(set, [far(walk(set, [s]))]));
    const d0 = walk(set, [end]);
    const wide = Math.max(...set.map((i) => (d0.get(i) < 0.08 ? dist(i, end) : 0)).filter((d) => d < 0.07), 0);
    const head = set.filter((i) => dist(i, end) <= wide * 1.02 && d0.get(i) < wide * 1.2);
    const d = walk(set, head.length ? head : [end]);
    const list = set.sort((a, b) => d.get(a) - d.get(b));
    const prev = [0, 0, 0];
    // Center and crosswise direction of each short section: take the points within 15 mm before and after; the
    // direction of greatest spread is the width of the strap
    let lo = 0;
    let hi = 0;
    for (const i of list) {
      const l = d.get(i);
      while (d.get(list[lo]) < l - 0.015) lo++;
      while (hi < list.length && d.get(list[hi]) < l + 0.015) hi++;
      const w = list.slice(lo, hi);
      const c = [0, 1, 2].map((k) => w.reduce((a, j) => a + x[j][k], 0) / w.length);
      let a = w.reduce(
        (m, j) => {
          const e = [0, 1, 2].map((k) => x[j][k] - c[k]);
          return Math.hypot(...e) > Math.hypot(...m) ? e : m;
        },
        [1e-6, 0, 0],
      );
      for (let k = 0; k < 6; k++) {
        const s2 = [0, 0, 0];
        for (const j of w) {
          const e = [0, 1, 2].map((q) => x[j][q] - c[q]);
          const t = e[0] * a[0] + e[1] * a[1] + e[2] * a[2];
          for (let q = 0; q < 3; q++) s2[q] += e[q] * t;
        }
        const m = Math.hypot(...s2) || 1;
        a = s2.map((q) => q / m);
      }
      if (a[0] * prev[0] + a[1] * prev[1] + a[2] * prev[2] < 0) a = a.map((q) => -q);
      prev.splice(0, 3, ...a);
      u[i] = (x[i][0] - c[0]) * a[0] + (x[i][1] - c[1]) * a[1] + (x[i][2] - c[2]) * a[2];
      v[i] = l;
    }
    // An ordinary strap has only two border lines, left and right (plus the center points that close its two ends).
    // Without the edges that cross the strap, the mesh splits neatly into a left and a right half: each half is snapped
    // to its border line and the lengths of both sides are averaged, so the stripes do not sway from side to side.
    const mid = (l) => l.sort((a, b) => a - b)[l.length >> 1] ?? 0;
    const rough = mid(list.map((i) => Math.abs(u[i])));
    const W = mid(
      list.map((i) => Math.min(...near[i].map((j) => dist(i, j)).filter((e) => e > rough * 1.3))).filter(isFinite),
    );
    const short = (a, b) => dist(a, b) < W * 0.6;
    const caps = list.filter((i) =>
      near[i].some(
        (j) => short(i, j) && near[j].some((k) => dist(j, k) > W * 0.9 && near[i].includes(k) && short(i, k)),
      ),
    );
    const side = new Set(caps);
    const rims = [];
    for (const i of list)
      if (!side.has(i)) {
        const q = [i];
        side.add(i);
        for (const a of q)
          for (const b of near[a])
            if (!side.has(b) && short(a, b)) {
              side.add(b);
              q.push(b);
            }
        rims.push(q);
      }
    if (rims.length !== 2) continue;
    const first = caps.length ? near[caps.reduce((a, b) => (d.get(b) < d.get(a) ? b : a))] : head;
    const sign = Math.sign(rims[0].reduce((m, i) => m + u[i], 0)) || 1;
    const len = rims.map((q) => {
      const h = q.filter((i) => first.includes(i));
      return walk(q, h.length ? h : [q.reduce((a, b) => (d.get(b) < d.get(a) ? b : a))]);
    });
    rims.forEach((q, k) => {
      for (const i of q) {
        const o = rims[1 - k].reduce((a, b) => (dist(i, b) < dist(i, a) ? b : a));
        u[i] = ((k ? -sign : sign) * W) / 2;
        v[i] = (len[k].get(i) + len[1 - k].get(o)) / 2;
      }
    });
    for (const i of caps) {
      u[i] = 0;
      v[i] = near[i].reduce((m, j) => m + v[j], 0) / near[i].length;
    }
  }
  const uv = new Float32Array(n * 2);
  for (let i = 0; i < n; i++) {
    uv[i * 2] = u[at[i]];
    uv[i * 2 + 1] = v[at[i]];
  }
  return uv;
}
