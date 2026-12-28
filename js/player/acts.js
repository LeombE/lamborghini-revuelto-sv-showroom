// Scripted camera moves: walking up to the door, getting in, getting out, switching seats, landing from the free
// camera.
// Each move is a generator script: every yield waits one frame and returns that frame's length in seconds, so the code
// reads top to bottom in the order things happen.
import * as THREE from 'three';
import { CAR, PLAYER } from '../config.js';
import { blend, clamp, damp, follow, lerp, wrap } from './math.js';
import { ENTER, EXIT, REACH, SWITCH, createMove } from './moves.js';
import { findRoute, isClear, isFree } from './nav.js';

export const SIGN = { L: 1, R: -1 };
export const OTHER = { L: 'R', R: 'L' };
const SEAT_AIM = [0.42, 0.52, 0.06]; // Point on the seat to look at while walking up to the door
// ZONE: area by the door opening where getting in can start directly; GOAL: area to aim for on approach (driver's side)
const ZONE = { x: [1.26, 1.85], z: [-0.65, 0.1] };
const GOAL = { x: [1.4, 1.62], z: [-0.4, -0.04] };
// TURN: max head turn speed while auto-walking (rad/s); KEEP: min distance to cabin parts while getting in or out
const POSE = ['x', 'y', 'z', 'pitch', 'roll', 'fov'];
const NONE = () => 0;
const TURN = 3.2;
const KEEP = 0.07;

