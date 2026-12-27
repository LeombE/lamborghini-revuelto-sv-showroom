// Scripts for the camera moves: getting in, getting out, switching seats. Only the left side (driver's seat) is written
// out; the right side is mirrored automatically.
// One keyframe per line: [seconds, x, y, z, yaw, pitch, roll]. Positions are in meters. Yaw 0 = looking at the car's
// nose, negative = turned into the car; negative pitch = looking down; positive roll = head tilted toward the outside
// of the car. Angles are in degrees
import { CAR, PLAYER } from '../config.js';
import { RAD, ramp, settle, spline, wrap } from './math.js';
// Seated eye point, exit spot, standing eye height, top of the door opening (the head has to duck under it)
const [EX, EY, EZ] = CAR.eye.L;
const [OX, , OZ] = CAR.exit.L;
const H = PLAYER.height;
const TOP = 1.0;

// Getting in: approach the door opening sideways → duck under the roof → sit down → straighten the head and look ahead
export const ENTER = {
  T: 2.25,
  seat: 1.5,
  look: -7 * RAD,
  xz: 0.95,
  y: 1.15,
  turn: 1.0,
  fov: PLAYER.fovSeat,
  keys: [
    [0.0, 1.46, H, -0.15, -76, -43, 0],
    [0.4, 1.31, 1.57, -0.16, -70, -44, 2],
    [0.82, 1.03, TOP + 0.22, -0.1, -60, -40, 6],
    [1.18, 0.77, TOP - 0.05, 0.0, -46, -33, 8],
    [1.5, 0.54, TOP - 0.135, EZ + 0.04, -28, -25, 5],
    [1.82, EX + 0.035, EY - 0.045, EZ + 0.03, -9, -14, 1.5],
    [2.25, EX, EY, EZ, 0, -7, 0],
  ],
  cues: [
    [0.34, 'step'],
    [1.5, 'thump', 0.17],
  ],
};

// Getting out: glance out past the sill → duck out → stand up and turn to face the car. Faster than getting in
export const EXIT = {
  T: 1.65,
  look: -24 * RAD,
  xz: 0.5,
  y: 0.5,
  turn: 0.75,
  fov: PLAYER.fovWalk,
  keys: [
    [0.0, EX, EY, EZ, 0, -7, 0],
    [0.3, 0.48, TOP - 0.11, EZ + 0.03, 16, -26, 4],
    [0.6, 0.72, TOP - 0.1, 0.02, 6, -32, 8],
    [0.9, 1.02, TOP + 0.13, -0.09, -22, -30, 5],
    [1.24, 1.37, 1.5, -0.13, -58, -26, 1.5],
    // The audio module adds the two landing footsteps on the player:pose event
    [1.65, OX, H, OZ, -80, -24, 0],
  ],
  cues: [],
};

// While waiting for the door to open: turn the head to the door, hand reaching out to push it
export const REACH = {
  T: 0.75,
  xz: 0.75,
  y: 0.75,
  turn: 0.75,
  fov: PLAYER.fovSeat,
  keys: [
    [0, EX, EY, EZ, 0, -7, 0],
    [0.75, EX + 0.005, EY - 0.01, EZ + 0.02, 38, -15, 1],
  ],
  cues: [],
};

// Switching seats: lower the head a little and move across above the center tunnel
export const SWITCH = {
  T: 1.3,
  seat: 1.0,
  xz: 0.45,
  y: 0.45,
  turn: 0.7,
  fov: PLAYER.fovSeat,
  keys: [
    [0.0, EX, EY, EZ, 0, -7, 0],
    [0.3, EX - 0.1, EY - 0.04, EZ + 0.05, -30, -25, -4],
    [0.64, 0.01, EY - 0.08, EZ + 0.09, -42, -30, -6],
    [0.98, 0.1 - EX, EY - 0.05, EZ + 0.05, -22, -18, -2.5],
    [1.3, -EX, EY, EZ, 0, -7, 0],
  ],
  cues: [[1.0, 'thump', 0.1]],
};

// Continue from the current pose (from, with its velocity) into the script. end: pass { x, z, rel } when the end point
// has to shift a little; the second half gradually blends over to it
export function createMove(def, sideName, from, vel, end = null) {
  const s = sideName === 'L' ? 1 : -1;
  const ts = def.keys.map((k) => k[0]);
  const last = def.keys.at(-1);
  const ch = (i, u = 1) =>
    spline(
      ts,
      def.keys.map((k) => k[i] * u),
    );
  const X = ch(1);
  const Y = ch(2);
  const Z = ch(3);
  const A = ch(4, RAD);
  const P = ch(5, RAD);
  const R = ch(6, RAD);
  const rel = wrap((from.yaw - Math.PI) * s);
  // Larger turns take longer, so the head never whips around
  const d0 = wrap(rel - A(0));
  const turn = Math.min(def.T * 0.95, def.turn * (1 + 0.32 * Math.abs(d0)));
  // Settle faster when arriving at a run, so the player does not overshoot into the door
  const xz = def.xz / (1 + 0.28 * Math.hypot(vel.x, vel.z));
  const dx = settle(from.x * s - X(0), vel.x * s, xz);
  const dy = settle(from.y - Y(0), vel.y, def.y);
  const dz = settle(from.z - Z(0), vel.z, xz);
  const da = settle(d0, vel.yaw * s, turn);
  const dp = settle(from.pitch - P(0), vel.pitch, turn);
  const dr = settle(from.roll * s - R(0), 0, turn);
  const df = settle(from.fov - def.fov, 0, Math.min(def.T, 1.2));
  const ex = end ? end.x * s - last[1] : 0;
  const ez = end ? end.z - last[3] : 0;
  const ea = end?.rel != null ? end.rel * s - last[4] * RAD : 0;
  return {
    T: def.T,
    at(t, out) {
      const k = end ? ramp(def.T * 0.45, def.T, t) : 0;
      out.x = s * (X(t) + dx(t) + ex * k);
      out.y = Y(t) + dy(t);
      out.z = Z(t) + dz(t) + ez * k;
      out.yaw = Math.PI + s * (A(t) + da(t) + ea * k);
      out.pitch = P(t) + dp(t);
      out.roll = s * (R(t) + dr(t));
      out.fov = def.fov + df(t);
    },
  };
}
