// An open scissor door is solid: the door panel is projected onto the floor at its actual current angle and used as an
// obstacle. It blocks wherever the moving door happens to be, and the player is pushed aside gently instead of passing
// through.
import * as THREE from 'three';
// Only the part within a person's height counts; take at most this many points per door
const LOW = 0.3;
const HIGH = 1.85;
const KEEP = 900;

// Convex hull (monotone chain); points are [x, z]
function hull(p) {
  p.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const half = (list) => {
    const h = [];
    for (const q of list) {
      while (h.length > 1 && cross(h[h.length - 2], h[h.length - 1], q) <= 1e-5) h.pop();
      h.push(q);
    }
    h.pop();
    return h;
  };
  return [...half(p), ...half([...p].reverse())];
}

export function createDoors(ctx) {
  const v = new THREE.Vector3();
  const inv = new THREE.Matrix4();
  const rel = new THREE.Matrix4();
  const sides = {};
  for (const s of ['L', 'R']) {
    const node = ctx.car.node('door_' + s);
    const k = s === 'L' ? 1 : -1;
    const d = { pts: [], poly: [], last: new THREE.Quaternion(9, 0, 0, 0), node };
    sides[s] = d;
    // Fixed box used when the door model cannot be found
    d.poly.push([0.9 * k, 0.1], [1.15 * k, 0.1], [1.15 * k, 1.15], [0.9 * k, 1.15]);
    if (node) {
      node.updateWorldMatrix(true, true);
      inv.copy(node.matrixWorld).invert();
      const meshes = [];
      let total = 0;
      node.traverse((o) => {
        if (o.isMesh && !o.name.startsWith('hit_')) {
          meshes.push(o);
          total += o.geometry.attributes.position.count;
        }
      });
      const step = Math.max(1, Math.ceil(total / KEEP));
      let i = 0;
      for (const m of meshes) {
        rel.multiplyMatrices(inv, m.matrixWorld);
        const a = m.geometry.attributes.position;
        m.geometry.computeBoundingBox();
        const b = m.geometry.boundingBox;
        for (; i < a.count; i += step) d.pts.push(v.fromBufferAttribute(a, i).applyMatrix4(rel).clone());
        i -= a.count;
        for (let c = 0; c < 8 && step > 1 && a.count > 24; c++) {
          // Subsampling a large mesh misses sharp corners, so add the points nearest the corners of its bounding box
          let best = null;
          let bd = Infinity;
          for (let j = 0; j < a.count; j += Math.ceil(a.count / 4000)) {
            v.fromBufferAttribute(a, j);
            const q =
              (v.x - (c & 1 ? b.max.x : b.min.x)) ** 2 +
              (v.y - (c & 2 ? b.max.y : b.min.y)) ** 2 +
              (v.z - (c & 4 ? b.max.z : b.min.z)) ** 2;
            if (q < bd) {
              bd = q;
              best = v.clone();
            }
          }
          if (best) d.pts.push(best.applyMatrix4(rel));
        }
      }
    }
    ctx.colliders.addPoly('door_open_' + s, d.poly, () => ctx.car.doorAmount(s) > 0.04);
  }
  return {
    update() {
      for (const s of ['L', 'R']) {
        const d = sides[s];
        if (!d.pts.length || ctx.car.doorAmount(s) <= 0.04 || d.last.equals(d.node.quaternion)) continue;
        d.last.copy(d.node.quaternion);
        d.node.updateWorldMatrix(true, false);
        const p = [];
        for (const q of d.pts) {
          v.copy(q).applyMatrix4(d.node.matrixWorld);
          if (v.y > LOW && v.y < HIGH) p.push([v.x, v.z]);
        }
        if (p.length > 2) d.poly.splice(0, d.poly.length, ...hull(p));
      }
    },
    poly: (s) => sides[s].poly,
  };
}
