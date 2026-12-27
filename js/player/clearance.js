// Keeps the head out of the seats, headrests, steering wheel, roof and closed windows: picks out the small part of the
// cabin model within reach of the head, queries the nearest face, and pushes the head away when it gets too close. It
// measures the real model, so nothing here has to change when the interior changes shape.
import * as THREE from 'three';
import { MeshBVH } from 'three-mesh-bvh';
import { CAR } from '../config.js';
// Relative to the eye position (x positive = toward the outside of the car); only triangles in this box are collected
const BOX = [
  [-0.36, -0.36, -0.34],
  [0.5, 0.26, 0.56],
];

export function createClearance(ctx) {
  const v = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
  const tri = new THREE.Box3();
  const hit = {};
  const dir = new THREE.Vector3();
  const body = {};
  const door = {};
  const doors = ['L', 'R'].map((s) => ctx.car.node('door_' + s));
  // Collect the triangles under root that fall inside area into a structure with fast closest-point queries
  function collect(root, area, skip) {
    const pts = [];
    (function walk(o) {
      if (skip.includes(o) || o.name.startsWith('hit_')) return;
      if (o.isMesh) {
        const g = o.geometry;
        const p = g.attributes.position;
        const ix = g.index;
        const n = ix ? ix.count : p.count;
        if (!g.boundingBox) g.computeBoundingBox();
        if (tri.copy(g.boundingBox).applyMatrix4(o.matrixWorld).intersectsBox(area))
          for (let i = 0; i < n; i += 3) {
            for (let k = 0; k < 3; k++)
              v[k].fromBufferAttribute(p, ix ? ix.getX(i + k) : i + k).applyMatrix4(o.matrixWorld);
            if (tri.setFromPoints(v).intersectsBox(area)) for (const q of v) pts.push(q.x, q.y, q.z);
          }
      }
      o.children.forEach(walk);
    })(root);
    if (!pts.length) return null;
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(pts), 3));
    return new MeshBVH(g);
  }
  ctx.car.root.updateWorldMatrix(true, true);
  ['L', 'R'].forEach((s, i) => {
    const [x, y, z] = CAR.eye[s];
    const area = new THREE.Box3().setFromPoints(
      BOX.map((b) => new THREE.Vector3(x + b[0] * (i ? -1 : 1), y + b[1], z + b[2])),
    );
    // The door only counts while it is closed
    body[s] = collect(ctx.car.root, area, doors);
    door[s] = doors[i] && collect(doors[i], area, []);
  });
  return {
    // Push point p (car coordinates) until it is at least min meters from every surface; returns how far it was pushed
    push(s, p, min) {
      let moved = 0;
      const list = [body[s], ctx.car.doorAmount(s) < 0.05 && door[s]].filter(Boolean);
      for (let i = 0; i < 5; i++) {
        let step = 0;
        for (const b of list) {
          const h = b.closestPointToPoint(p, hit, 0, min);
          if (h && h.distance < min - 1e-5 && h.distance > 1e-5) {
            step += min - h.distance;
            p.add(
              dir
                .copy(p)
                .sub(h.point)
                .multiplyScalar((min - h.distance) / h.distance),
            );
          }
        }
        moved += step;
        if (!step) break;
      }
      return moved;
    },
  };
}
