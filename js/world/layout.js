// Shape of the showroom: dimensions and geometry math only, no dependency on three. Shared by the web page
// (showroom.js, surfaces.js and others) and the offline light bake (bake/bake.mjs).
// After changing a dimension here, rerun the bake: node js/world/bake/bake.mjs
//
// Design: a ceiling slab "floats" inside a concrete box, with a ring of light slots left open around it and a
// parallelogram skylight cut into the middle. The slab rests on 12 leaning pillars that all tilt the same way around
// the car (seen from inside they always read as "/"), like a spinning vortex.
// Half width, half depth, height of the ceiling slab's underside, height of the skylight glass
export const ROOM = { x: 11, z: 12, h: 5.6, top: 6.3 };
// Edges of the ceiling slab; the ring outside it is the light slot, widest on the car's right and rear: the player's
// backdrop, which must be lit
export const ROOF = { x0: -8.4, x1: 9.4, z0: -10.3, z1: 10.5 };
// Large entrance door for cars, in the wall behind the player's spawn point
export const DOOR = { x0: -2.5, x1: 2.3, h: 3.2 };
export const LEAN = 0.55; // How far a leaning pillar shifts sideways per 1 m of height (about 29°)
// Skylight corners [x, z], clockwise in top view (-z up)
export const OCULUS = [
  [0.2, -8.2],
  [7.0, -5.2],
  [7.0, 4.6],
  [0.2, 1.6],
];

const V = {
  add: (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k],
  sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
  mul: (a, k) => [a[0] * k, a[1] * k, a[2] * k],
  dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
  cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
  len: (a) => Math.hypot(a[0], a[1], a[2]),
  norm: (a) => V.mul(a, 1 / Math.hypot(a[0], a[1], a[2])),
};
export { V as vec };
// Points toward the key light (the sun behind thin clouds): from above, behind and to the left of the car, about 53°
// high
export const SUN = V.norm([0.5, 0.8, -0.33]);
export const SUN_RADIUS = 0.045; // Angular radius of the key light (rad); sets how soft the shadow edges are

// Leaning pillars: the base is a rectangle [x0, x1, z0, z1]; lean = [dx, dz] per 1 m of height
const W = 1.6;
export const SLABS = [
  ...[8.6, 4.0, -0.6, -5.2].map((z) => ({ side: 'A', base: [-9.4, -8.0, z - W / 2, z + W / 2], lean: [0, -LEAN] })),
  ...[-9.4, -4.8, -0.2, 4.4].map((z) => ({ side: 'C', base: [8.0, 9.4, z - W / 2, z + W / 2], lean: [0, LEAN] })),
  ...[-5.6, 3.6].map((x) => ({ side: 'B', base: [x - W / 2, x + W / 2, -11.1, -9.9], lean: [LEAN, 0] })),
  ...[5.6, -3.6].map((x) => ({ side: 'D', base: [x - W / 2, x + W / 2, 9.9, 11.1], lean: [-LEAN, 0] })),
];
// The four corners [x, z] of a leaning pillar at height y, in top-view order: (x0,z1) (x1,z1) (x1,z0) (x0,z0)
export const slabCorners = ({ base: [x0, x1, z0, z1], lean: [lx, lz] }, y) =>
  [
    [x0, z1],
    [x1, z1],
    [x1, z0],
    [x0, z0],
  ].map(([x, z]) => [x + lx * y, z + lz * y]);

// Beams: one spans the light slot at the top of each leaning pillar and ties the ceiling slab to the outer wall, plus
// four more that are not above a pillar. They
// cut the incoming sunlight into separate slanted shafts. Each box is [x0, x1, z0, z1]
const RW = 0.46;
const slot = (s, c) =>
  ({
    A: [-ROOM.x, ROOF.x0, c - RW / 2, c + RW / 2],
    C: [ROOF.x1, ROOM.x, c - RW / 2, c + RW / 2],
    B: [c - RW / 2, c + RW / 2, -ROOM.z, ROOF.z0],
    D: [c - RW / 2, c + RW / 2, ROOF.z1, ROOM.z],
  })[s];
