// Collision in the top-down plane: the player is a circle, obstacles are convex polygons or rectangles. The floor is
// flat, so 2D is enough, and it is very robust.
const closest = (ax, az, bx, bz, px, pz) => {
  const dx = bx - ax;
  const dz = bz - az;
  const l = dx * dx + dz * dz || 1e-9;
  const t = Math.max(0, Math.min(1, ((px - ax) * dx + (pz - az) * dz) / l));
  return [ax + dx * t, az + dz * t];
};
const inside = (pts, x, z) => {
  let c = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const [xi, zi] = pts[i];
    const [xj, zj] = pts[j];
    if (zi > z !== zj > z && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi) c = !c;
  }
  return c;
};
export function createColliders() {
  const solids = new Map();
  let room = null;
  return {
    // Room boundary: the player must stay inside this convex polygon
    setRoom(points) {
      room = points;
    },
    addPoly(id, points, enabled = () => true) {
      solids.set(id, { points, enabled });
      return () => solids.delete(id);
    },
    addBox(id, minX, minZ, maxX, maxZ, enabled) {
      return this.addPoly(
        id,
        [
          [minX, minZ],
          [maxX, minZ],
          [maxX, maxZ],
          [minX, maxZ],
        ],
        enabled,
      );
    },
    has: (id) => solids.has(id),
    // Push the center of the circle to a valid position; returns [x, z]
    resolve(x, z, r) {
      for (let pass = 0; pass < 4; pass++) {
        let moved = false;
        for (const { points, enabled } of solids.values()) {
          if (!enabled()) continue;
          let best = null;
          let bd = Infinity;
          for (let i = 0, j = points.length - 1; i < points.length; j = i++) {
            const q = closest(points[j][0], points[j][1], points[i][0], points[i][1], x, z);
            const d = Math.hypot(x - q[0], z - q[1]);
            if (d < bd) {
              bd = d;
              best = q;
            }
          }
          const isIn = inside(points, x, z);
          if (!isIn && bd >= r) continue;
          let nx = x - best[0];
          let nz = z - best[1];
          const l = Math.hypot(nx, nz) || 1e-6;
          nx /= l;
          nz /= l;
          if (isIn) {
            nx = -nx;
            nz = -nz;
          }
          x = best[0] + nx * (r + 1e-4);
          z = best[1] + nz * (r + 1e-4);
          moved = true;
        }
        if (room) {
          const cx = room.reduce((a, p) => a + p[0], 0) / room.length;
          const cz = room.reduce((a, p) => a + p[1], 0) / room.length;
          for (let i = 0, j = room.length - 1; i < room.length; j = i++) {
            const [ax, az] = room[j];
            const [bx, bz] = room[i];
            let nx = bz - az;
            let nz = ax - bx;
            const l = Math.hypot(nx, nz) || 1e-6;
            nx /= l;
            nz /= l;
            if ((cx - ax) * nx + (cz - az) * nz < 0) {
              nx = -nx;
              nz = -nz;
            }
            const d = (x - ax) * nx + (z - az) * nz;
            if (d < r) {
              x += nx * (r - d + 1e-4);
              z += nz * (r - d + 1e-4);
              moved = true;
            }
          }
        }
        if (!moved) break;
      }
      return [x, z];
    },
  };
}
