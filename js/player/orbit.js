// Free camera: a display view that orbits the car. Drag, or move the mouse with the pointer locked, to rotate; wheel
// and W/S to move closer or farther; A/D to orbit; Q/E to go up and down. It coasts after release and starts turning
// slowly by itself after 8 s without input.
import * as THREE from 'three';
import { ROOM, SLABS } from '../world/layout.js';
import { RAD, TAU, clamp, damp, follow, lerp, ramp, settle, wrap } from './math.js';
import { isClear, isFree } from './nav.js';

// Orbit center height, FOV, max distance, min and max height, idle seconds, auto-rotate speed, gap to walls
const CY = 0.58;
const FOV = 42;
const FAR = 8.6;
const LOW = 0.2;
const HIGH = 4.8;
const IDLE = 8;
const SPIN = 5.5 * RAD;
const GAP = 0.35;
// Table of the surroundings: N azimuth cells × M elevation cells, 9° of elevation per cell
const N = 90;
const M = 10;
const TILT = 9 * RAD;
// Rounded max and min: limits are eased into rather than hit
const softMax = (a, b, s) => 0.5 * (a + b + Math.sqrt((a - b) ** 2 + s * s));
const softMin = (a, b, s) => -softMax(-a, -b, s);
const NONE = () => 0;
// The leaning pillars: how deep a point is inside each of the four sides, with gap added all around
const depths = ({ base: [x0, x1, z0, z1], lean: [lx, lz] }, { x, y, z }, gap) => [
  x - x0 - lx * y + gap,
  x1 + lx * y + gap - x,
  z - z0 - lz * y + gap,
  z1 + lz * y + gap - z,
];
const inPillar = (p, gap) => SLABS.some((s) => Math.min(...depths(s, p, gap)) > 0);
// Keep the camera out of the walls and slide it out of a pillar through the nearest side
const slideOff = (p, gap) => {
  p.x = clamp(p.x, gap - ROOM.x, ROOM.x - gap);
  p.z = clamp(p.z, gap - ROOM.z, ROOM.z - gap);
  for (const s of SLABS) {
    const d = depths(s, p, gap);
    const k = Math.min(...d);
    if (k > 0) p[k === d[0] || k === d[1] ? 'x' : 'z'] += k === d[0] || k === d[2] ? -k : k;
  }
};
export function createOrbit(ctx) {
  const az = { x: 0, v: 0 };
  const el = { x: 0.2, v: 0 };
  const d = { x: 6, v: 0 };
  const goal = { az: 0, el: 0.2, d: 6 };
  const rate = { az: 0, el: 0, d: 0 };
  const room = new Float64Array(N * M);
  const pose = {};
  let t = 0;
  let idle = 0;
  let auto = 0;
  let dir = 1;
  let flick = 0;
  let moved = 0;
  let off = {};
  const open = () => Math.max(ctx.car.doorAmount('L'), ctx.car.doorAmount('R'));

  // How close the camera may get: the car is wrapped in a rounded shell, which is taller and wider while a door is open
  const near = (a, e) => {
    const o = open();
    const p = 4;
    const x = Math.abs(Math.sin(a) * Math.cos(e)) / lerp(1.42, 1.62, o);
    const z = Math.abs(Math.cos(a) * Math.cos(e)) / 2.95;
    const y = Math.abs(Math.sin(e)) / (e > 0 ? lerp(1.02, 1.72, o) : 1.02);
    return (x ** p + y ** p + z ** p) ** (-1 / p);
  };
  // How far the camera can back away (walls, leaning pillars, ceiling): cast one ray per azimuth and
  // elevation to measure it, then smooth sudden changes into gentle slopes, so the camera eases in before it reaches a
  // pillar instead of jumping. The showroom never changes, so measuring once at load is enough
  function survey() {
    const ray = new THREE.Raycaster();
    const from = new THREE.Vector3();
    const to = new THREE.Vector3();
    const raw = new Float64Array(N * M);
    const solid = [];
    ctx.world.group.updateMatrixWorld(true);
    ctx.world.group.traverseVisible((o) => {
      if (o.isMesh && o.layers.isEnabled(0) && !o.userData.ghost) solid.push(o);
    });
    for (let i = 0; i < N; i++) {
      const a = (i / N) * TAU;
      const sx = Math.sin(a);
      const sz = Math.cos(a);
      const r0 = near(a, 0) + 0.15;
      let r = r0;
      while (r < FAR + 1 && isFree(ctx, sx * r, sz * r, 0.32)) r += 0.2;
      const flat = Math.max(r - 0.2, r0);
      for (let j = 0; j < M; j++) {
        const e = j * TILT;
        const c = Math.cos(e);
        const n = near(a, e);
        to.set(sx * c, Math.sin(e), sz * c);
        ray.set(from.set(0, CY, 0).addScaledVector(to, n), to);
        ray.far = FAR;
        const h = ray.intersectObjects(solid, false)[0];
        raw[i * M + j] = Math.min(
          FAR,
          flat / Math.max(0.15, c),
          (HIGH - CY) / Math.max(0.01, Math.sin(e)),
          h ? n + h.distance - GAP / Math.max(0.5, Math.abs(h.face.normal.dot(to))) : Infinity,
        );
      }
    }
    const mod = (i) => (i + N) % N;
    const ease = (src, at, len, reach, step, slope) => {
      const out = src.slice();
      for (let i = 0; i < len; i++)
        for (let k = -reach; k <= reach; k++) at(i, i + k, slope * Math.abs(k) * step, src, out);
      return out;
    };
    let t = raw;
    for (let j = 0; j < M; j++)
      t = ease(
        t,
        (i, k, add, src, out) => {
          out[i * M + j] = Math.min(out[i * M + j], src[mod(k) * M + j] + add);
        },
        N,
        N >> 1,
        TAU / N,
        1.5,
      );
    for (let i = 0; i < N; i++)
      t = ease(
        t,
        (j, k, add, src, out) => {
          if (k >= 0 && k < M) out[i * M + j] = Math.min(out[i * M + j], src[i * M + k] + add);
        },
        M,
        M,
        TILT,
        3,
      );
    const W = [1, 6, 15, 20, 15, 6, 1];
    for (let i = 0; i < N; i++)
      for (let j = 0; j < M; j++) room[i * M + j] = W.reduce((q, w, k) => q + w * t[mod(i + k - 3) * M + j], 0) / 64;
  }
  const far = (a, e) => {
    const u = ((((a / TAU) % 1) + 1) % 1) * N;
    const i = Math.floor(u) % N;
    const w = clamp(e / TILT, 0, M - 1.001);
    const j = Math.floor(w);
    const row = (q) => lerp(room[(q % N) * M + j], room[(q % N) * M + j + 1], w - j);
    return Math.max(near(a, e) + 0.1, lerp(row(i), row(i + 1), u - Math.floor(u)));
  };

  survey();

  // Compute the camera from azimuth, elevation and distance. Up close it looks at the part of the body nearest the
  // camera; from farther away, at the whole car
  function aim(out) {
    const lo = near(az.x, el.x);
    const D = softMax(softMin(d.x, far(az.x, el.x), 0.4), lo, 0.3);
    const c = Math.cos(el.x);
    out.x = Math.sin(az.x) * c * D;
    out.y = Math.max(LOW, CY + Math.sin(el.x) * D);
    out.z = Math.cos(az.x) * c * D;
    const k = 1 - ramp(0.2, 3.4, D - lo);
    const tx = clamp(out.x * 0.28, -0.5, 0.5) * k;
    const ty = 0.56 + 0.1 * (1 - k);
    const tz = clamp(out.z * 0.62, -1.7, 1.7) * k;
    out.yaw = Math.atan2(out.x - tx, out.z - tz);
    out.pitch = Math.atan2(ty - out.y, Math.hypot(out.x - tx, out.z - tz));
    out.roll = 0;
    out.fov = FOV;
    return out;
  }
  // While the camera is still flying out, input takes effect only gradually, so that it stays on the way that was checked
  const grip = () => ramp(0.3, 1.2, t);
  // One step of the flight, without looking out for pillars
  function fly(dt, key, reduced, out) {
    t += dt;
    const f = key('KeyW', 'ArrowUp') - key('KeyS', 'ArrowDown');
    const r = key('KeyD', 'ArrowRight') - key('KeyA', 'ArrowLeft');
    const u = key('KeyE') - key('KeyQ');
    if (f || r || u) idle = 0;
    else idle += dt;
    rate.az = damp(rate.az, r * grip() * 1.15, 5, dt);
    rate.el = damp(rate.el, u * grip() * 0.6, 5, dt);
    rate.d = damp(rate.d, -f * grip() * 0.75, 5, dt);
    // Flick the mouse and the camera glides on a little farther
    flick = moved ? damp(flick, clamp((moved / dt) * 0.45, -2.5, 2.5), 18, dt) : flick * Math.exp(-3.6 * dt);
    if (moved || r) dir = Math.sign(moved || r);
    moved = 0;
    auto = damp(auto, idle > IDLE && !reduced ? 1 : 0, idle > IDLE ? 0.7 : 6, dt);
    goal.az += (rate.az + (r ? 0 : flick * 0.4) + auto * dir * SPIN) * dt;
    goal.el += rate.el * dt;
    if (f) goal.d = Math.min(goal.d, far(az.x, el.x));
    goal.d *= Math.exp(rate.d * dt);
    goal.az = clamp(goal.az, az.x - 1.3, az.x + 1.3);
    const hi = 76 * RAD;
    const lo = Math.asin(clamp((LOW + 0.04 - CY) / Math.max(1, d.x), -1, 1));
    goal.el = clamp(goal.el, lo, hi);
    goal.d = clamp(goal.d, near(goal.az, goal.el), FAR);
    const lag = lerp(0.62, 0.17, ramp(0.2, 1.6, t));
    follow(az, goal.az, lag, dt);
    follow(el, goal.el, lag, dt);
    follow(d, goal.d, lag * 1.25, dt);
    aim(out);
    for (const k in off) out[k] += off[k](t);
    return out;
  }
  return {
    get blending() {
      return t < 1.3;
    },
    get azimuth() {
      return az.x;
    },
    // Enter from any position: pick up the camera exactly where it is, turn the view smoothly toward the car, then ease
    // back to a comfortable distance. Returns false when there is no free way out, wedged in behind a pillar
    start(from, vel) {
      const y = from.y - CY;
      const r = Math.hypot(from.x, y, from.z) || 1;
      const h = Math.max(0.3, Math.hypot(from.x, from.z));
      const begin = (a, go) => {
        az.x = a;
        el.x = Math.asin(clamp(y / r, -1, 1));
        d.x = clamp(r, near(az.x, el.x), far(az.x, el.x));
        az.v = (go * (vel.x * from.z - vel.z * from.x)) / (h * h);
        d.v = (go * (vel.x * from.x + vel.z * from.z)) / r;
        el.v = 0;
        goal.az = az.x + az.v * 0.25;
        goal.d = clamp(r, 5.2, 7);
        goal.el = clamp(el.x, 7 * RAD, 20 * RAD);
        rate.az = rate.el = rate.d = flick = auto = idle = moved = t = 0;
        aim(pose);
        off = { yaw: settle(wrap(from.yaw - pose.yaw), clamp(vel.yaw, -2, 2), 1.15) };
        for (const k of ['x', 'y', 'z', 'pitch', 'roll', 'fov']) off[k] = settle(from[k] - pose[k], 0, 1.15);
      };
      // Fly the first moments ahead of time to see whether the way is free
      const free = () => {
        if (!isClear(ctx, [from.x, from.z], [pose.x, pose.z], 0.12)) return false;
        while (t < 1.3) if (inPillar(fly(0.05, NONE, true, pose), 0.15)) return false;
        return true;
      };
      // Behind a pillar, come out around the side of it: try directions farther and farther to both sides, first with
      // the walking speed carried over, then from a standstill
      const a0 = Math.atan2(from.x, from.z);
      for (let i = 0; i < 40; i++)
        for (const go of [1, 0]) {
          const a = a0 + (i % 2 ? 1 : -1) * Math.ceil(i / 2) * 0.08;
          begin(a, go);
          if (!free()) continue;
          begin(a, go);
          return true;
        }
      return false;
    },
    // Cut directly to a good-looking viewpoint (used when leaving from inside the car)
    cut(a) {
      az.x = goal.az = a;
      el.x = goal.el = 11 * RAD;
      d.x = 5.0;
      goal.d = 6.1;
      az.v = el.v = d.v = 0;
      rate.az = rate.el = rate.d = flick = auto = idle = 0;
      t = 0.7;
      off = {};
    },
    look(dx, dy, sens) {
      const k = 0.0021 * sens * grip();
      goal.az -= dx * k;
      goal.el += dy * k * 0.8;
      moved -= dx * k;
      if (dx || dy) idle = 0;
    },
    zoom(n) {
      goal.d = Math.min(goal.d, far(az.x, el.x)) * 1.1 ** n;
      idle = 0;
    },
    step(dt, key, reduced, out) {
      fly(dt, key, reduced, out);
      slideOff(out, 0.1);
      return out;
    },
    // Where to stand on leaving: a free spot in the same direction, one step from the car; if blocked, search to both
    // sides
    stand() {
      for (let i = 0; i < 40; i++)
        for (const m of [1, 0.88, 1.15]) {
          const a = goal.az + (i % 2 ? 1 : -1) * Math.ceil(i / 2) * 0.16;
          const r = ((Math.abs(Math.sin(a)) / 2.75) ** 4 + (Math.abs(Math.cos(a)) / 4.25) ** 4) ** -0.25 * m;
          const x = Math.sin(a) * r;
          const z = Math.cos(a) * r;
          if (isFree(ctx, x, z, 0.34)) return [x, z];
        }
      return null;
    },
  };
}