// me: shared state from player.js (base = pose, vel = velocity, plus the submodules)
export function createActs(ctx, me) {
  const { base, vel, pos, walk, seat, orbit, feel, veil, free } = me;
  const { state, bus, car } = ctx;
  const near = new THREE.Vector3();
  const doorAt = (s) => car.doorAmount(s);
  const pose = (kind, side, duration, seatAt) => bus.emit('player:pose', { kind, side, duration, seatAt });

  // Play a keyframed move. until: a condition to keep waiting for after the end is reached (e.g. the door to open), for
  // at most limit seconds
  function* play(def, s, { end = null, until = null, limit = 5, carry = 1 } = {}) {
    const from = {
      x: vel.x * carry,
      y: vel.y * carry,
      z: vel.z * carry,
      yaw: clamp(vel.yaw, -TURN, TURN),
      pitch: clamp(vel.pitch, -1.5, 1.5),
    };
    const move = createMove(def, s, base, from, end);
    const shove = { x: 0, y: 0, z: 0 };
    let t = 0;
    let i = 0;
    free.yaw = free.pitch = 0;
    while (until ? !until() && t < limit : t < def.T) {
      const dt = yield;
      t += dt;
      move.at(Math.min(t, def.T), base);
      base.yaw += free.yaw;
      base.pitch += free.pitch;
      // The path already keeps clear; this is a safeguard in case the interior model changes
      near.set(base.x, base.y, base.z);
      seat.room.push(base.x > 0 ? 'L' : 'R', near, KEEP);
      for (const a in shove) {
        shove[a] = damp(shove[a], near[a] - base[a], 20, dt);
        base[a] += shove[a];
      }
      for (; i < def.cues.length && t >= def.cues[i][0]; i++) {
        if (def.cues[i][1] === 'step') bus.emit('player:step', { run: false });
        else feel.thump(def.cues[i][2]);
      }
    }
  }

  // Replaces the whole move under "reduced motion": a quick fade to dark, a cut to just short of the end point, then a
  // short straight glide in
  function* blink(change, from = [0, 0, 0]) {
    for (let t = 0; t < 0.12;) {
      t += yield;
      veil.value = t / 0.12;
    }
    change();
    const { x, y, z } = base;
    for (let t = 0; t < 0.36; t += yield) {
      const k = (1 - t / 0.36) ** 2;
      base.x = x + from[0] * k;
      base.y = y + from[1] * k;
      base.z = z + from[2] * k;
      veil.value = 1 - t / 0.24;
    }
    Object.assign(base, { x, y, z });
    veil.value = 0;
  }

  // Walk to the door opening while looking toward the seat; when nearly there, flow straight into getting in without
  // stopping. Returns false if there is no way to get there
  function* approach(s) {
    const k = SIGN[s];
    const ready = () => doorAt(s) > 0.9;
    const inZone = () => pos.x * k > ZONE.x[0] && pos.x * k < ZONE.x[1] && pos.z > ZONE.z[0] && pos.z < ZONE.z[1];
    if (inZone() && ready()) return true;
    const route = inZone()
      ? [[pos.x, pos.z]]
      : findRoute(ctx, [pos.x, pos.z], [clamp(pos.x * k, ...GOAL.x) * k, clamp(pos.z, ...GOAL.z)]);
    if (!route) return false;
    // Remaining distance
    const left = () =>
      route.reduce(
        (sum, p, i) => sum + Math.hypot(p[0] - (i ? route[i - 1][0] : pos.x), p[1] - (i ? route[i - 1][1] : pos.z)),
        0,
      );
    const speed = clamp(left() / 1.1, 1.9, 4.2);
    const yaw = { x: base.yaw, v: clamp(vel.yaw, -TURN, TURN) };
    const pitch = { x: base.pitch, v: 0 };
    free.yaw = free.pitch = 0;
    for (let t = 0; t < 6;) {
      while (route.length > 1 && Math.hypot(route[0][0] - pos.x, route[0][1] - pos.z) < 0.34) route.shift();
      const rest = left();
      if (inZone() && rest < Math.max(0.1, Math.min(0.45, walk.speed * 0.28)) && (ready() || t > 3)) return true;
      const dt = yield;
      t += dt;
      const [x, z] = route[0];
      const l = Math.hypot(x - pos.x, z - pos.z) || 1;
      const go = rest < 0.1 ? 0 : Math.min(1, rest / 0.45);
      me.stepped = true;
      walk.step(dt, ((x - pos.x) / l) * go, ((z - pos.z) / l) * go, { speed, calm: me.calm });
      base.x = pos.x;
      base.y = walk.eye;
      base.z = pos.z;
      // Turns at a steady rate even when facing away from the car, so the head never whips around
      const [ty, tp] = me.angleTo(SEAT_AIM[0] * k, SEAT_AIM[1], SEAT_AIM[2]);
      base.yaw = follow(yaw, yaw.x + clamp(wrap(ty + free.yaw - yaw.x), -0.34 * TURN, 0.34 * TURN), 0.34, dt);
      base.pitch = follow(pitch, tp + free.pitch, 0.3, dt);
      base.roll = damp(base.roll, 0, 8, dt);
      base.fov = damp(base.fov, PLAYER.fovWalk, 8, dt);
    }
    return false;
  }

  const sitPose = (s) => {
    const [x, y, z] = CAR.eye[s];
    Object.assign(base, { x, y, z, yaw: Math.PI, pitch: ENTER.look, roll: 0, fov: PLAYER.fovSeat });
  };
  const sit = (s) => {
    walk.halt();
    seat.reset();
    me.orbitSeat = null;
    me.zoom = PLAYER.fovSeat;
    state.set('seat', s);
    state.set('mode', 'seated');
  };
  const stand = (x, z) => {
    walk.reset(x, z);
    seat.reset();
    me.zoom = PLAYER.fovWalk;
    state.set('seat', null);
    state.set('mode', 'walk');
  };

  // Landing spot when getting out: if the default position is blocked, find the nearest free spot on the same side,
  // preferring one that can be reached in a straight line from the door opening. Returns the position and the heading
  // that faces the car
  function landing(s) {
    const k = SIGN[s];
    const [x0, , z0] = CAR.exit[s];
    const gate = [1.33 * k, -0.14];
    let spot = [x0, z0];
    let best = Infinity;
    if (!isFree(ctx, x0, z0, 0.33))
      for (let i = 0; i <= 14; i++)
        for (let j = -16; j <= 22; j++) {
          const x = (1.34 + i * 0.16) * k;
          const z = z0 + j * 0.16;
          const cost = Math.hypot(x - x0, z - z0) + (j > 0 ? 0.2 : 0);
          // A tight spot is better than landing on the other side of a wall
          if (cost < best && isFree(ctx, x, z, PLAYER.radius)) {
            const c = cost + (isFree(ctx, x, z, 0.34) ? 0 : 0.1) + (isClear(ctx, gate, [x, z], 0.1) ? 0 : 1.5);
            if (c < best) {
              best = c;
              spot = [x, z];
            }
          }
        }
    const [x, z] = spot;
    return { x, z, yaw: Math.atan2(x - 0.1 * k, z - 0.12) };
  }

  return {
    *enter(s) {
      state.set('mode', 'entering');
      me.holdDoor = s;
      const walked = me.calm ? false : yield* approach(s);
      walk.halt();
      if (walked) {
        pose('enter', s, ENTER.T, ENTER.seat);
        yield* play(ENTER, s);
      } else {
        pose('enter', s, 0.5, 0.2);
        yield* blink(() => sitPose(s), [0.12 * SIGN[s], 0.03, 0.02]);
      }
      sit(s);
    },
    *exit(s) {
      state.set('mode', 'exiting');
      me.holdDoor = s;
      state.set('door' + s, true);
      const open = me.calm ? 0.95 : 0.72;
      // Look toward the door and wait for it to lift
      if (me.calm) for (let t = 0; t < 5 && doorAt(s) <= open;) t += yield;
      else if (doorAt(s) <= open) yield* play(REACH, s, { until: () => doorAt(s) > open, carry: 0.4 });
      const to = landing(s);
      pose('exit', s, me.calm ? 0.5 : EXIT.T);
      if (me.calm)
        yield* blink(
          () => Object.assign(base, { ...to, y: PLAYER.height, pitch: EXIT.look, roll: 0, fov: PLAYER.fovWalk }),
          [-0.12 * SIGN[s], -0.05, 0],
        );
      else yield* play(EXIT, s, { end: { x: to.x, z: to.z, rel: wrap(to.yaw - Math.PI) }, carry: 0.4 });
      stand(to.x, to.z);
    },
    *switch(s) {
      state.set('mode', 'switching');
      pose('switch', s, me.calm ? 0.5 : SWITCH.T, me.calm ? 0.2 : SWITCH.seat);
      if (me.calm) yield* blink(() => sitPose(s), [0.12 * SIGN[OTHER[s]], 0, 0]);
      else yield* play(SWITCH, OTHER[s], { carry: 0.4 });
      sit(s);
    },
    // Land from the free camera and end up standing, facing the car
    *land() {
      const [x, z] =
        orbit.stand() ??
        ctx.colliders.resolve(Math.sin(orbit.azimuth) * 3, Math.cos(orbit.azimuth) * 4.6, PLAYER.radius);
      const to = {
        x,
        y: PLAYER.height,
        z,
        yaw: Math.atan2(x, z),
        pitch: Math.atan2(0.72 - PLAYER.height, Math.hypot(x, z)),
        roll: 0,
        fov: PLAYER.fovWalk,
      };
      if (me.calm) yield* blink(() => Object.assign(base, to), [Math.sin(to.yaw) * 0.15, 0, Math.cos(to.yaw) * 0.15]);
      else {
        const T = clamp(0.75 + 0.11 * Math.hypot(base.x - x, base.y - to.y, base.z - z), 0.85, 1.5);
        const from = {};
        free.yaw = free.pitch = 0;
        for (let t = 0; t < T;) {
          // Orbit momentum carries on while the pose gradually blends into standing
          const dt = yield;
          t += dt;
          orbit.step(dt, NONE, true, from);
          const k = blend(Math.min(1, t / T));
          for (const i of POSE) base[i] = lerp(from[i], to[i], k);
          base.yaw = from.yaw + wrap(to.yaw - from.yaw) * k + free.yaw;
          base.pitch += free.pitch;
        }
      }
      stand(x, z);
    },
    // Enter the free camera with a fade: under reduced motion, or wedged in behind a pillar
    *lift() {
      orbit.cut(Math.atan2(base.x, base.z));
      yield* blink(() => orbit.step(0, NONE, true, base));
    },
    // V while seated: fade to dark and cut to outside the car; press again to cut back to the seat
    *cut(out) {
      const s = state.get('seat');
      for (let t = 0; t < 0.16;) {
        t += yield;
        veil.value = t / 0.16;
      }
      if (out) {
        me.orbitSeat = s;
        state.set('mode', 'orbit');
        orbit.cut(0.62 * SIGN[s]);
        orbit.step(0, NONE, true, base);
      } else {
        sitPose(s);
        sit(s);
      }
      for (let t = 0; t < 0.3;) {
        const dt = yield;
        t += dt;
        veil.value = 1 - t / 0.3;
        if (out) orbit.step(dt, NONE, me.calm, base);
      }
      veil.value = 0;
    },
  };
}