export const RIBS = [
  ...SLABS.map((s) => {
    const [x0, x1, z0, z1] = s.base;
    return {
      side: s.side,
      box: slot(
        s.side,
        s.side === 'A' || s.side === 'C' ? (z0 + z1) / 2 + s.lean[1] * ROOM.h : (x0 + x1) / 2 + s.lean[0] * ROOM.h,
      ),
    };
  }),
  ...[
    ['A', 10.1],
    ['C', -10.9],
    ['B', -7.2],
    ['D', 7.2],
  ].map(([side, c]) => ({ side, box: slot(side, c) })),
];

// The ceiling slab cut into 4 convex polygons (left of, right of, behind and in front of the skylight)
export const ROOF_PARTS = (() => {
  const { x0, x1, z0, z1 } = ROOF;
  const [a, b, c, d] = OCULUS;
  return [
    [
      [x0, z1],
      [a[0], z1],
      [a[0], z0],
      [x0, z0],
    ],
    [
      [b[0], z1],
      [x1, z1],
      [x1, z0],
      [b[0], z0],
    ],
    [a, b, [b[0], z0], [a[0], z0]],
    [[d[0], z1], [c[0], z1], c, d],
  ];
})();

// Every plane that gets drawn and baked. Each face:
//    kind  0 wall (formwork joints + tie holes) 1 leaning pillar 2 ceiling slab 3 narrow edge 4 floor 5 entrance door
//    pts   polygon vertices (counterclockwise as seen from the visible side); there can be several polygons
//    n, t, b  normal, u direction, v direction (unit vectors, t × b = n); uo = uv origin. uv is in meters
//    o, eu, ev  parameter plane of the lightmap: point = o + eu*a + ev*b, with a and b in 0–1
//    w  width of a leaning pillar face (its two edges are at u=0 and u=w), for edge wear; albedo is for the bake only
export function buildFaces() {
  const { x: X, z: Z, h: H, top: T } = ROOM;
  const faces = [];
  const add = (f) => {
    f.id = faces.length;
    f.seed = (faces.length * 0.61803398875) % 1;
    f.w ??= 0;
    faces.push(f);
    return f;
  };
  const rect = (name, kind, o, eu, ev, albedo, dens) => {
    const t = V.norm(eu);
    const b = V.norm(ev);
    return add({
      name,
      kind,
      pts: [[o, V.add(o, eu), V.add(V.add(o, eu), ev), V.add(o, ev)]],
      n: V.norm(V.cross(t, b)),
      t,
      b,
      uo: o,
      o,
      eu,
      ev,
      albedo,
      dens,
    });
  };
  rect('floor', 4, [-X, 0, Z], [2 * X, 0, 0], [0, 0, -2 * Z], 0.25, 8);
  rect('wallA', 0, [-X, 0, Z], [0, 0, -2 * Z], [0, T, 0], 0.42, 6);
  rect('wallB', 0, [-X, 0, -Z], [2 * X, 0, 0], [0, T, 0], 0.42, 6);
  rect('wallC', 0, [X, 0, -Z], [0, 0, 2 * Z], [0, T, 0], 0.42, 6);
  rect('wallD', 0, [X, 0, Z], [-2 * X, 0, 0], [0, T, 0], 0.42, 6);
  // Large entrance door for cars: four sliding steel panels mounted on the front wall
  rect('door', 5, [DOOR.x1, 0, Z - 0.012], [DOOR.x0 - DOOR.x1, 0, 0], [0, DOOR.h, 0], 0.18, 6);
  const c = rect('ceiling', 2, [ROOF.x0, H, ROOF.z0], [ROOF.x1 - ROOF.x0, 0, 0], [0, 0, ROOF.z1 - ROOF.z0], 0.42, 5);
  c.pts = ROOF_PARTS.map((p) => [...p].reverse().map(([x, z]) => [x, H, z]));
  const strip = (name, [x0, z0], [x1, z1]) => rect(name, 3, [x0, H, z0], [x1 - x0, 0, z1 - z0], [0, T - H, 0], 0.42, 5);
  // Side walls of the skylight (facing into the opening) and the outer edge of the ceiling slab (facing the outer
  // walls)
  const q = OCULUS;
  for (let i = 0; i < 4; i++) strip('reveal' + i, q[i], q[(i + 1) % 4]);
  const { x0: a0, x1: a1, z0: c0, z1: c1 } = ROOF;
  strip('edgeA', [a0, c0], [a0, c1]);
  strip('edgeB', [a1, c0], [a0, c0]);
  strip('edgeC', [a1, c1], [a1, c0]);
  strip('edgeD', [a0, c1], [a1, c1]);
  for (const r of RIBS) {
    // Beams: only the underside and the two side faces are drawn
    const [x0, x1, z0, z1] = r.box;
    const up = [0, T - H, 0];
    const along = r.side === 'A' || r.side === 'C';
    r.faces = [rect('rib', 3, [x0, H, z0], [x1 - x0, 0, 0], [0, 0, z1 - z0], 0.42, 6).id];
    if (along)
      r.faces.push(
        rect('rib', 3, [x0, H, z1], [x1 - x0, 0, 0], up, 0.42, 6).id,
        rect('rib', 3, [x1, H, z0], [x0 - x1, 0, 0], up, 0.42, 6).id,
      );
    else
      r.faces.push(
        rect('rib', 3, [x1, H, z1], [0, 0, z0 - z1], up, 0.42, 6).id,
        rect('rib', 3, [x0, H, z0], [0, 0, z1 - z0], up, 0.42, 6).id,
      );
  }
  for (const s of SLABS) {
    const p0 = slabCorners(s, 0);
    const p1 = slabCorners(s, H);
    const g = V.norm([s.lean[0], 1, s.lean[1]]);
    s.faces = p0.map((a, i) => {
      const b = p0[(i + 1) % 4];
      const a1 = p1[i];
      const b1 = p1[(i + 1) % 4];
      const o = [a[0], 0, a[1]];
      const e = [b[0] - a[0], 0, b[1] - a[1]];
      const n = V.norm(V.cross(e, g));
      const t = V.cross(g, n);
      return add({
        name: 'slab' + s.side,
        kind: 1,
        slab: s,
        pts: [[o, [b[0], 0, b[1]], [b1[0], H, b1[1]], [a1[0], H, a1[1]]]],
        n,
        t,
        b: g,
        uo: o,
        o,
        eu: e,
        ev: [s.lean[0] * H, H, s.lean[1] * H],
        w: V.dot(e, t),
        albedo: 0.42,
        dens: 7,
      }).id;
    });
  }
  return faces;
}

