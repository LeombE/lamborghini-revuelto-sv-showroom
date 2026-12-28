// Coordinates the first-person camera: walking, getting in, moving while seated, switching seats, getting out, free
// camera.
//   me.base  where the eye is and where it looks; set by the current mode, or by the script during a move (acts.js)
//   walk.bob, feel  step bob, breathing and vibration added on top of base
//   apply()  the only code that touches the camera: with ctx.freezeCamera, moves still advance but the view stays put
import * as THREE from 'three';
import { CAR, PLAYER } from '../config.js';
import { RAD, clamp, damp, ramp, wrap } from './math.js';
import { OTHER, SIGN, createActs } from './acts.js';
import { createDoors } from './doors.js';
import { createFeel } from './feel.js';
import { createOrbit } from './orbit.js';
import { createSeat } from './seat.js';
import { createVeil } from './veil.js';
import { createWalk } from './walk.js';

// TAP: a C press shorter than this (s) stays crouched; WIDE: narrower windows get more FOV; KICK: extra degrees at a
// fast walk
const SEAT_NAME = { L: "driver's", R: 'passenger' };
const TAP = 0.28;
const WIDE = 1.4;
const KICK = 2.5;
const half = (deg) => Math.tan((deg * RAD) / 2);

export function createPlayer(ctx) {
  const { camera, state, input, bus } = ctx;
  const pos = new THREE.Vector3(3.6, 0, 6.2);
  const media = globalThis.matchMedia?.('(prefers-reduced-motion: reduce)');
  const base = { x: pos.x, y: PLAYER.height, z: pos.z, yaw: 0, pitch: 0, roll: 0, fov: PLAYER.fovWalk };
  const last = { ...base };
  const vel = { x: 0, y: 0, z: 0, yaw: 0, pitch: 0, roll: 0, fov: 0 };
  const walk = createWalk(ctx, pos);
  const seat = createSeat(ctx);
  const orbit = createOrbit(ctx);
  const doors = createDoors(ctx);
  const feel = createFeel(ctx);
  const veil = createVeil(ctx);
  const me = {
    base,
    vel,
    pos,
    walk,
    seat,
    orbit,
    feel,
    veil,
    free: { yaw: 0, pitch: 0 }, // Slight head turn from the mouse while a move is playing
    zoom: PLAYER.fovWalk, // FOV requested with the wheel
    holdDoor: null, // Door that has to stay open while getting in or out
    orbitSeat: null, // Seat the free camera was entered from; pressing V again returns to it
    stepped: false, // Whether the player walked this frame
    // Reduced motion
    forceCalm: null,
    get calm() {
      return this.forceCalm ?? !!media?.matches;
    },
    angleTo: (x, y, z) => [
      Math.atan2(base.x - x, base.z - z),
      Math.atan2(y - base.y, Math.hypot(x - base.x, z - base.z)),
    ],
  };
  const acts = createActs(ctx, me);
  let act = null;
  let name = null;
  let now = 0;
  let squat = false;
  let pressed = -1;
  let notches = 8;
  const mode = () => state.get('mode');
  const key = (...codes) => (input.down(...codes) ? 1 : 0);
  const stop = () => {
    act?.return();
    act = name = me.holdDoor = null;
    veil.value = 0;
  };
  const start = (n, script) => {
    stop();
    name = n;
    act = script;
    if (act.next().done) stop();
    return true;
  };

  function apply() {
    if (ctx.freezeCamera) return;
    const { bob } = walk;
    const f = feel.out;
    const k = base.fov / PLAYER.fovWalk;
    const side = f.x + bob.x * k;
    camera.position.set(
      base.x + Math.cos(base.yaw) * side,
      base.y + f.y + bob.y * k,
      base.z - Math.sin(base.yaw) * side,
    );
    camera.rotation.set(base.pitch + f.pitch, base.yaw, base.roll + f.roll + bob.roll, 'YXZ');
    // Keep the view wide enough in narrow windows (split screen, side panel)
    const wide = clamp(WIDE / camera.aspect, 1, 1.7);
    const fov = wide > 1 ? (2 * Math.atan(half(base.fov) * wide)) / RAD : base.fov;
    if (Math.abs(camera.fov - fov) > 0.005) {
      camera.fov = fov;
      camera.updateProjectionMatrix();
    }
  }
  const moveKeys = () => [
    key('KeyW', 'ArrowUp') - key('KeyS', 'ArrowDown'),
    key('KeyD', 'ArrowRight') - key('KeyA', 'ArrowLeft'),
  ];

  function onFoot(dt) {
    const [f, r] = moveKeys();
    const l = Math.hypot(f, r) || 1;
    const s = Math.sin(base.yaw);
    const c = Math.cos(base.yaw);
    const run = key('ShiftLeft', 'ShiftRight');
    // Walking fast stands the player up automatically
    if (pressed >= 0 && !key('KeyC')) {
      if (now - pressed < TAP) squat = true;
      pressed = -1;
    }
    if (run && (f || r)) squat = false;
    me.stepped = true;
    walk.step(dt, (-s * f + c * r) / l, (-c * f - s * r) / l, {
      speed: run ? PLAYER.run : PLAYER.walk,
      crouch: squat || pressed >= 0,
      calm: me.calm,
    });
    // Walking away gradually restores the normal FOV
    base.x = pos.x;
    base.y = walk.eye;
    base.z = pos.z;
    base.roll = damp(base.roll, 0, 10, dt);
    if (walk.speed > 0.5) me.zoom = damp(me.zoom, PLAYER.fovWalk, 1.6, dt);
  }
  function inSeat(dt) {
    const s = state.get('seat') ?? 'L';
    const [x, y, z] = CAR.eye[s];
    const [f, r] = moveKeys();
    const o = seat.step(dt, f, r, base.yaw - Math.PI, base.pitch, s);
    base.x = x + o.x;
    base.y = y + o.y;
    base.z = z + o.z;
    base.roll = damp(base.roll, o.roll, 10, dt);
  }

  const api = {
    pos,
    head: seat.head,
    get yaw() {
      return base.yaw;
    },
    get pitch() {
      return base.pitch;
    },
    sensitivity: 1, // Mouse sensitivity multiplier, adjustable in the settings
    // A move is playing; key presses are ignored
    get busy() {
      return !!act || (mode() === 'orbit' && orbit.blending);
    },
    get action() {
      return name;
    },
    get speed() {
      return mode() === 'walk' ? walk.speed : 0;
    },
    get veil() {
      return veil.value;
    },
    // true / false forces it, null follows the system setting
    get reducedMotion() {
      return me.calm;
    },
    set reducedMotion(v) {
      me.forceCalm = v;
    },
    look(dx, dy) {
      // With the pointer locked, browsers sometimes report an absurdly large movement; drop it or the view would jerk
      if (!ctx.manual && Math.hypot(dx, dy) > 600) return;
      const m = mode();
      const { free } = me;
      if (m === 'orbit' && !act) return orbit.look(dx, dy, api.sensitivity);
      // When zoomed in, the same hand movement still moves the picture by the same distance
      const k = PLAYER.sensitivity * api.sensitivity * (half(base.fov) / half(PLAYER.fovWalk));
      const y = -dx * k;
      const p = -dy * k;
      // The head can still turn a little during a move, so the mouse never seems dead
      if (act) {
        free.yaw = clamp(free.yaw + y * 0.35, -0.6, 0.6);
        free.pitch = clamp(free.pitch + p * 0.35, -0.25, 0.25);
      } else if (m === 'seated') {
        const [rel, pitch] = seat.turn(base.yaw - Math.PI, base.pitch, y, p);
        base.yaw = Math.PI + rel;
        base.pitch = pitch;
      } else {
        base.yaw += y;
        base.pitch = clamp(base.pitch + p, -1.45, 1.45);
      }
    },
    teleport(x, z, lookAt) {
      stop();
      squat = false;
      pressed = -1;
      me.orbitSeat = null;
      seat.reset();
      walk.reset(x, z);
      Object.assign(base, { x: pos.x, y: walk.eye, z: pos.z, roll: 0, fov: PLAYER.fovWalk });
      me.zoom = PLAYER.fovWalk;
      if (lookAt) [base.yaw, base.pitch] = me.angleTo(...lookAt);
      if (mode() !== 'intro') {
        state.set('seat', null);
        state.set('mode', 'walk');
      }
      apply();
    },
    canEnter: (s) => mode() === 'walk' && !act && !!state.get('door' + s),
    enter: (s) => api.canEnter(s) && ((squat = false), start('enter', acts.enter(s))),
    exit: () => mode() === 'seated' && !act && start('exit', acts.exit(state.get('seat'))),
    switchSeat: () => mode() === 'seated' && !act && start('switch', acts.switch(OTHER[state.get('seat')])),
    toggleOrbit() {
      // Ignored while getting in or out; a landing in progress can still be called off
      const m = mode();
      if (act && name !== 'land') return false;
      if (m === 'seated') return start('cut', acts.cut(true));
      if (m === 'orbit' && !act) return me.orbitSeat ? start('cut', acts.cut(false)) : start('land', acts.land());
      if (m !== 'walk' && m !== 'orbit') return false;
      stop();
      squat = false;
      walk.halt();
      state.set('mode', 'orbit');
      // Fade instead of flying with reduced motion, or when a pillar blocks every way out
      return (!me.calm && orbit.start(base, vel)) || start('lift', acts.lift());
    },
    update(dt) {
      if (!(dt > 0)) return;
      now += dt;
      me.stepped = false;
      doors.update();
      Object.assign(last, base);
      const m = mode();
      // Something closed the door while getting in or out: reopen it so the player is not caught in it
      if (me.holdDoor && !state.get('door' + me.holdDoor)) state.set('door' + me.holdDoor, true);
      if (act) {
        if (act.next(dt).done) stop();
      } else if (ctx.freezeCamera) return;
      else if (m === 'walk') onFoot(dt);
      else if (m === 'seated') inSeat(dt);
      else if (m === 'orbit') orbit.step(dt, key, me.calm, base);
      if (!me.stepped) walk.fade(dt);
      notches = Math.min(8, notches + 14 * dt);
      if (!act && (mode() === 'walk' || mode() === 'seated'))
        base.fov = damp(
          base.fov,
          me.zoom + (me.calm ? 0 : KICK * ramp(PLAYER.walk + 0.3, PLAYER.run, api.speed)),
          me.zoom > base.fov ? 9 : 12,
          dt,
        );
      for (const k in vel) vel[k] = (k === 'yaw' ? wrap(base.yaw - last.yaw) : base[k] - last[k]) / dt;
      feel.step(dt, {
        seated: mode() === 'seated' || name === 'enter',
        still: mode() === 'walk' && walk.speed < 0.1,
        calm: me.calm,
        zoom: base.fov / PLAYER.fovSeat,
      });
      apply();
    },
  };

  // One trackpad swipe sends dozens of notches, so limit the rate
  bus.on('input:wheel', ({ delta }) => {
    const m = mode();
    if (act) return;
    delta = clamp(delta, -notches, notches);
    notches -= Math.abs(delta);
    if (m === 'orbit') orbit.zoom(delta);
    else if (m === 'walk' || m === 'seated')
      me.zoom = clamp(me.zoom * 1.1 ** delta, PLAYER.fovMin, m === 'seated' ? PLAYER.fovSeat : PLAYER.fovWalk);
  });
  // Tap C to crouch, tap again to stand, or hold it
  bus.on('input:down', ({ code, repeat }) => {
    if (repeat || act || mode() !== 'walk' || code !== 'KeyC') return;
    if (squat) {
      squat = false;
      pressed = -1;
    } else pressed = now;
  });

  for (const s of ['L', 'R']) {
    // Look at the seat and press E to get in. The seat can only be targeted from its own side, so it never takes over
    // the prompt of the door on the far side of the car
    const hit = new THREE.Mesh(new THREE.BoxGeometry(0.7, 0.8, 1.0));
    hit.name = 'hit_enter_' + s;
    hit.visible = false;
    hit.position.set(CAR.eye[s][0], 0.62, 0.1);
    ctx.car.root.add(hit);
    hit.raycast = (ray, out) => {
      if (pos.x * SIGN[s] > 0.9 && pos.z > -1.7 && pos.z < 2.1) THREE.Mesh.prototype.raycast.call(hit, ray, out);
    };
    ctx.interact.register({
      id: 'enter_' + s,
      zone: 'outside',
      object: hit,
      label: `Get into the ${SEAT_NAME[s]} seat`,
      enabled: () => api.canEnter(s) && ctx.car.doorAmount(s) > 0.75,
      action: () => api.enter(s),
      priority: 3,
      maxDist: 2.6,
    });
    ctx.interact.register({
      id: 'switch_' + s,
      box: { parent: ctx.car.root, size: [0.42, 0.7, 0.35], offset: [CAR.eye[s][0], 0.62, -0.26] },
      label: `Move to the ${SEAT_NAME[s]} seat`,
      enabled: () => !act && state.get('seat') === OTHER[s],
      action: () => api.switchSeat(),
      priority: -2,
    });
  }
  return api;
}
