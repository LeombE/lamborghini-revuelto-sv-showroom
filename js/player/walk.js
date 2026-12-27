// Walking: inertia, fast walk, crouching, step bob, sliding along walls. Manual walking and the automatic walk to the
// car door share the same code.
import { PLAYER } from '../config.js';
import { clamp, damp, follow, lerp, ramp } from './math.js';

// How quickly walking stops and starts (per second), crouched walking speed (m/s)
const STOP = 12;
const GO = 9.5;
const CROUCH_SPEED = 0.95;
export function createWalk(ctx, pos) {
  const v = { x: 0, z: 0 };
  const eye = { x: PLAYER.height, v: 0 };
  const bob = { x: 0, y: 0, roll: 0, amp: 0 };
  let phase = 0.5;
  let foot = 0;
  let moving = false;
  const land = (run, extra) => {
    foot ^= 1;
    ctx.bus.emit('player:step', { run, foot, ...extra });
  };
  // Push out of obstacles. Wedged between two things, the position would jitter back and forth, so check the result
  // once more and stay put if it is not stable
  const place = (x, z) => {
    const R = PLAYER.radius;
    const a = ctx.colliders.resolve(x, z, R);
    const b = ctx.colliders.resolve(a[0], a[1], R);
    if (Math.hypot(a[0] - b[0], a[1] - b[1]) < 0.002) return a;
    const c = ctx.colliders.resolve(pos.x, pos.z, R);
    return Math.hypot(c[0] - pos.x, c[1] - pos.z) < 0.002 ? c : b;
  };
  const sway = (k, dt) => {
    bob.amp = damp(bob.amp, k, k > bob.amp ? 6 : 9, dt);
    const s = Math.sin(phase * Math.PI);
    const c = Math.cos(phase * Math.PI * 2);
    bob.y = -0.0105 * bob.amp * c;
    bob.x = 0.006 * bob.amp * s;
    bob.roll = -0.0016 * bob.amp * s;
  };
  return {
    v,
    bob,
    get eye() {
      return eye.x;
    },
    set eye(h) {
      eye.x = h;
      eye.v = 0;
    },
    get speed() {
      return Math.hypot(v.x, v.z);
    },
    halt() {
      v.x = v.z = 0;
      moving = false;
    },
    reset(x, z, h = PLAYER.height) {
      [x, z] = ctx.colliders.resolve(x, z, PLAYER.radius);
      pos.set(x, 0, z);
      eye.x = h;
      eye.v = v.x = v.z = 0;
      bob.amp = 0;
      phase = 0.5;
      moving = false;
    },
    // wx, wz: desired direction (length 0–1); speed: desired speed
    step(dt, wx, wz, { speed = PLAYER.walk, crouch = false, calm = false } = {}) {
      const want = Math.hypot(wx, wz);
      const top = crouch ? Math.min(speed, CROUCH_SPEED) : speed;
      const rate = want > 0.01 ? GO : STOP;
      v.x = damp(v.x, wx * top, rate, dt);
      v.z = damp(v.z, wz * top, rate, dt);
      if (want < 0.01 && Math.hypot(v.x, v.z) < 0.015) v.x = v.z = 0;
      const x0 = pos.x;
      const z0 = pos.z;
      const tx = x0 + v.x * dt;
      const tz = z0 + v.z * dt;
      const [x, z] = place(tx, tz);
      // On a hit, remove only the part of the velocity that points into the obstacle; the rest keeps sliding along it
      const nx = x - tx;
      const nz = z - tz;
      const n = Math.hypot(nx, nz);
      if (n > 1e-6) {
        const into = (v.x * nx + v.z * nz) / n;
        if (into < 0) {
          v.x -= (into * nx) / n;
          v.z -= (into * nz) / n;
        }
      }
      pos.x = x;
      pos.z = z;
      follow(eye, crouch ? PLAYER.crouch : PLAYER.height, 0.17, dt);
      // Gait: the faster the walk, the longer the stride. Phase at a whole number = foot lands (head lowest), halfway =
      // on one leg (head highest)
      const real = Math.min(this.speed, Math.hypot(x - x0, z - z0) / Math.max(dt, 1e-4));
      const run = real > (PLAYER.walk + PLAYER.run) / 2;
      const stride = crouch ? 0.52 : lerp(0.72, 1.16, ramp(1.2, PLAYER.run, real));
      if (real > 0.2) {
        if (!moving && bob.amp < 0.02) phase = 0.5;
        const p = phase + (real * dt) / stride;
        if (Math.floor(p) !== Math.floor(phase)) land(run, { crouch });
        phase = p;
        moving = true;
      } else if (moving && real < 0.08) {
        const f = phase % 1;
        if (f > 0.3 && f < 0.92) land(false, { crouch, soft: true });
        moving = false;
      } // When stopping, the foot still in the air has to land too
      sway(calm ? 0 : clamp(real / PLAYER.walk, 0, 1.5) * (crouch ? 0.7 : 1), dt);
    },
    fade: (dt) => sway(0, dt), // When not walking, the bob settles by itself
  };
}
