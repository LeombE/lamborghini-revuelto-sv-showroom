// While seated: leaning in, looking back, looking up and down. The head sits on a neck, so turning it also moves the
// eyes, unlike a camera that rotates in place.
import * as THREE from 'three';
import { CAR, HEAD } from '../config.js';
import { createClearance } from './clearance.js';
import { RAD, clamp, damp, lerp, ramp } from './math.js';

// Lean speed (m/s), maximum neck turn, eye distance from the pivot, minimum distance to the seat and roof
const SPEED = 0.46;
const TURN = 150 * RAD;
const NECK = 0.08;
const CLEAR = 0.085;
const side = (range, v) => (v < 0 ? -range[0] : range[1]);

export function createSeat(ctx) {
  const head = new THREE.Vector3();
  const v = new THREE.Vector3();
  const at = { x: 0, y: 0, z: 0, roll: 0 };
  const to = { x: 0, y: 0, z: 0, roll: 0 };
  const p = new THREE.Vector3();
  const room = createClearance(ctx);
  const api = {
    head,
    at,
    room,
    reset() {
      head.set(0, 0, 0);
      v.set(0, 0, 0);
      at.x = at.y = at.z = at.roll = 0;
    },
    // Turn the head: dYaw and dPitch are the requested amounts, rel is the angle from the car's nose (left is
    // positive). The turn gets heavier near the limit and finally stops
    turn(rel, pitch, dYaw, dPitch) {
      const soft = (room, d) => d * clamp(room / 0.3, 0, 1) ** 0.7;
      rel = clamp(rel + soft(dYaw > 0 ? TURN - rel : TURN + rel, dYaw), -TURN, TURN);
      const [lo, hi] = api.tilt(rel);
      return [rel, clamp(pitch + soft(dPitch > 0 ? hi - pitch : pitch - lo, dPitch), lo, hi)];
    },
    // Looking back leaves less room to look up and down
    tilt(rel) {
      const k = ramp(70 * RAD, TURN, Math.abs(rel));
      return [lerp(-78, -42, k) * RAD, lerp(58, 34, k) * RAD];
    },
    // f, r: the forward/back and left/right keys. Movement follows the view, so you lean toward whatever you are
    // looking at
    step(dt, f, r, rel, pitch, s) {
      const cp = Math.cos(pitch);
      const sx = Math.sin(rel);
      const cz = Math.cos(rel);
      const l = Math.max(1, Math.hypot(f, r));
      const want = [(sx * cp * f - cz * r) / l, (Math.sin(pitch) * f) / l, (cz * cp * f + sx * r) / l];
      const lim = [side(HEAD.x, head.x), side(HEAD.y, head.y), side(HEAD.z, head.z)];
      const n = [head.x / lim[0] ** 2, head.y / lim[1] ** 2, head.z / lim[2] ** 2];
      const nl = Math.hypot(...n);
      const rho = Math.hypot(head.x / lim[0], head.y / lim[1], head.z / lim[2]);
      // Ellipsoid boundary: the closer to it, the harder to push, but the head can still slide along it
      if (nl > 1e-6) {
        const out = (want[0] * n[0] + want[1] * n[1] + want[2] * n[2]) / nl;
        if (out > 0) {
          const k = (out * ramp(0.45, 1, rho)) / nl;
          want[0] -= n[0] * k;
          want[1] -= n[1] * k;
          want[2] -= n[2] * k;
        }
      }
      const rate = f || r ? 7 : 9;
      v.x = damp(v.x, want[0] * SPEED, rate, dt);
      v.y = damp(v.y, want[1] * SPEED, rate, dt);
      v.z = damp(v.z, want[2] * SPEED, rate, dt);
      head.addScaledVector(v, dt);
      const over = Math.hypot(
        head.x / side(HEAD.x, head.x),
        head.y / side(HEAD.y, head.y),
        head.z / side(HEAD.z, head.z),
      );
      if (over > 1) head.divideScalar(over);
      // The view follows the mouse at once; the head moves with a slight lag, more like a real neck
      place(rel, pitch, s);
      for (const k in at) at[k] = damp(at[k], to[k], 15, dt);
      return at;
    },
  };
  // Lean offset + shift from turning the head = how far the eye is from the seated reference point
  function place(rel, pitch, seat) {
    const a = Math.abs(rel);
    const s = Math.sign(rel);
    const e = CAR.eye[seat];
    const back = ramp(50 * RAD, TURN, a);
    const keep = 1 - 0.5 * back;
    const down = Math.sin(-pitch - 0.12) * 0.35;
    // When looking back, shift toward the side of the turn so the view passes beside the headrest
    to.x = head.x * keep + s * (NECK * Math.sin(a) + 0.1 * back) + Math.sin(rel) * 0.09 * down;
    to.y =
      head.y -
      0.03 * (head.z / HEAD.z[1]) ** 2 -
      0.02 * (head.x / HEAD.x[1]) ** 2 -
      0.012 * back -
      (down > 0 ? 0.1 * down : 0.03 * down);
    to.z = head.z * keep + NECK * (Math.cos(a) - 1) + 0.13 * back + Math.cos(rel) * 0.09 * down;
    to.x = clamp(to.x, -0.24, 0.24);
    to.y = clamp(to.y, HEAD.y[0] - 0.01, HEAD.y[1] + 0.01);
    to.z = Math.max(to.z, HEAD.z[0] - 0.01);
    // On contact, slide along the surface instead of pushing into it
    p.set(e[0] + to.x, e[1] + to.y, e[2] + to.z);
    if (room.push(seat, p, CLEAR) > 0) {
      p.x -= e[0];
      p.y -= e[1];
      p.z -= e[2];
      head.x += p.x - to.x;
      head.y += p.y - to.y;
      head.z += p.z - to.z;
      to.x = p.x;
      to.y = p.y;
      to.z = p.z;
    }
    // The head tilts slightly toward the side it leans to
    to.roll = 0.42 * (head.x * Math.cos(rel) - head.z * Math.sin(rel)) * keep;
  }
  return api;
}