// Lightmap layout: each face takes one rectangle, with a 1 px border around it
export function packCharts(faces, width = 512) {
  const list = faces
    .map((f) => ({
      f,
      w: Math.max(4, Math.round(V.len(f.eu) * f.dens)),
      h: Math.max(4, Math.round(V.len(f.ev) * f.dens)),
    }))
    .sort((a, b) => b.h - a.h || b.w - a.w);
  let x = 0;
  let y = 0;
  let row = 0;
  for (const c of list) {
    if (x + c.w + 2 > width) {
      x = 0;
      y += row;
      row = 0;
    }
    c.f.chart = { x: x + 1, y: y + 1, w: c.w, h: c.h };
    x += c.w + 2;
    row = Math.max(row, c.h + 2);
  }
  return { width, height: y + row };
}

// Walking obstacle: the area a leaning pillar sweeps between the floor and head height (the leaning side would hit your
// head, so it has to be included)
export function slabFootprint(s, head = 1.75) {
  const a = slabCorners(s, 0);
  const b = slabCorners(s, head);
  const all = [...a, ...b];
  const xs = all.map((p) => p[0]);
  const zs = all.map((p) => p[1]);
  return [Math.min(...xs), Math.min(...zs), Math.max(...xs), Math.max(...zs)];
}
