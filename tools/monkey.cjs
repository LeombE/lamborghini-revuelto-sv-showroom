// Monkey test: puts the showroom through long runs of random input from a fixed seed and checks every frame for things
// that should never happen. play.cjs covers the normal flow; this one hunts for problems that only show up with key
// mashing, rapid repeats and wild mouse flicks.
// On failure it prints the seed, the frame number and the last 30 inputs, then removes irrelevant inputs automatically
// to give the shortest steps to reproduce.
//
// Common uses (from the project root):
//   tools/heavy.sh node tools/monkey.cjs                      all directed cases, then at least 10 s of random input;
//                                                             a bit over a minute in total
//   tools/heavy.sh node tools/monkey.cjs --cases only         directed cases only, under a minute
//   tools/heavy.sh node tools/monkey.cjs --cases 0 --seed 7   random input from seed 7 only
//   tools/heavy.sh node tools/monkey.cjs --seed 7 --round 12  replay: same seed, same round, exactly the same input
// Options:
//   --root dir                  site to test, by default the folder above tools
//   --seed 1 | 1,5,9 | 1-6      seeds; several can be given and run one after another in the same browser
//   --seconds 60                seconds per seed; for the first seed this includes loading and the directed cases,
//                               but random input always gets at least 10 s
//   --cases 1 | 0 | only | full | keyword
//                               directed tricky sequences. By default they run once first; only = run nothing else;
//                               full = run nothing else, and try standing positions on a denser grid;
//                               a keyword = run only the cases with it in their name
//   --dt mix | real | wild      frame length: real uses only the 0.001–0.05 s seen on a real page; wild often goes
//                               up to 0.5 s and occasionally to 5 s; by default each round picks one at random
//   --round 7                   run only this round
//   --skip id,id                only count these problems, do not stop for them (a problem already reported in the
//                               same run is treated this way automatically)
//   --replay file.json          replay the input saved from an earlier failure
//   --out dir                   where to save the input as JSON on failure, default <system temp dir>/revuelto-monkey
//   --shrink 9                  max seconds to spend shortening each problem automatically, 0 = do not shorten
//   --audio 1                   run with the real audio module attached (automated tests are silent by default)
//   --verbose 1                 print a line for every case and round, plus some extreme values at the end
// Exit codes: 0 no problems found, 1 problems found, 2 the script itself failed.
//
// How it works: the page is opened with ?manual=1&q=test and only advances the logic without drawing, which gives well
// over 100,000 frames per minute. Four things are done after loading, so that it is fast, behaves as it does for a real
// person, and can be replayed:
//   1. The clock is virtual: performance.now and setTimeout both follow logic time, however fast the machine is
//   2. Pointer lock is faked: it can succeed, be refused (falling back to hold-and-drag and pointing with the cursor)
//      and be released by Esc, following Chrome's rules
//   3. ctx.manual is set back to false: rules such as "keys do nothing while the menu is open" only apply in real mode
//   4. All keyboard and mouse input is sent as DOM events and enters the same way as a real person's; the order of
//      events when the left and right buttons overlap also follows the browser
// Not covered: touch screens, the real picture and sound, losing the GPU.
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const argv = process.argv.slice(2);
const flag = (n, d) => {
  const i = argv.indexOf('--' + n);
  if (i < 0) return d;
  const v = argv[i + 1];
  return v === undefined || v.startsWith('--') ? '1' : v;
};
const ROOT = path.resolve(flag('root', path.join(__dirname, '..')));
const { open } = require(
  [path.join(__dirname, 'lib.cjs'), path.join(ROOT, 'tools/lib.cjs')].find((f) => fs.existsSync(f)) ?? './lib.cjs',
);

// ====================================================================================================
// The part that runs in the page. This whole function is sent to the browser, so it cannot use outside variables
// ====================================================================================================
async function pageSide(opt) {
  // Without this, a menu transition that the browser has not drawn yet leaves the picture shifted, and clicks miss
  document.head.insertAdjacentHTML(
    'beforeend',
    '<style>*, *::before, *::after { transition: none !important; }</style>',
  );
  const app = window.__app;
  const { ctx } = app;
  const { state, player, car, interact, input, bus, camera } = ctx;
  const canvas = ctx.renderer.canvas;
  const $ = (s) => document.querySelector(s);
  const load = (p) => import(new URL(p, document.baseURI).href);
  const THREE = await import('three');
  const { MeshBVH } = await import('three-mesh-bvh');
  const { CAR, PLAYER, PAINTS, DRIVE_MODES, EV_MODES, AMBIENT_COLORS, INITIAL_STATE } = await load('js/config.js');
  const { SLABS, ROOM } = await load('js/world/layout.js');
  const NAV = await load('js/player/nav.js');
  const RAD = Math.PI / 180;
  const SIDES = ['L', 'R'];
  const SIGN = { L: 1, R: -1 };
  const OTHER = { L: 'R', R: 'L' };
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const wrap = (a) => a - Math.PI * 2 * Math.round(a / (Math.PI * 2));
  const f2 = (v) => (typeof v === 'number' ? +v.toFixed(3) : v);
  const mode = () => state.get('mode');
  const ui = () => document.body.dataset.ui;
  const peeking = () => $('#slab').classList.contains('peek');
  const rng = (s) => () => {
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };

  // ---------- 1. Virtual clock ----------
  const realTimeout = window.setTimeout.bind(window);
  const realClear = window.clearTimeout.bind(window);
  const wall = performance.now.bind(performance);
  let vt = wall();
  let timerId = 1e9;
  const timers = new Map();
  performance.now = () => vt;
  window.setTimeout = (fn, ms = 0, ...a) => {
    const id = timerId++;
    timers.set(id, { at: vt + Math.max(0, +ms || 0), fn: () => fn(...a) });
    return id;
  };
  window.clearTimeout = (id) => {
    if (!timers.delete(id)) realClear(id);
  };
  window.requestAnimationFrame = (fn) => window.setTimeout(() => fn(vt), 16);
  // Let async functions run as far as they can
  const flush = async () => {
    for (let i = 0; i < 10; i++) await null;
  };
  async function clock(ms) {
    // Move time forward and fire the timers that are due, in order
    const end = vt + ms;
    for (;;) {
      let next = null;
      for (const [id, x] of timers) if (x.at <= end && (!next || x.at < next[1].at)) next = [id, x];
      if (!next) break;
      timers.delete(next[0]);
      vt = Math.max(vt, next[1].at);
      try {
        next[1].fn();
      } catch (e) {
        crash('a timer callback ', e);
      }
      await flush();
    }
    vt = end;
  }

  // ---------- 2. Fake pointer lock, keyboard and mouse ----------
  // What the fingers and the mouse are really doing right now:
  //   keys, buttons   which keys and buttons are held
  //   x, y            cursor position in the window (does not move while the pointer is locked)
  //   travel          total px the mouse has moved since the left button went down
  //   live            left button pressed while input was active, with no menu or window switch interrupting since
  //   grab            same, and not holding the steering wheel: dragging should now turn the view
  //   why             what caused it if the item pointed at triggers right now; no cause = an accidental trigger
  // Pointer lock follows Chrome's rules: for 1.25 s after Esc releases it, locking is refused; after that a click or
  // key press is needed first (Esc does not count). allow: whether locking is allowed this round
  const dev = {
    keys: new Set(),
    buttons: 0,
    x: innerWidth / 2,
    y: innerHeight / 2,
    travel: 0,
    live: false,
    grab: false,
    why: null,
    locked: false,
    allow: true,
    escAt: -1e9,
    byEsc: false,
    actAt: -1e9,
  };
  const changed = () => document.dispatchEvent(new Event('pointerlockchange'));
  const unlock = () => {
    dev.grab = dev.live = false;
    if (dev.locked) {
      dev.locked = false;
      changed();
    }
  };
  Object.defineProperty(document, 'pointerLockElement', {
    configurable: true,
    get: () => (dev.locked ? canvas : null),
  });
  document.exitPointerLock = unlock;
  canvas.requestPointerLock = () =>
    new Promise((yes, no) =>
      window.setTimeout(() => {
        if (!dev.allow || vt - dev.escAt < 1250 || (dev.byEsc && vt - dev.actAt > 5000)) {
          document.dispatchEvent(new Event('pointerlockerror'));
          no(new DOMException('The browser refused to lock the pointer', 'NotAllowedError'));
        } else {
          if (!dev.locked) {
            dev.locked = true;
            dev.byEsc = false;
            changed();
          }
          yes();
        }
      }, 12),
    );
  const focused = () =>
    document.activeElement && document.activeElement !== document.body ? document.activeElement : document.body;
  const KEY = {
    Space: ' ',
    Escape: 'Escape',
    Enter: 'Enter',
    ControlLeft: 'Control',
    ShiftLeft: 'Shift',
    ArrowUp: 'ArrowUp',
    ArrowDown: 'ArrowDown',
    ArrowLeft: 'ArrowLeft',
    ArrowRight: 'ArrowRight',
  };
  // A button is clicked when Space is released, but only if Space was also pressed on that button
  let spaceOn = null;
  const keyEvent = (type, code, repeat = false) => {
    const el = focused();
    const e = new KeyboardEvent(type, {
      code,
      key: KEY[code] ?? code.replace(/^(Key|Digit)/, '').toLowerCase(),
      repeat,
      bubbles: true,
      cancelable: true,
      ctrlKey: dev.keys.has('ControlLeft'),
      shiftKey: dev.keys.has('ShiftLeft'),
    });
    el.dispatchEvent(e);
    if (code === 'Space' && type === 'keydown') spaceOn = el;
    if (
      !e.defaultPrevented &&
      el.tagName === 'BUTTON' &&
      ((type === 'keydown' && code === 'Enter' && !repeat) || (type === 'keyup' && code === 'Space' && spaceOn === el))
    )
      el.click();
  };
  const pointer = (type, o) =>
    canvas.dispatchEvent(
      new PointerEvent(type, {
        bubbles: true,
        cancelable: true,
        pointerType: 'mouse',
        pointerId: 1,
        isPrimary: true,
        button: -1,
        buttons: dev.buttons,
        clientX: dev.x,
        clientY: dev.y,
        ...o,
      }),
    );
  // When a second button is pressed while one is already held, the browser sends pointermove, not pointerdown;
  // releasing works the same way, and pointerup only comes with the last button.
  // When a trigger should happen: on press while the pointer is locked; without the lock, on release, and only if the
  // mouse has barely moved
  const press = (b) => {
    const bit = [1, 4, 2][b];
    const first = !dev.buttons;
    const live = input.active;
    if (dev.buttons & bit) return;
    dev.buttons |= bit;
    dev.actAt = vt;
    if (b) return pointer(first ? 'pointerdown' : 'pointermove', { button: b });
    dev.travel = 0;
    dev.live = live;
    since.steer = 0;
    dev.why = live && dev.locked ? 'left button' : null;
    pointer(first ? 'pointerdown' : 'pointermove', { button: 0 });
    dev.why = null;
    dev.grab = live && !interact.current?.drag;
  };
  const lift = (b) => {
    const bit = [1, 4, 2][b];
    if (!(dev.buttons & bit)) return;
    dev.buttons &= ~bit;
    dev.why = !b && dev.live && dev.travel < 12 ? 'click' : null;
    pointer(dev.buttons ? 'pointermove' : 'pointerup', { button: b });
    dev.why = null;
    if (b) return;
    dev.live = false;
    if (!dev.locked) {
      dev.x = clamp(dev.x, 1, innerWidth - 1);
      dev.y = clamp(dev.y, 1, innerHeight - 1);
    }
  };
  // With a button held, a drag can leave the window (the page captured the pointer); otherwise the cursor stays inside
  const move = (dx, dy) => {
    if (!dev.locked) {
      const x = dev.x + dx;
      const y = dev.y + dy;
      const held = dev.buttons & 1;
      dev.x = held ? x : clamp(x, 1, innerWidth - 1);
      dev.y = held ? y : clamp(y, 1, innerHeight - 1);
      if (!held) {
        dx = dev.x - (x - dx);
        dy = dev.y - (y - dy);
      }
    }
    dev.travel += Math.hypot(dx, dy);
    pointer('pointermove', { movementX: dx, movementY: dy });
  };
  // Every trigger must have a cause
  const fired = [];
  const fire = interact.trigger;
  interact.trigger = () => {
    const id = interact.current?.id;
    const ok = fire();
    if (!ok) return ok;
    fired.push(id);
    if (dev.why) return ok;
    const held = dev.buttons & 1;
    const far = f2(dev.travel);
    if (held && dev.live && !dev.locked)
      bad(
        'drag-trigger',
        `in hold-and-drag mode (pointer not locked), the left button was pressed but not released yet, and that already triggered ${id}`,
      );
    else if (!held && dev.live)
      bad(
        'tap-far',
        `the left button was held for a ${far} px drag, yet its release counted as a click and triggered ${id}`,
      );
    else
      bad(
        'phantom',
        `no E press and no click, yet the page triggered ${id}${held ? `: the left button went down ${dev.live ? 'during play' : 'in the menu'}, is still held, and the mouse has moved ${far} px` : ''}`,
      );
    return ok;
  };

  // ---------- 3. Enter "real mode" ----------
  Math.random = rng(12345);
  app.begin();
  ctx.manual = false;
  let bakes = 0;
  const bake = ctx.renderer.bakeEnvironment;
  const kept = new Map();
  // Switching day/night recaptures reflections in software rendering, which is slow: do the first few for real, then
  // reuse them
  ctx.renderer.bakeEnvironment = (o) => {
    const k = JSON.stringify(o?.at ?? 0);
    if (bakes++ < 12 || !kept.has(k)) kept.set(k, bake(o));
    return kept.get(k);
  };
  if (opt.audio) {
    ctx.audio = (await load('js/audio/audio.js')).createAudio(ctx);
    ctx.audio.unlock();
  }

  // ---------- 4. The car's real triangles: the camera must not pass through the body, doors or glass ----------
  car.root.updateMatrixWorld(true);
  const doorNode = Object.fromEntries(SIDES.map((s) => [s, car.node('door_' + s)]));
  function soup(root, frame, skip) {
    // frame: the object whose local coordinates are used
    const inv = new THREE.Matrix4().copy(frame.matrixWorld).invert();
    const M = new THREE.Matrix4();
    const v = new THREE.Vector3();
    const list = [];
    let n = 0;
    (function walk(o) {
      if (skip.includes(o) || /^hit_/.test(o.name) || !o.visible) return;
      if (o.isMesh && o.geometry.attributes.position) {
        list.push(o);
        n += o.geometry.index?.count ?? o.geometry.attributes.position.count;
      }
      o.children.forEach(walk);
    })(root);
    const pos = new Float32Array(n * 3);
    const own = new Uint16Array(n);
    const index = new Uint32Array(n);
    let k = 0;
    list.forEach((o, id) => {
      M.multiplyMatrices(inv, o.matrixWorld);
      const p = o.geometry.attributes.position;
      const ix = o.geometry.index;
      const c = ix?.count ?? p.count;
      for (let i = 0; i < c; i++, k++) {
        v.fromBufferAttribute(p, ix ? ix.getX(i) : i).applyMatrix4(M);
        pos.set([v.x, v.y, v.z], k * 3);
        own[k] = id;
        index[k] = k;
      }
    });
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    g.setIndex(new THREE.BufferAttribute(index, 1));
    const bvh = new MeshBVH(g, { maxLeafTris: 12 });
    return {
      bvh,
      name: (face) => {
        const o = list[own[g.index.getX(face * 3)]];
        return `${o.material?.name || '?'} (${o.name || o.parent?.name})`;
      },
    };
  }
  const t0 = wall();
  const solid = {
    body: soup(
      car.root,
      car.root,
      SIDES.map((s) => doorNode[s]),
    ),
  };
  for (const s of SIDES) if (doorNode[s]) solid[s] = soup(doorNode[s], doorNode[s], []);
  const frameOf = (k) => (k === 'body' ? car.root : doorNode[k]);
  const ray = new THREE.Ray();
  const dir = new THREE.Vector3();
  const near = {};
  const inv = new THREE.Matrix4();
  const PART = { body: 'body', L: 'left door', R: 'right door' };
  // Which face the straight line from a to b passes through
  const cross = (k, a, b) => {
    dir.subVectors(b, a);
    const l = dir.length();
    if (l < 1e-6) return null;
    ray.set(a, dir.divideScalar(l));
    const h = solid[k].bvh.raycastFirst(ray, THREE.DoubleSide, 0, l);
    return h ? { d: h.distance, l, name: solid[k].name(h.faceIndex) } : null;
  };
  // How far the door is really open (without doorAmount's 0–1 clamp; negative = sunk into the body)
  const swing = Object.fromEntries(
    SIDES.map((s) => {
      const [x, y, z] = CAR.door.axis;
      return [s, { angle: CAR.door.angle, axis: new THREE.Vector3(x, y * SIGN[s], z * SIGN[s]).normalize() }];
    }),
  );
  const doorRaw = (s) => {
    const q = doorNode[s]?.quaternion;
    const w = swing[s];
    return q ? (2 * Math.atan2(q.x * w.axis.x + q.y * w.axis.y + q.z * w.axis.z, q.w)) / w.angle : car.doorAmount(s);
  };
  // Distance to the polygon, negative inside
  const polyDist = (pts, x, z) => {
    let d = Infinity;
    let inside = false;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const [xi, zi] = pts[i];
      const [xj, zj] = pts[j];
      const dx = xi - xj;
      const dz = zi - zj;
      const k = clamp(((x - xj) * dx + (z - zj) * dz) / (dx * dx + dz * dz || 1e-9), 0, 1);
      d = Math.min(d, Math.hypot(x - xj - dx * k, z - zj - dz * k));
      if (zi > z !== zj > z && x < (dx * (z - zj)) / dz + xj) inside = !inside;
    }
    return inside ? -d : d;
  };

  // ---------- 5. Checks on every frame ----------
  const LEGAL = {
    mode: ['walk', 'entering', 'seated', 'switching', 'exiting', 'orbit'],
    seat: [null, 'L', 'R'],
    engine: ['off', 'starting', 'on'],
    headlights: ['off', 'drl', 'low'],
    mood: ['day', 'night'],
    quality: ['high', 'medium', 'low', 'test'],
    throttle: [0, 1],
    paint: PAINTS.map((p) => p.id),
    driveMode: DRIVE_MODES.map((m) => m.id),
    evMode: EV_MODES.map((m) => m.id),
    ambientColor: AMBIENT_COLORS,
    ...Object.fromEntries(
      ['doorL', 'doorR', 'startCover', 'hazard', 'ambient', 'wing', 'muted'].map((k) => [k, [true, false]]),
    ),
  };
  const RANGE = { steer: [-1, 1], volume: [0, 1], screenBrightness: [0.2, 1] };
  // Moves that may be playing in each mode
  const ACT_IN = {
    walk: [null],
    seated: [null, 'cut'],
    entering: ['enter'],
    exiting: ['exit'],
    switching: ['switch'],
    orbit: [null, 'cut', 'land', 'lift'],
  };
  const LOW_ALLOW = 0.03; // Closer than 3 cm to a part, the near plane clips it and the inside of the part shows
  const cover = {};
  const hits = {};
  const extreme = {};
  const total = { frames: 0, sim: 0, inputs: 0, rounds: 0 };
  const cost = { step: 0, check: 0 };
  let bag = [];
  let cam = null;
  let round = null;
  let history = [];
  let since = {};
  let lookWatch = null;
  let escWatch = null;
  let fresh = true;
  let overlap = 0;
  let quiet = false;
  let known = new Set();
  const again = {};
  const bad = (id, msg) => {
    if (quiet) return;
    if (known.has(id)) {
      again[id] = (again[id] ?? 0) + 1;
      return;
    }
    if (!bag.some((b) => b.id === id))
      bag.push({
        id,
        msg,
        frame: round?.frame ?? 0,
        t: f2(round?.t ?? 0),
        state: {
          mode: mode(),
          action: player.action,
          seat: state.get('seat'),
          ui: ui(),
          camera: camera.position.toArray().map(f2),
          doors: SIDES.map((s) => f2(doorRaw(s))),
          dt: f2(round?.dt ?? 0),
        },
      });
  };
  const crash = (where, e) =>
    bad('exception', `${where}threw an exception: ${e?.stack?.split('\n').slice(0, 3).join(' ← ') ?? e}`);
  const note = (k, v, max = true) => {
    if (!(k in extreme) || (max ? v > extreme[k] : v < extreme[k])) extreme[k] = f2(v);
  };
  const oldError = console.error;
  console.error = (...a) => {
    bad(
      'console',
      'console error: ' + a.map((x) => x?.stack?.split('\n').slice(0, 3).join(' ← ') ?? String(x)).join(' '),
    );
    oldError(...a);
  };
  addEventListener('error', (e) => crash('the page ', e.error ?? e.message));
  addEventListener('unhandledrejection', (e) => crash('Promise ', e.reason));
  // How many seconds in a row a condition has held
  const lasting = (k, on) => {
    since[k] = on ? (since[k] ?? 0) + round.dt : 0;
    return since[k];
  };

  const label = () => {
    const m = mode();
    if (ui() === 'menu') return 'menu';
    return (
      {
        walk: 'walking',
        entering: 'getting-in',
        seated: state.get('seat') === 'L' ? 'driver-seat' : 'passenger-seat',
        switching: 'switching-seats',
        exiting: 'getting-out',
        orbit: 'free-camera',
      }[m] ?? m
    );
  };
  const eye = new THREE.Vector3();
  const a = new THREE.Vector3();
  const b = new THREE.Vector3();
  function check(dt) {
    const m = mode();
    const act = player.action;
    const seat = state.get('seat');
    const { x, y, z } = camera.position;
    const live = ui() === 'play';
    const pos = player.pos;
    if (
      ![
        x,
        y,
        z,
        ...camera.quaternion.toArray(),
        camera.fov,
        player.yaw,
        player.pitch,
        pos.x,
        pos.z,
        car.rpm,
        car.vibe,
      ].every(Number.isFinite)
    )
      return bad(
        'nan',
        `NaN found: camera ${[x, y, z]}, yaw and pitch ${player.yaw} ${player.pitch}, FOV ${camera.fov}, rpm ${car.rpm}`,
      );
    for (const k in LEGAL)
      if (!LEGAL[k].includes(state.get(k))) bad('state', `state ${k} has the invalid value ${state.get(k)}`);
    for (const k in RANGE) {
      const v = state.get(k);
      if (!(v >= RANGE[k][0] && v <= RANGE[k][1])) bad('state', `state ${k} is out of range: ${v}`);
    }
    // Only one mode at a time
    if (!ACT_IN[m]?.includes(act)) bad('mode', `mode is ${m}, but the move being played is ${act}`);
    if ((m === 'seated' || m === 'switching') && !seat) bad('mode', `mode is ${m}, but no seat is set`);
    if (m === 'walk' && seat) bad('mode', `mode is walk, but the seat is still ${seat}`);
    const cls = document.body.classList;
    if (
      cls.contains('orbit') !== (m === 'orbit') ||
      cls.contains('moving') !== ['entering', 'exiting', 'switching'].includes(m)
    )
      bad('mode', `the UI and the state disagree on the mode: body classes "${cls}", state ${m}`);
    if (
      state.get('throttle') &&
      !(m === 'seated' && seat === 'L' && state.get('engine') === 'on' && dev.keys.has('Space'))
    )
      bad('throttle', "the throttle is open, but nobody is pressing it from the driver's seat");
    // Stuck: a move that never finishes; a view that stays black; a UI that says walking while keys do nothing
    if (lasting('act', act) > 13) bad('stuck', `the ${act} move is still playing after 13 s`);
    if (lasting('veil', !act && player.veil > 0.01) > 0.2) bad('veil', 'the view is black, but no move is playing');
    if (lasting('dead', live && !input.active) > 2.5)
      bad(
        'dead',
        'the UI is in play mode, but keys and mouse do nothing (pointer not locked, and no fallback to hold-and-drag)',
      );
    if (ui() !== 'play' && ui() !== 'menu') bad('ui', 'unexpected UI state: ' + ui());
    // Doors, engine, steering wheel
    for (const s of SIDES) {
      const r = doorRaw(s);
      const want = state.get('door' + s);
      note('max door openness', r);
      note('min door openness', r, false);
      if (r < -0.012)
        bad('door-sink', `${PART[s]} sank into the body: openness ${f2(r)} (about ${f2((r * swing[s].angle) / RAD)}°)`);
      if (r > 1.07) bad('door-over', `${PART[s]} swung past fully open: openness ${f2(r)}`);
      if (since['want' + s] !== want) {
        since['want' + s] = want;
        since['door' + s] = 0;
      }
      if ((since['door' + s] += dt) > 5 && Math.abs(r - want) > 0.004)
        bad(
          'door-stuck',
          `${PART[s]} should be ${want ? 'open' : 'closed'}, but after 5 s its openness is still ${f2(r)}`,
        );
    }
    if (car.rpm < 0 || car.rpm > 9700) bad('rpm', `rpm out of range: ${car.rpm}`);
    if (lasting('off', state.get('engine') === 'off') > 14 && car.rpm > 1)
      bad('rpm', `14 s after the engine was switched off, rpm is still ${car.rpm}`);
    if (lasting('crank', state.get('engine') === 'starting') > 3)
      bad('engine', 'the engine has been starting for 3 s and is still not running');
    if (
      lasting('idle', state.get('engine') === 'on' && !state.get('throttle')) > 9 &&
      (car.rpm < 800 || car.rpm > 1400)
    )
      bad('rpm', `after 9 s at idle, rpm is ${car.rpm}`);
    if (lasting('steer', !dev.buttons && Math.abs(state.get('steer')) > 0.01) > 4)
      bad(
        'steer',
        `4 s after all mouse buttons were released, the steering wheel is still off center (${f2(state.get('steer'))})`,
      );
    if (Math.abs(camera.rotation.z) > 25 * RAD || camera.fov < 10 || camera.fov > 110)
      bad(
        'camera',
        `camera tilted or wrong field of view: roll ${f2(camera.rotation.z / RAD)}°, FOV ${f2(camera.fov)}°`,
      );
    if (round.frame % 23 === 0) {
      const say = ['#promptText', '#promptHow', '#toast', '#bar'].map((s) => $(s).textContent).join(' ');
      if (/undefined|null|NaN|\[object/.test(say)) bad('text', 'broken text on screen: ' + say);
    }

    // Positions of the player and the camera
    if (Math.abs(x) > ROOM.x || Math.abs(z) > ROOM.z || y < 0.12 || y > ROOM.h)
      bad('outside', `camera outside the showroom or below the floor: ${[x, y, z].map(f2)}`);
    if (m !== 'seated' && m !== 'switching')
      for (const {
        base: [x0, x1, z0, z1],
        lean: [lx, lz],
      } of SLABS)
        if (x > x0 + lx * y && x < x1 + lx * y && z > z0 + lz * y && z < z1 + lz * y)
          bad('pillar', `camera inside a slanted pillar: ${[x, y, z].map(f2)}`);
    if (m === 'walk') {
      if (y < 0.93 || y > 1.78) bad('height', `wrong eye height while walking: ${f2(y)} m`);
      const gap = polyDist(CAR.footprint, pos.x, pos.z);
      const R = PLAYER.radius;
      if (gap < R - 0.02)
        bad('in-car', `player is standing in the car's footprint: ${f2(gap)} m from the body outline`);
      if (Math.abs(pos.x) > ROOM.x - 0.05 - R + 0.02 || Math.abs(pos.z) > ROOM.z - 0.05 - R + 0.02)
        bad('outside', `player walked into a wall: ${f2(pos.x)}, ${f2(pos.z)}`);
      overlap = NAV.isFree(ctx, pos.x, pos.z, R - 0.09) ? 0 : overlap + 1;
      if (overlap > 4)
        bad(
          'overlap',
          `player overlapped an obstacle for several frames: ${f2(pos.x)}, ${f2(pos.z)}, left and right door openness ${SIDES.map((s) => f2(doorRaw(s)))}`,
        );
      if (round.frame % 40 === 0 && !act) {
        let go = 0;
        const fix = ctx.colliders.resolve;
        for (let i = 0; i < 16; i++) {
          const l = i % 2 ? 0.2 : 0.03;
          const u = fix(pos.x + Math.sin(i * 0.3927) * l, pos.z + Math.cos(i * 0.3927) * l, R);
          const w = fix(u[0], u[1], R);
          if (Math.hypot(u[0] - pos.x, u[1] - pos.z) > l * 0.4 && Math.hypot(u[0] - w[0], u[1] - w[1]) < 0.002) go++;
        }
        if (!go) bad('pinned', `player is wedged in and cannot move in any direction: ${f2(pos.x)}, ${f2(pos.z)}`);
      }
    } else overlap = 0;
    if (m === 'seated' && !act) {
      eye.set(...CAR.eye[seat]);
      if (Math.abs(x) > 0.72 || y > 1.105 || y < 0.72 || z < -0.4 || z > 0.6)
        bad('head', `head is outside the cabin while seated: ${[x, y, z].map(f2)}`);
      for (const k in solid) {
        inv.copy(frameOf(k).matrixWorld).invert();
        const h = cross(k, a.copy(eye).applyMatrix4(inv), b.copy(camera.position).applyMatrix4(inv));
        if (h)
          bad(
            'head-through',
            `head went through the ${PART[k]} while seated: ${h.name} is between the seated eye position and the camera at ${[x, y, z].map(f2)}`,
          );
      }
    }
    // Frame by frame: how far the camera is from the nearest face; whether it passed through anything since the
    // previous frame (doors move, so compare in the door's own coordinates); whether it teleported
    const now = { pos: camera.position.clone(), veil: player.veil, m, act, dt, local: {} };
    const dark = Math.max(now.veil, cam?.veil ?? 0) > 0.8;
    const tag =
      label() + (act && act !== { entering: 'enter', exiting: 'exit', switching: 'switch' }[m] ? '/' + act : '');
    for (const k in solid) {
      inv.copy(frameOf(k).matrixWorld).invert();
      const q = (now.local[k] = camera.position.clone().applyMatrix4(inv));
      const h = solid[k].bvh.closestPointToPoint(q, near, 0, 0.12);
      if (h && now.veil < 0.8) {
        note(`${tag} min distance to ${k === 'body' ? 'body' : 'door'} (m)`, h.distance, false);
        if (h.distance < LOW_ALLOW)
          bad(
            'clip:' + tag,
            `${tag}: on the ${PART[k]}, ${solid[k].name(h.faceIndex)} is only ${f2(h.distance * 100)} cm from the camera, close enough to see inside the part`,
          );
      }
      if (cam && !dark && Math.max(dt, cam.dt) <= 0.06) {
        const c = cross(k, cam.local[k], q);
        if (c) bad('through:' + tag, `${tag}: within one frame the camera went through the ${PART[k]} at ${c.name}`);
      }
    }
    if (cam && !dark && Math.max(dt, cam.dt) <= 0.06 && dt > 0.003 && m !== 'orbit') {
      const v = now.pos.distanceTo(cam.pos) / dt;
      note(`${tag} top speed (m/s)`, v);
      if (v > 12) bad('jump:' + tag, `${tag}: the camera jumped; one frame (${f2(dt)} s) moved it ${f2(v * dt)} m`);
    }
    cam = now;
  }

  // Advance one frame: the clock first, then the logic, then the checks
  async function frame(dt) {
    await clock(dt * 1000);
    round.dt = dt;
    round.frame++;
    round.t += dt;
    total.frames++;
    total.sim += dt;
    fresh = true;
    const w0 = wall();
    try {
      app.step(dt, dt);
    } catch (e) {
      crash('the main loop ', e);
    }
    const w1 = wall();
    cost.step += w1 - w0;
    if (ui() !== 'play') dev.live = dev.grab = false;
    const k = label();
    cover[k] = (cover[k] ?? 0) + 1;
    if (!dev.allow) cover['(total in hold-and-drag mode)'] = (cover['(total in hold-and-drag mode)'] ?? 0) + 1;
    if (player.reducedMotion) cover['(total with reduced motion)'] = (cover['(total with reduced motion)'] ?? 0) + 1;
    try {
      check(dt);
    } catch (e) {
      crash('the checking code ', e);
    }
    cost.check += wall() - w1;
    if (escWatch !== null && vt - escWatch > 350) {
      if (ui() !== 'menu')
        bad(
          'esc-lost',
          `Esc was pressed during play and nothing else was touched, but ${f2((vt - escWatch) / 1000)} s later the menu is not open (it opened and then closed by itself)`,
        );
      if (vt - escWatch > 2500 || ui() !== 'menu') escWatch = null;
    }
    if (
      lookWatch &&
      mode() === lookWatch.m &&
      !player.action &&
      Math.abs(player.yaw - lookWatch.yaw) < 1e-9 &&
      Math.abs(player.pitch - lookWatch.pitch) < 1e-9
    )
      bad(
        'mouse-dead',
        `${dev.locked ? 'no mouse button pressed' : 'left button held'}, mouse moved by (${lookWatch.dx}, ${lookWatch.dy}), but the view did not turn`,
      );
    lookWatch = null;
    // The in-car screens are not drawn without rendering, so draw them here every so often
    if (round.frame % 611 === 0)
      for (const n of ['driver', 'center', 'passenger'])
        try {
          ctx.screens.canvas(n);
        } catch (e) {
          crash(`drawing screen ${n} `, e);
        }
  }

  // ---------- 6. One input = one array ----------
  // For example ['down','KeyW'] or ['step',0.016,5]. All of them can be saved as JSON and replayed
  const NAME = { KeyW: 'W', Space: 'Space', ControlLeft: 'Ctrl', ShiftLeft: 'Shift', Escape: 'Esc' };
  const kn = (c) => NAME[c] ?? c.replace(/^(Key|Digit)/, '');
  const BTN = ['left mouse button', 'middle mouse button', 'right mouse button'];
  const say = (o) =>
    ({
      step: () => `wait ${f2(o[1] * o[2])} s (frames: ${o[2]} × ${f2(o[1])} s)`,
      down: () => 'press ' + kn(o[1]),
      up: () => 'release ' + kn(o[1]),
      rep: () => `keep ${kn(o[1])} held (auto-repeat)`,
      look: () => `move mouse by (${o[1]}, ${o[2]})`,
      wheel: () => `scroll ${o[1] > 0 ? 'down' : 'up'} ${o[2]}×`,
      mdown: () => 'press ' + BTN[o[1]],
      mup: () => 'release ' + BTN[o[1]],
      blur: () => 'window loses focus',
      click: () => `in the menu, click ${o[1]}`,
      slide: () => `drag menu slider ${o[1]} to ${f2(o[2])}`,
      canvas: () =>
        `click the view with the menu open${o[1] ? `, holding for ${f2(o[1])} s and moving the mouse ${o[2]} px halfway through` : ''}`,
      aim: () => `aim at ${o[1]}`,
      walk: () => `walk to (${f2(o[1])}, ${f2(o[2])})${o[3] ? ', fast' : ''}`,
      probe: () => 'let go of everything and check that the far end of the showroom can be reached on foot',
      render: () => 'render one frame for real',
      set: () => `set ${o[1]} directly to ${o[2]}`,
    })[o[0]]?.() ?? JSON.stringify(o);
  const snap = () => ({ m: mode(), act: player.action, ...state.all() });
  const expect = (ok, id, msg) => {
    if (!ok) bad(id, msg);
  };
  // After triggering the item under the crosshair (or cursor), check that what should change did change
  function used(it, s0, s1, how) {
    hits[it.id] = (hits[it.id] ?? 0) + 1;
    const [, s] = /_(L|R)$/.exec(it.id) ?? [];
    if (/^enter/.test(it.id))
      expect(s1.m === 'entering', 'no-response', `aimed at ${it.id} ${how}, but did not start getting in`);
    if (/^door_(out|in|pull)/.test(it.id))
      expect(s1['door' + s] !== s0['door' + s], 'no-response', `aimed at ${it.id} ${how}, but the door did not move`);
    if (/^switch/.test(it.id))
      expect(s1.m === 'switching', 'no-response', `aimed at the empty seat ${how}, but did not switch seats`);
    if (it.id === 'btn_start' && s0.seat === 'L')
      expect(
        s1.engine !== s0.engine,
        'no-response',
        `aimed at the start button ${how}, but the engine state did not change`,
      );
  }
  async function key(code) {
    if (dev.keys.has(code)) return keyEvent('keydown', code, true);
    // With the pointer locked, the browser uses Esc to release it and the page never receives the key
    if (code === 'Escape' && ui() === 'play') escWatch = vt;
    if (code !== 'Escape') dev.actAt = vt;
    if (code === 'Escape' && dev.locked) {
      dev.escAt = vt;
      dev.byEsc = true;
      unlock();
      await flush();
      return;
    }
    const live = ui() === 'play' && input.active;
    const menu = ui() === 'menu';
    const s0 = snap();
    const cur = fresh ? interact.current : null;
    dev.keys.add(code);
    if (code === 'KeyE' && input.active) dev.why = 'E';
    keyEvent('keydown', code);
    dev.why = null;
    await flush();
    const s1 = snap();
    const is = (c) => code === 'Key' + c;
    const say1 = `${live ? '' : menu ? 'with the menu open, ' : 'while keys are ignored, '}pressing ${kn(code)}`;
    const diff = () => Object.keys(s0).filter((k) => !Object.is(s0[k], s1[k]) && k !== 'mode');
    // Headlights, mute, day/night, paint: these keys should respond at any time
    const light = () => {
      if (is('L')) return s1.headlights !== s0.headlights;
      if (is('M')) return s1.muted !== s0.muted;
      if (is('N')) return s1.mood !== s0.mood;
      const q = /^Digit([1-9])$/.exec(code);
      const w = q && PAINTS[q[1] - 1];
      return w ? s1.paint === w.id : null;
    };
    if (live) {
      if (light() === false) bad('no-response', `${say1} did nothing`);
      if (is('F')) {
        if (s0.m === 'seated' && !s0.act)
          expect(s1.m === 'exiting', 'no-response', 'pressing F while seated did not start getting out');
        else expect(!diff().length, 'side-effect', `${s0.m} mode: pressing F unexpectedly changed ${diff()}`);
      }
      if (is('C')) {
        if (s0.m === 'seated' && !s0.act)
          expect(s1.m === 'switching', 'no-response', 'pressing C while seated did not start switching seats');
        else expect(!diff().length, 'side-effect', `${s0.m} mode: pressing C unexpectedly changed ${diff()}`);
      }
      if (is('V')) {
        if (!s0.act || s0.act === 'land')
          expect(s1.act !== s0.act || s1.m !== s0.m, 'no-response', `${s0.m} mode: pressing V did nothing`);
        else
          expect(!diff().length, 'side-effect', `pressing V during the ${s0.act} move unexpectedly changed ${diff()}`);
      }
      if (is('E') && cur && fresh && !s0.act && !input.looking) used(cur, s0, s1, 'and pressed E');
      if (is('E') && !cur && fresh)
        expect(!diff().length, 'side-effect', `the crosshair is on nothing, but pressing E changed ${diff()}`);
    } else if (menu && light() === false)
      bad('menu-key', `${say1} did nothing (panel.js says the number keys, N, M and L keep working in the menu)`);
    else if (light() === null && !is('H') && code !== 'Escape' && code !== 'Enter' && code !== 'Space')
      expect(!diff().length, 'side-effect', `${say1} unexpectedly changed ${diff()}`);
    if (is('E') || is('F') || is('C') || is('V')) fresh = false;
  }
  const kPix = () => 0.0021 * player.sensitivity * (Math.tan((camera.fov * RAD) / 2) / Math.tan(30 * RAD));
  function look(dx, dy) {
    const drag = !dev.locked && dev.buttons & 1 && dev.grab;
    move(dx, dy);
    const m = mode();
    if (
      ui() !== 'play' ||
      !input.active ||
      player.action ||
      (m !== 'walk' && m !== 'seated') ||
      !(dev.locked ? !dev.buttons : drag)
    ) {
      lookWatch = null;
      return;
    }
    const w = lookWatch ?? { m, yaw: player.yaw, pitch: player.pitch, dx: 0, dy: 0, n: 0 };
    w.dx += dx;
    w.dy += dy;
    w.n++;
    lookWatch =
      Math.hypot(w.dx, w.dy) > 590 || Math.abs(w.dx) < 3 || (m === 'seated' && Math.abs(player.yaw - Math.PI) > 2.3)
        ? null
        : w;
  }
  // Turn the view toward a point. While seated the neck has limits; a point out of reach is left at that
  function turnTo(q) {
    const { x, y, z } = camera.position;
    const k = kPix();
    const dx = -wrap(Math.atan2(x - q.x, z - q.z) - player.yaw) / k;
    const dy = -(Math.atan2(q.y - y, Math.hypot(q.x - x, q.z - z)) - player.pitch) / k;
    const l = Math.max(1, Math.hypot(dx, dy) / 420);
    look(Math.round(dx / l), Math.round(dy / l));
    return Math.hypot(dx, dy) * k;
  }
  const spotOn = (id, r1, r2) => {
    const it = interact.list().find((i) => i.id === id);
    if (!it) return null;
    let o = null;
    it.object.traverse((c) => {
      if (c.isMesh && !o) o = c;
    });
    if (!o) return null;
    const at = o.geometry.attributes.position;
    const box = new THREE.Box3().setFromBufferAttribute(at);
    const v = new THREE.Vector3();
    return () => {
      if (/^screen/.test(id)) {
        v.fromBufferAttribute(at, 0);
        box.getSize(v);
        const s = v.clone();
        v.set(box.min.x + s.x * r1, box.min.y + s.y * r2, box.min.z + s.z * (s.z > s.y ? r2 : 0.5));
      } else
        v.fromBufferAttribute(at, Math.floor(r1 * at.count)).lerp(
          box.getCenter(new THREE.Vector3()),
          id === 'steering' || /^(ambient|paddle)/.test(id) ? 0 : 0.6 + 0.4 * r2,
        );
      return v.applyMatrix4(o.matrixWorld).clone();
    };
  };
  // Move the cursor to a point in the view (-1 to 1 on both axes)
  const point = (nx, ny) =>
    move(Math.round(((nx + 1) / 2) * innerWidth - dev.x), Math.round(((1 - ny) / 2) * innerHeight - dev.y));
  async function blank(dt) {
    for (const [u, v] of [
      [0, 0],
      [0.7, 0.75],
      [-0.7, 0.75],
      [0, 0.9],
      [0.9, 0.1],
      [-0.9, 0.1],
      [0.8, -0.8],
      [-0.8, -0.8],
      [0.4, 0.95],
      [-0.4, 0.95],
    ]) {
      point(u, v);
      await frame(dt);
      if (!interact.current || bag.length) return true;
    }
    return !interact.current?.drag;
  }
  // Walk a route by really holding W and turning; returns whether it arrived. Without the lock, turning needs the left
  // button: move the cursor to an empty spot, then press
  async function follow(route, dt, run, sec) {
    const goal = route.at(-1);
    const i0 = dev.locked ? 0 : 1;
    if (i0) {
      await blank(dt);
      press(0);
    }
    await key('KeyW');
    if (run) await key('ShiftLeft');
    let ok = false;
    for (let t = 0; t < sec && !bag.length; t += dt) {
      if (mode() !== 'walk' || ui() !== 'play') break;
      const { pos } = player;
      while (route.length > 1 && Math.hypot(route[0][0] - pos.x, route[0][1] - pos.z) < 0.3) route.shift();
      if (Math.hypot(goal[0] - pos.x, goal[1] - pos.z) < 0.35) {
        ok = true;
        break;
      }
      const err = turnTo({ x: route[0][0], y: PLAYER.height - 0.2, z: route[0][1] });
      if (err > 0.9 && dev.keys.has('KeyW')) {
        dev.keys.delete('KeyW');
        keyEvent('keyup', 'KeyW');
      } else if (err < 0.7 && !dev.keys.has('KeyW')) await key('KeyW');
      await frame(dt);
    }
    for (const k of ['KeyW', 'ShiftLeft']) if (dev.keys.delete(k)) keyEvent('keyup', k);
    if (i0) lift(0);
    return ok;
  }
  // Its own pathfinding (A*, 25 cm grid), independent of the waypoints in the code under test
  function path(from, to) {
    const G = 0.25;
    const key2 = (i, j) => i + ',' + j;
    const free = (x, z) => NAV.isFree(ctx, x, z, PLAYER.radius);
    const R = [Math.round(to[0] / G), Math.round(to[1] / G)];
    const openSet = [];
    const seen = new Map();
    const add = (i, j, g, prev) => {
      const k = key2(i, j);
      const o = seen.get(k);
      if (o && o.g <= g) return;
      if (!o && !free(i * G, j * G)) return;
      const n = { i, j, g, f: g + Math.hypot(i - R[0], j - R[1]), prev };
      seen.set(k, n);
      openSet.push(n);
    };
    const ci = Math.round(from[0] / G);
    const cj = Math.round(from[1] / G);
    for (let i = -2; i <= 2; i++)
      for (let j = -2; j <= 2; j++)
        if (NAV.isClear(ctx, from, [(ci + i) * G, (cj + j) * G], PLAYER.radius - 0.02))
          add(ci + i, cj + j, Math.hypot(i, j), null);
    for (let guard = 0; openSet.length && guard < 9000; guard++) {
      let best = 0;
      for (let i = 1; i < openSet.length; i++) if (openSet[i].f < openSet[best].f) best = i;
      const n = openSet[best];
      openSet[best] = openSet.at(-1);
      openSet.pop();
      if (seen.get(key2(n.i, n.j)) !== n) continue;
      if (Math.hypot(n.i - R[0], n.j - R[1]) < 1.5) {
        const out = [];
        for (let q = n; q; q = q.prev) out.unshift([q.i * G, q.j * G]);
        const slim = [out[0]];
        for (let i = 1, last = 0; i < out.length; i++)
          if (i === out.length - 1 || !NAV.isClear(ctx, out[last], out[i + 1], PLAYER.radius + 0.03)) {
            slim.push(out[i]);
            last = i;
          }
        return slim;
      }
      for (const [u, w] of [
        [1, 0],
        [-1, 0],
        [0, 1],
        [0, -1],
        [1, 1],
        [1, -1],
        [-1, 1],
        [-1, -1],
      ])
        add(n.i + u, n.j + w, n.g + Math.hypot(u, w), n);
    }
    return null;
  }
  const releaseAll = () => {
    for (const k of [...dev.keys]) {
      dev.keys.delete(k);
      keyEvent('keyup', k);
    }
    for (const b of [0, 1, 2]) lift(b);
  };
  async function resume() {
    if (peeking()) {
      await key('KeyH');
      dev.keys.delete('KeyH');
      keyEvent('keyup', 'KeyH');
    }
    if (ui() === 'menu') {
      escWatch = null;
      click($('#resume'));
      await flush();
    }
    for (let i = 0; i < 40 && !(ui() === 'play' && input.active); i++) await frame(1 / 20);
    expect(
      ui() === 'play' && input.active,
      'stuck',
      `still not back in play mode 2 s after clicking the resume button: UI state ${ui()}, keys ${input.active ? 'active' : 'ignored'}`,
    );
  }
  async function until(ok, sec, dt = 1 / 30) {
    for (let t = 0; t < sec && !bag.length; t += dt) {
      if (ok()) return true;
      await frame(dt);
    }
    return ok();
  }
  // Stop all input and check the player can get free: menu closes, move finishes, can get out and walk to the
  // showroom's far end
  async function probe() {
    escWatch = null;
    releaseAll();
    await resume();
    if (bag.length) return;
    if (!(await until(() => !player.action, 14)))
      return bad('stuck', `waited 14 s, but the ${player.action} move has not finished`);
    if (mode() === 'orbit') {
      await key('KeyV');
      releaseAll();
      if (!(await until(() => mode() !== 'orbit' && !player.action, 4)))
        return bad('stuck', 'pressing V does not leave the free camera');
    }
    if (mode() === 'seated') {
      await key('KeyF');
      releaseAll();
      if (!(await until(() => mode() === 'walk' && !player.action, 10)))
        return bad('stuck', 'still in the car 10 s after pressing F while seated');
    }
    if (bag.length) return;
    const { pos } = player;
    const far = [
      [6, 8.5],
      [-6, 8.5],
      [6, -8.5],
      [-6, -8.5],
    ].sort((p1, p2) => Math.hypot(p2[0] - pos.x, p2[1] - pos.z) - Math.hypot(p1[0] - pos.x, p1[1] - pos.z))[0];
    const route = path([pos.x, pos.z], far);
    if (!route) return bad('trapped', `no route from (${f2(pos.x)}, ${f2(pos.z)}) to the far end of the showroom`);
    const len = route.reduce((s, q, i) => s + (i ? Math.hypot(q[0] - route[i - 1][0], q[1] - route[i - 1][1]) : 0), 0);
    if (!(await follow(route.slice(), 1 / 30, true, 5 + len / 2)) && !bag.length)
      bad(
        'trapped',
        `a route exists, but walking it with W held does not reach the far end of the showroom: stopped at (${f2(player.pos.x)}, ${f2(player.pos.z)}), target ${far}`,
      );
  }
  // To click something else, any mouse buttons being held have to be released first
  const click = (el) => {
    for (const b of [0, 1, 2]) lift(b);
    dev.actAt = vt;
    el.focus?.({ preventScroll: true });
    el.click();
  };
  const DO = {
    async step(dt, n) {
      for (let i = 0; i < n && !bag.length; i++) await frame(dt);
    },
    down: key,
    async up(code) {
      if (dev.keys.delete(code)) keyEvent('keyup', code);
    },
    async rep(code) {
      if (dev.keys.has(code)) keyEvent('keydown', code, true);
    },
    async look(dx, dy) {
      look(dx, dy);
    },
    async wheel(d, n) {
      for (let i = 0; i < n; i++)
        canvas.dispatchEvent(new WheelEvent('wheel', { deltaY: d * 100, bubbles: true, cancelable: true }));
    },
    async mdown(b) {
      const it = fresh && ui() === 'play' && input.active && !player.action ? interact.current : null;
      const s0 = snap();
      const n = fired.length;
      const on = dev.buttons & 1;
      press(b);
      await flush();
      if (b === 0 && !on && dev.locked && it && !it.drag) {
        if (fired.length === n)
          bad('no-response', `aimed at ${it.id} and pressed the left button, but nothing was triggered`);
        else used(it, s0, snap(), 'and pressed the left button');
        fresh = false;
      }
    },
    async mup(b) {
      const it = !dev.locked && dev.live && ui() === 'play' && !player.action ? interact.current : null;
      const ok = it && !it.drag && dev.travel < 4 && interact.usable(it.id) && b === 0 && dev.buttons & 1;
      const s0 = snap();
      const n = fired.length;
      lift(b);
      await flush();
      if (ok && fired.length === n && !dev.locked)
        bad('no-response', `clicked ${it.id} without pointer lock, but nothing was triggered`);
      else if (ok && !dev.locked) used(it, s0, snap(), 'and clicked');
      if (b === 0) fresh = false;
    },
    // Switching to another window: the key-release events never arrive, and pointer lock is released too
    async blur() {
      dev.keys.clear();
      dev.buttons = 0;
      window.dispatchEvent(new Event('blur'));
      unlock();
      await flush();
    },
    async click(sel) {
      const el = $(sel);
      if (el && !el.disabled && el.offsetParent && ui() === 'menu') {
        click(el);
        await flush();
      }
    },
    async slide(k, u) {
      const i = $(`[data-fader=${k}] input`);
      if (!i || !i.offsetParent || ui() !== 'menu') return;
      i.focus({ preventScroll: true });
      i.value = +i.min + (+i.max - +i.min) * u;
      i.dispatchEvent(new Event('input', { bubbles: true }));
    },
    async canvas(hold = 0, dx = 0) {
      if (ui() !== 'menu') return;
      press(0);
      await flush();
      if (hold) {
        for (let t = 0; t < hold && !bag.length; t += 1 / 60) {
          if (dx && t >= hold / 2 && t < hold / 2 + 1 / 60) move(dx, 1);
          await frame(1 / 60);
        }
      }
      lift(0);
      await flush();
    },
    async aim(id, r1, r2, dt) {
      const at = spotOn(id, r1, r2);
      const can = () => (mode() === 'seated' || mode() === 'walk') && !player.action && ui() === 'play' && !bag.length;
      const v = new THREE.Vector3();
      if (!at) return;
      if (dev.locked) {
        for (let i = 0; i < 40 && can(); i++) {
          const err = turnTo(at());
          await frame(dt);
          if (interact.current?.id === id && err < 0.05) break;
        }
        return;
      }
      // No pointer lock: drag until the target is in view, then move the cursor onto it
      const seen = () => {
        camera.updateMatrixWorld();
        v.copy(at()).project(camera);
        return v.z < 1 && Math.abs(v.x) < 0.85 && Math.abs(v.y) < 0.85;
      };
      if (dev.buttons & 1) lift(0);
      if (!seen() && can()) {
        await blank(dt);
        press(0);
        for (let i = 0; i < 40 && can() && !(seen() && i > 2); i++) {
          turnTo(at());
          await frame(dt);
        }
        lift(0);
      }
      for (let i = 0; i < 6 && can(); i++) {
        seen();
        point(clamp(v.x, -0.98, 0.98), clamp(v.y, -0.98, 0.98));
        await frame(dt);
        if (interact.current?.id === id) break;
      }
    },
    async walk(x, z, run, sec, dt) {
      if (mode() !== 'walk' || player.action || ui() !== 'play') return;
      const { pos } = player;
      const r = NAV.findRoute(ctx, [pos.x, pos.z], ctx.colliders.resolve(x, z, PLAYER.radius + 0.01));
      await follow(r ?? [[x, z]], dt, run, sec);
    },
    probe,
    async render() {
      ctx.renderer.render(1 / 60);
    },
    async set(k, v) {
      state.set(k, v);
      await flush();
    },
  };
  async function exec(op) {
    if (!['step', 'up', 'look', 'wheel', 'render'].includes(op[0])) escWatch = null;
    if (op[0] !== 'step') {
      total.inputs++;
      history.push({ t: f2(round.t), frame: round.frame, op });
      if (history.length > 400) history.splice(0, 200);
    }
    try {
      await DO[op[0]](...op.slice(1));
    } catch (e) {
      crash(`step "${say(op)}" `, e);
    }
  }

  // ---------- 7. Back to the start: every round begins from the same state, so it can be replayed alone ----------
  async function reset({ x = 4.7, z = 5.9, at = [0, 0.75, 0.2], lock = true, calm = false } = {}) {
    quiet = true;
    round = { frame: 0, t: 0, dt: 0 };
    releaseAll();
    timers.size > 200 && timers.clear();
    dev.byEsc = false;
    if (peeking()) {
      keyEvent('keydown', 'KeyH');
      keyEvent('keyup', 'KeyH');
    }
    input.unlock();
    await flush();
    await clock(3000);
    dev.allow = lock;
    dev.escAt = -1e9;
    for (const [k, v] of Object.entries(INITIAL_STATE)) if (!['mode', 'seat', 'quality'].includes(k)) state.set(k, v);
    player.reducedMotion = calm;
    ctx.settings.sensitivity = 1;
    player.sensitivity = 1;
    Math.random = rng(12345);
    if (car.lights?.reading) car.lights.setReading(false);
    player.teleport(x, z, at);
    if (ui() !== 'play') {
      bus.emit('ui:start', {});
      await flush();
    }
    await clock(400);
    for (let i = 0; i < 300; i++) {
      app.step(1 / 30, 1 / 30);
      await clock(1000 / 30);
      if (i > 30 && !car.doorAmount('L') && !car.doorAmount('R') && car.rpm < 1 && Math.abs(state.get('steer')) < 1e-3)
        break;
    }
    player.teleport(x, z, at);
    app.step(1 / 60, 1 / 60);
    quiet = false;
    round = { frame: 0, t: 0, dt: 0 };
    bag = [];
    cam = null;
    history = [];
    since = {};
    lookWatch = escWatch = null;
    fresh = true;
    overlap = 0;
    if (!(ui() === 'play' && input.active))
      bad('reset', `could not reset to the start: UI state ${ui()}, keys ${input.active ? 'active' : 'ignored'}`);
  }

  // ---------- 8. The monkey's brain: half purposeful (walk to a door, get in, press buttons), half mischief ----------
  function setup(R) {
    // Conditions for this round
    const r = R();
    const side = R() < 0.5 ? 1 : -1;
    let start = {};
    if (r < 0.5) start = { x: side * (1.35 + R() * 1.2), z: -0.7 + R() * 1.9, at: [side * 0.9, 0.7, 0.3] };
    else if (r < 0.75) start = { x: -10.5 + R() * 21, z: -11.5 + R() * 23, at: [R() * 6 - 3, 1, R() * 6 - 3] };
    const d = R();
    const dt = opt.dt === 'mix' ? (d < 0.55 ? 'real' : d < 0.75 ? 'slow' : 'wild') : opt.dt;
    return {
      start: { ...start, lock: R() < 0.8, calm: R() < 0.12 },
      dt,
      sec: 20 + R() * 40,
      noise: [0.15, 0.35, 0.7][(R() * 3) | 0],
    };
  }
  function* brain(R, cfg) {
    const chance = (q) => R() < q;
    const pick = (l) => l[(R() * l.length) | 0];
    const range = (u, w) => u + R() * (w - u);
    const int = (u, w) => Math.floor(range(u, w + 1));
    const held = new Map();
    const r4 = (v) => +v.toFixed(4);
    const dt = () =>
      r4(
        cfg.dt === 'real'
          ? chance(0.75)
            ? range(0.0145, 0.0185)
            : range(0.001, 0.05)
          : cfg.dt === 'slow'
            ? range(0.03, 0.05)
            : chance(0.012)
              ? 5
              : chance(0.4)
                ? range(0.001, 0.1)
                : range(0.05, 0.5),
      );
    function* wait(sec) {
      for (let left = sec; left > 1e-4;) {
        const d = dt();
        const n = clamp(Math.round(Math.min(left, 0.2) / d), 1, 12);
        yield ['step', d, n];
        left -= d * n;
        for (const [k, s] of held)
          if (!dev.keys.has(k)) held.delete(k);
          else if (s <= d * n) {
            held.delete(k);
            yield ['up', k];
          } else held.set(k, s - d * n);
      }
    }
    function* tap(k, sec = chance(0.3) ? 0 : range(0.01, 0.15)) {
      yield ['down', k];
      if (sec) yield* wait(sec);
      yield ['up', k];
    }
    function* hold(k, sec) {
      if (!dev.keys.has(k)) yield ['down', k];
      held.set(k, sec);
    }
    function* use(id) {
      yield ['aim', id, r4(R()), r4(R()), dt()];
      if (chance(0.7)) yield* tap('KeyE');
      else {
        yield ['mdown', 0];
        yield* wait(range(0, 0.2));
        yield ['mup', 0];
      }
    }
    const flick = () => {
      const s = pick([8, 40, 150, 500, 2500]);
      return ['look', Math.round(range(-s, s)), Math.round(range(-s, s) * 0.5)];
    };
    function* chord() {
      const list = chance(0.5)
        ? [
            ['mdown', 0],
            ['mdown', 2],
            ['mup', 0],
            ['mup', 2],
          ]
        : [
            ['mdown', 2],
            ['mdown', 0],
            ['mup', 2],
            ['mup', 0],
          ];
      for (const o of list) {
        yield o;
        yield* wait(range(0, 0.2));
        if (chance(0.5)) yield flick();
      }
    }
    const ANY = [
      'KeyE',
      'KeyF',
      'KeyC',
      'KeyV',
      'KeyE',
      'KeyF',
      'KeyC',
      'KeyV',
      'Space',
      'ControlLeft',
      'ShiftLeft',
      'KeyL',
      'KeyM',
      'KeyH',
      'KeyB',
      'KeyQ',
      'KeyW',
      'KeyA',
      'KeyS',
      'KeyD',
      'ArrowUp',
      'ArrowLeft',
      'Digit1',
      'Digit2',
      'Digit3',
      'Digit4',
      'Digit5',
      'Digit6',
      'Digit7',
      'Digit9',
      'Escape',
      'Enter',
      'KeyN',
    ];
    function* noise() {
      const k = pick([
        'tap',
        'tap',
        'tap',
        'spam',
        'look',
        'look',
        'wheel',
        'mouse',
        'drag',
        'chord',
        'hold',
        'hold',
        'esc',
        'blur',
        'two',
        'night',
      ]);
      if (k === 'tap') yield* tap(pick(ANY));
      else if (k === 'spam') {
        const c = pick(['KeyE', 'KeyE', 'KeyF', 'KeyC', 'KeyV', 'KeyV', 'Space', 'KeyL', 'KeyH', 'Escape']);
        for (let i = int(2, 12); i > 0; i--) {
          yield* tap(c, chance(0.5) ? 0 : range(0.01, 0.06));
          if (chance(0.7)) yield* wait(range(0.01, 0.25));
        }
      } else if (k === 'look')
        for (let i = int(1, 6); i > 0; i--) {
          yield flick();
          yield* wait(0.016);
        }
      else if (k === 'wheel') yield ['wheel', pick([-1, 1]), pick([1, 1, 3, 40])];
      else if (k === 'mouse') {
        yield ['mdown', pick([0, 0, 0, 1, 2])];
        yield* wait(range(0, 0.15));
        for (const b of [0, 1, 2]) yield ['mup', b];
      } else if (k === 'drag') {
        yield ['mdown', 0];
        for (let i = int(2, 14); i > 0; i--) {
          yield flick();
          yield* wait(range(0.01, 0.05));
        }
        if (chance(0.8)) yield ['mup', 0];
      } else if (k === 'chord') yield* chord();
      else if (k === 'hold') {
        yield* hold(
          pick(['KeyW', 'KeyA', 'KeyS', 'KeyD', 'Space', 'ControlLeft', 'ShiftLeft', 'KeyC', 'KeyE', 'KeyB']),
          range(0.2, 4),
        );
        if (chance(0.4)) {
          yield* wait(0.5);
          for (const c of held.keys()) yield ['rep', c];
        }
      } else if (k === 'esc') yield* tap('Escape');
      else if (k === 'blur') yield ['blur'];
      else if (k === 'two') {
        const c = pick(ANY);
        const d = pick(ANY);
        yield ['down', c];
        yield ['down', d];
        yield* wait(range(0, 0.1));
        yield ['up', c];
        yield ['up', d];
      } else if (chance(0.3)) yield* tap('KeyN');
    }
    function* inMenu() {
      const k = pick([
        'wait',
        'esc',
        'resume',
        'resume',
        'canvas',
        'pass',
        'pass',
        'dead',
        'page',
        'radio',
        'slide',
        'mute',
        'enter',
        'twice',
        'h',
      ]);
      if (k === 'wait') yield* wait(range(0.05, 1.5));
      else if (k === 'esc') yield* tap('Escape');
      else if (k === 'resume') yield ['click', '#resume'];
      else if (k === 'canvas') yield chance(0.3) ? ['canvas'] : ['canvas', r4(range(0.03, 0.25)), int(-4, 4)];
      else if (k === 'pass')
        yield* tap(pick(['Digit1', 'Digit2', 'Digit3', 'Digit4', 'Digit5', 'Digit6', 'KeyL', 'KeyM']));
      else if (k === 'dead') yield* tap(pick(['KeyW', 'KeyE', 'KeyF', 'KeyC', 'KeyV', 'Space', 'ControlLeft', 'KeyB']));
      else if (k === 'page')
        yield [
          'click',
          pick([
            '[data-view=menu] [data-to=keys]',
            '[data-view=menu] [data-to=credits]',
            '[data-view=keys] .go',
            '[data-view=credits] .go',
          ]),
        ];
      else if (k === 'radio')
        yield [
          'click',
          chance(0.9)
            ? `input[name=paint][value=${pick(PAINTS).id}]`
            : `input[name=mood][value=${pick(['day', 'night'])}]`,
        ];
      else if (k === 'slide') yield ['slide', pick(['exposure', 'sensitivity', 'volume']), r4(R())];
      else if (k === 'mute') yield ['click', '#mute'];
      else if (k === 'enter') yield* tap('Enter');
      else if (k === 'twice') {
        yield ['click', '#resume'];
        yield* tap('Escape', 0);
      } else yield* tap('KeyH');
      yield* wait(range(0.01, 0.3));
    }
    function* onFoot() {
      const s = player.pos.x > 0 ? 'L' : 'R';
      const k = SIGN[s];
      const g = pick([
        'car',
        'car',
        'car',
        'car',
        'wander',
        'wander',
        'keys',
        'keys',
        'crouch',
        'spam',
        'orbit',
        'sweep',
        'wheel',
        'idle',
      ]);
      if (g === 'car') {
        if (!state.get('door' + s)) {
          yield ['walk', r4(k * range(1.35, 2.3)), r4(range(-0.5, 1)), chance(0.6), 7, dt()];
          yield* use('door_out_' + s);
          yield* wait(range(0, 2));
        }
        yield ['walk', r4(k * range(1.35, 2.3)), r4(range(-0.9, 0.9)), chance(0.6), 7, dt()];
        if (chance(0.3)) yield* hold('KeyW', range(0.2, 1));
        yield ['aim', 'enter_' + s, 0.5, 0.9, dt()];
        yield* tap('KeyE');
      } else if (g === 'wander')
        yield ['walk', r4(range(-10.5, 10.5)), r4(range(-11.5, 11.5)), chance(0.7), range(1, 8), dt()];
      else if (g === 'keys') {
        if (chance(0.25)) {
          yield ['walk', r4(pick([-1, 1]) * (ROOM.x - 1)), r4(range(-11, 11)), true, 6, dt()];
          yield* hold('ShiftLeft', 3);
        }
        yield* hold(pick(['KeyW', 'KeyA', 'KeyS', 'KeyD']), range(0.2, 3));
        if (chance(0.5)) yield* hold(pick(['KeyW', 'KeyA', 'KeyD']), range(0.2, 2));
        if (chance(0.5)) yield* hold('ShiftLeft', range(0.3, 2));
        yield flick();
        yield* wait(range(0.1, 1));
      } else if (g === 'crouch') yield* chance(0.6) ? tap('KeyC') : hold(pick(['KeyC', 'ControlLeft']), range(0.3, 3));
      else if (g === 'spam') {
        yield ['aim', 'door_out_' + s, r4(R()), r4(R()), dt()];
        for (let i = int(2, 8); i > 0; i--) {
          yield* tap('KeyE', 0);
          yield* wait(range(0.02, 1.4));
        }
      } else if (g === 'orbit') {
        yield* tap('KeyV');
        yield* wait(range(0, 2));
      } else if (g === 'sweep') {
        yield ['walk', r4(k * range(1.2, 1.7)), r4(range(-0.4, 1.3)), chance(0.5), 7, dt()];
        yield ['aim', 'door_out_' + s, r4(R()), r4(R()), dt()];
        yield* tap('KeyE');
        yield* hold(pick(['KeyW', 'KeyA', 'KeyD', 'KeyS']), range(0.3, 2));
        yield* wait(range(0.2, 1.8));
      } else if (g === 'wheel') yield ['wheel', pick([-1, 1]), int(1, 12)];
      else yield* wait(range(0.2, 3));
    }
    function* inSeat() {
      const s = state.get('seat');
      const g = pick([
        'use',
        'use',
        'use',
        'use',
        'engine',
        'engine',
        'gas',
        'gas',
        'lean',
        'lean',
        'lean',
        'steer',
        'steer',
        'screen',
        'screen',
        'switch',
        'out',
        'orbit',
        'shut',
        'idle',
      ]);
      const list = interact
        .list()
        .filter((i) => i.zone !== 'outside' && interact.usable(i.id))
        .map((i) => i.id);
      if (g === 'use') yield* use(pick(list));
      else if (g === 'engine') {
        if (!state.get('startCover')) yield* use('cover_start');
        yield* wait(range(0, 0.7));
        yield* use('btn_start');
        yield* wait(range(0, 3));
      } else if (g === 'gas') {
        yield* hold('Space', range(0.1, 5));
        yield* wait(range(0.1, 3));
      } else if (g === 'lean') {
        yield flick();
        yield* hold(pick(['KeyW', 'KeyA', 'KeyS', 'KeyD']), range(0.3, 2));
        if (chance(0.5)) yield* hold(pick(['KeyW', 'KeyA', 'KeyD']), range(0.3, 2));
        yield* wait(range(0.2, 1.5));
        if (chance(0.4)) yield flick();
      } else if (g === 'steer' && s === 'L') {
        yield ['aim', 'steering', r4(R()), 0.5, dt()];
        yield ['mdown', 0];
        for (let i = int(2, 12); i > 0; i--) {
          yield ['look', int(-200, 200), int(-60, 60)];
          yield* wait(0.03);
        }
        if (chance(0.25)) yield* tap(pick(['KeyC', 'KeyF', 'KeyV', 'Escape']));
        if (chance(0.2)) yield* chord();
        yield ['mup', 0];
      } else if (g === 'screen')
        for (let i = int(1, 6); i > 0; i--) {
          yield [
            'aim',
            pick(['screen_center', 'screen_center', 'screen_center', 'screen_passenger']),
            r4(R()),
            r4(R()),
            dt(),
          ];
          yield* tap('KeyE');
          yield* wait(range(0.02, 0.4));
        }
      else if (g === 'switch') yield* tap('KeyC');
      else if (g === 'out') yield* tap('KeyF');
      else if (g === 'orbit') {
        yield* tap('KeyV');
        yield* wait(range(0, 1.5));
      } else if (g === 'shut') {
        yield* hold(s === 'L' ? 'KeyA' : 'KeyD', range(0.5, 2));
        yield* hold('KeyW', range(0.2, 1.5));
        yield ['aim', pick(['door_in_', 'door_pull_']) + s, r4(R()), r4(R()), dt()];
        yield* tap('KeyE');
        yield* wait(range(0.2, 1.8));
      } else yield* wait(range(0.2, 3));
    }
    function* inOrbit() {
      const g = pick(['look', 'look', 'keys', 'keys', 'wheel', 'v', 'v', 'fc', 'idle']);
      if (g === 'look') {
        if (!dev.locked) yield ['mdown', 0];
        for (let i = int(1, 10); i > 0; i--) {
          yield flick();
          yield* wait(range(0.01, 0.1));
        }
        if (!dev.locked) yield ['mup', 0];
      } else if (g === 'keys') {
        yield* hold(pick(['KeyW', 'KeyS', 'KeyA', 'KeyD', 'KeyQ', 'KeyE']), range(0.2, 4));
        yield* wait(range(0.2, 2));
      } else if (g === 'wheel') yield ['wheel', pick([-1, 1]), int(1, 20)];
      else if (g === 'v') yield* tap('KeyV');
      else if (g === 'fc') yield* tap(pick(['KeyF', 'KeyC', 'KeyE']));
      else yield* wait(chance(0.15) ? 11 : range(0.2, 3));
    }
    for (let i = 1; ; i++) {
      if (ui() === 'menu') yield* inMenu();
      else if (chance(cfg.noise)) yield* noise();
      else if (player.action) {
        if (chance(0.5)) yield* tap(pick(['KeyE', 'KeyF', 'KeyC', 'KeyV', 'Escape', 'KeyE', 'KeyF', 'KeyC', 'KeyV']));
        yield* wait(range(0.03, 0.8));
      } else yield* { walk: onFoot, seated: inSeat, orbit: inOrbit }[mode()]?.() ?? wait(0.1);
      yield* wait(range(0, 0.25));
      if (i % 45 === 0) yield ['probe'];
    }
  }
  // One round. skip: problems already reported; if they recur in this round they are only counted and do not stop it
  async function play(seed, n, skip = []) {
    known = new Set(skip);
    try {
      return await playRound(seed, n);
    } finally {
      known = new Set();
    }
  }
  async function playRound(seed, n) {
    const R = rng(Math.imul(seed, 7919) + n * 104729);
    const cfg = setup(R);
    await reset(cfg.start);
    const ops = [];
    total.rounds++;
    if (!bag.length)
      for (const op of brain(R, cfg)) {
        ops.push(op);
        await exec(op);
        if (bag.length || round.t > cfg.sec || round.frame > 6000) break;
      }
    if (!bag.length) {
      ops.push(['probe']);
      await exec(['probe']);
    }
    return report(cfg.start, ops, { seed, round: n, dt: cfg.dt });
  }
  const report = (start, ops, more = {}) => ({
    ...more,
    start,
    frames: round.frame,
    sec: f2(round.t),
    bugs: bag.map((x) => ({ ...x, last: history.slice(-30).map((h) => `frame ${h.frame}, ${h.t}s  ${say(h.op)}`) })),
    ops: bag.length ? ops : undefined,
  });

  // ---------- 9. Replay and shorten ----------
  async function replay(start, ops, id = null, skip = [...known]) {
    known = new Set(skip);
    await reset(start);
    let used = 0;
    for (const op of ops) {
      used++;
      await exec(op);
      if (bag.length && (!id || bag.some((x) => x.id === id))) break;
      if (bag.length) bag = [];
    }
    return { hit: !id ? bag.length > 0 : bag.some((x) => x.id === id), used, ...report(start, ops) };
  }
  // Remove block after block; a block stays out if the problem still reproduces without it
  async function shrink(start, ops, id, ms, skip = []) {
    known = new Set(skip);
    try {
      return await shrinkNow(start, ops, id, ms);
    } finally {
      known = new Set();
    }
  }
  async function shrinkNow(start, ops, id, ms) {
    const end = wall() + ms;
    const test = async (s, l) => {
      const r = await replay(s, l, id);
      return r.hit ? l.slice(0, r.used) : null;
    };
    let best = await test(start, ops);
    let tries = 1;
    if (!best) return null;
    for (const s of [
      { ...start, lock: true, calm: false },
      { lock: true, calm: false },
    ]) {
      const r = await test(s, best);
      tries++;
      if (r) {
        best = r;
        start = s;
      }
    }
    // Remove whole kinds of input first
    for (const kind of ['wheel', 'render', 'rep', 'slide', 'blur', 'look', 'click', 'canvas', 'walk', 'up', 'aim']) {
      const l = best.filter((o) => o[0] !== kind);
      if (l.length === best.length || !l.length || wall() > end) continue;
      const r = await test(start, l);
      tries++;
      if (r) best = r;
    }
    for (let size = Math.max(1, best.length >> 1); wall() < end;) {
      let cut = false;
      for (let i = best.length - size; i > -size && wall() < end; i -= size) {
        const l = best.filter((_, j) => j < i || j >= i + size);
        if (!l.length) continue;
        const r = await test(start, l);
        tries++;
        if (r) {
          best = r;
          cut = true;
          i = Math.min(i, best.length);
        }
      }
      if (size === 1 && !cut) break;
      if (!cut || size > best.length) size = Math.max(1, Math.min(size >> 1, best.length >> 1));
    }
    // Replace with ordinary 60 fps frames
    for (let i = 0; i < best.length && wall() < end; i++)
      if (best[i][0] === 'step')
        for (const l of [[['step', 0.0167, Math.max(1, Math.round((best[i][1] * best[i][2]) / 0.0167))]]]) {
          const next = [...best.slice(0, i), ...l, ...best.slice(i + 1)];
          const r = await test(start, next);
          tries++;
          if (r && r.length >= i) {
            best = r;
            break;
          }
        }
    const merged = [];
    for (const o of best) {
      const q = merged.at(-1);
      if (o[0] === 'step' && q?.[0] === 'step' && q[1] === o[1]) q[2] += o[2];
      else merged.push([...o]);
    }
    if (await test(start, merged)) best = merged;
    await replay(start, best, id);
    return { start, ops: best, steps: best.map(say), tries, bug: bag.find((x) => x.id === id) };
  }

  // ---------- 10. Directed tricky sequences ----------
  const go = async (sec, dt = 1 / 60) => {
    for (let i = Math.max(1, Math.round(sec / dt)); i > 0 && !bag.length; i--) await frame(dt);
  };
  const tap = async (code, sec = 0.05) => {
    await exec(['down', code]);
    if (sec) await go(sec);
    await exec(['up', code]);
  };
  const need = (ok, msg) => {
    if (!ok) bad('case:' + caseName, msg);
  };
  let caseName = '';
  const beside = async (s, { open = true, x = 1.55, z = -0.1, ...o } = {}) => {
    await reset({ x: SIGN[s] * x, z, at: [SIGN[s] * 0.37, 0.6, 0.05], ...o });
    if (open) {
      state.set('door' + s, true);
      await go(2.4);
    }
  };
  const seated = async (s, o) => {
    await beside(s, o);
    await exec(['aim', 'enter_' + s, 0.5, 0.9, 1 / 60]);
    await tap('KeyE');
    await until(() => mode() === 'seated' && !player.action, 8);
    need(mode() === 'seated' && state.get('seat') === s, `could not get into seat ${s}, mode is ${mode()}`);
  };
  // The two sides mirror each other: by default the right side runs only half the cases; --cases full runs them all
  const half = (s, list) => (opt.full || s === 'L' ? list : list.filter((_, i) => i % 2));
  const run = async (s) => {
    state.set('startCover', true);
    await go(0.5);
    if (state.get('engine') === 'off') interact.run('btn_start');
    await go(s);
  };
  const CASES = {
    async keys_while_getting_in() {
      for (const s of SIDES)
        for (const when of [0.1, 0.5, 1.0, 1.6, 2.1])
          for (const k of ['KeyE', 'KeyF', 'KeyC', 'KeyV', 'Escape']) {
            await beside(s, {});
            await exec(['aim', 'enter_' + s, 0.5, 0.9, 1 / 60]);
            await tap('KeyE', 0);
            need(
              mode() === 'entering',
              `pressing E did not start getting in: mode is ${mode()}, crosshair on ${interact.current?.id}`,
            );
            await go(when);
            await tap(k);
            if (k === 'Escape') {
              need(ui() === 'menu', 'pressing Esc while getting in did not open the menu');
              await go(1.5);
              await exec(['click', '#resume']);
            }
            await until(() => !player.action, 6);
            await go(0.4);
            need(
              mode() === 'seated' && state.get('seat') === s && ui() === 'play',
              `${when} s into getting in, pressing ${kn(k)} ended in the wrong state (mode, seat, UI): ${mode()} ${state.get('seat')} ${ui()}`,
            );
            if (bag.length) return;
          }
    },
    async keys_while_getting_out() {
      for (const s of SIDES)
        for (const shut of half(s, [false, true]))
          for (const when of [0.1, 0.5, 1.0, 1.5])
            for (const k of ['KeyE', 'KeyF', 'KeyC', 'KeyV', 'Escape']) {
              await seated(s);
              if (shut) {
                state.set('door' + s, false);
                await go(1.6);
              }
              await tap('KeyF', 0);
              await go(when);
              await tap(k);
              if (k === 'Escape') {
                await go(1.5);
                await exec(['click', '#resume']);
              }
              await until(() => !player.action && ui() === 'play', 9);
              const m = mode();
              need(
                m === 'walk' || (k === 'KeyV' && m === 'orbit') || (k === 'KeyE' && m === 'entering'),
                `${when} s into getting out, pressing ${kn(k)} ended in the wrong mode: ${m}`,
              );
              if (bag.length) return;
            }
    },
    async keys_while_switching_seats() {
      for (const s of SIDES)
        for (const when of half(s, [0.05, 0.3, 0.7, 1.1, 1.28]))
          for (const k of ['KeyF', 'KeyC', 'KeyV', 'KeyE', 'Escape']) {
            await seated(s);
            await tap('KeyC', 0);
            await go(when);
            await tap(k, 0);
            if (k === 'Escape') {
              await go(1.5);
              await exec(['click', '#resume']);
            }
            await until(() => !player.action, 9);
            await go(0.3);
            need(
              mode() === 'seated' && state.get('seat') === OTHER[s],
              `${when} s into switching seats, pressing ${kn(k)} ended in the wrong state (mode, seat): ${mode()} ${state.get('seat')}`,
            );
            await exec(['probe']);
            if (bag.length) return;
          }
    },
    async keys_in_free_camera() {
      for (const from of ['walk', 'L', 'R'])
        for (const when of [0.05, 0.5, 2])
          for (const k of ['KeyF', 'KeyC', 'KeyE']) {
            from === 'walk' ? await reset({}) : await seated(from);
            await tap('KeyV');
            await go(when);
            const m = mode();
            const st = state.get('seat');
            await tap(k);
            await go(0.5);
            need(
              state.get('seat') === st && (mode() === m || mode() === 'orbit'),
              `pressing ${kn(k)} in the free camera changed the mode from ${m} to ${mode()}`,
            );
            await until(() => !player.action, 3);
            await tap('KeyV');
            await until(() => mode() !== 'orbit' && !player.action, 4);
            need(
              mode() === (from === 'walk' ? 'walk' : 'seated'),
              `entered the free camera from ${from}, but came out in mode ${mode()}`,
            );
            if (bag.length) return;
          }
    },
    async mash_v_in_free_camera() {
      for (const from of ['walk', 'L'])
        for (const gap of [0, 0.03, 0.1, 0.2, 0.35, 0.6]) {
          from === 'walk' ? await reset({}) : await seated(from);
          for (let i = 0; i < 9; i++) {
            await tap('KeyV', 0);
            if (gap) await go(gap);
          }
          await until(() => !player.action, 4);
          if (mode() === 'orbit') {
            await tap('KeyV');
            await until(() => mode() !== 'orbit' && !player.action, 4);
          }
          need(mode() === (from === 'walk' ? 'walk' : 'seated'), `pressing V every ${gap} s ended in mode ${mode()}`);
          if (bag.length) return;
        }
    },
    async walk_into_opening_door() {
      for (const s of SIDES)
        for (const z of [-0.5, -0.1, 0.3, 0.7, 1.1, 1.5])
          for (const after of [0.02, 0.2, 0.5]) {
            await reset({ x: SIGN[s] * 2.4, z, at: [0, 1.5, z] });
            state.set('door' + s, true);
            await go(after);
            await exec(['down', 'KeyW']);
            await exec(['down', 'ShiftLeft']);
            await go(2);
            await exec(['up', 'KeyW']);
            await exec(['up', 'ShiftLeft']);
            await exec(['down', 'KeyS']);
            const x0 = Math.abs(player.pos.x);
            await go(0.8);
            need(
              Math.abs(player.pos.x) > x0 + 0.5,
              `walked into the opening door at z=${z} and could not back out: ${f2(player.pos.x)}, ${f2(player.pos.z)}`,
            );
            if (bag.length) return;
          }
    },
    async stand_under_closing_door() {
      for (const s of SIDES)
        for (let x = 1.3; x < 2.1; x += opt.full ? 0.16 : 0.36)
          for (let z = -0.6; z < 1.7; z += opt.full ? 0.25 : 0.5)
            for (const crouch of opt.full ? [false, true] : [x > 1.5]) {
              await reset({ x: SIGN[s] * 3, z });
              state.set('door' + s, true);
              await go(2.2);
              player.teleport(SIGN[s] * x, z, [0, 1.2, z]);
              cam = null;
              if (crouch) await tap('KeyC');
              await go(0.3);
              state.set('door' + s, false);
              await go(0.7);
              if (crouch) {
                state.set('door' + s, true);
                await go(0.5);
                state.set('door' + s, false);
              }
              await go(1.6);
              const free = path([player.pos.x, player.pos.z], [SIGN[s] * 6, 8.5]);
              need(free, `cannot walk away after the door closed overhead: standing at ${f2(x)}, ${f2(z)}`);
              if (bag.length) return;
            }
    },
    async toggle_doors_at_random() {
      const R = rng(7);
      await reset({});
      for (let i = 0; i < 120 && !bag.length; i++) {
        const s = R() < 0.35 ? 'LR' : R() < 0.5 ? 'L' : 'R';
        for (const c of s) state.toggle('door' + c);
        await go(R() * R() * 1.5 + 0.017);
      }
      state.set('doorL', false);
      state.set('doorR', false);
      await go(3);
      need(!car.doorAmount('L') && !car.doorAmount('R'), 'the two doors did not end up fully closed');
    },
    async reopen_almost_closed_door() {
      for (const s of SIDES)
        for (let when = opt.full ? 0.5 : 1.2; when < 1.5 && !bag.length; when += s === 'L' || opt.full ? 0.02 : 0.05) {
          await beside(s, { x: 2.2, z: 0.2 });
          state.set('door' + s, false);
          await go(when);
          state.set('door' + s, true);
          await go(1.5);
        }
    },
    async get_out_with_doors_closed() {
      for (const s of SIDES)
        for (const wait of [0, 0.2, 0.6, 1, 2]) {
          await seated(s);
          state.set('doorL', false);
          state.set('doorR', false);
          if (wait) await go(wait);
          await tap('KeyF');
          await until(() => mode() === 'walk', 9);
          need(
            mode() === 'walk' && player.pos.x * SIGN[s] > 1.3,
            `9 s after pressing F with the doors closed, the mode is ${mode()}`,
          );
          await exec(['probe']);
          if (bag.length) return;
        }
    },
    async lean_out_then_close_door() {
      for (const s of SIDES)
        for (const yaw of opt.full ? [0, 0.7, 1.2, 1.6, 2.2] : [0.7, 1.6])
          for (const pitch of opt.full ? [-0.5, 0, 0.5] : [0, 0.5])
            for (const keys of half(s, [['KeyA'], ['KeyW'], ['KeyD', 'KeyW'], ['KeyA', 'KeyW'], ['KeyS']])) {
              await seated(s);
              for (let i = 0; i < 25; i++) {
                turnTo({
                  x: camera.position.x + SIGN[s] * Math.sin(yaw),
                  y: camera.position.y + Math.tan(pitch),
                  z: camera.position.z + Math.cos(yaw),
                });
                await frame(1 / 60);
              }
              for (const k of keys) await exec(['down', k]);
              await go(1);
              state.set('door' + s, false);
              await go(1.8);
              releaseAll();
              await go(0.6);
              if (bag.length) return;
            }
    },
    async engine() {
      await seated('L');
      need(!interact.run('btn_start'), 'the start button works with its cover closed');
      await exec(['aim', 'btn_start', 0.5, 1, 1 / 60]);
      need(interact.current?.id !== 'btn_start', 'the crosshair can reach the start button with its cover closed');
      await tap('KeyE');
      need(state.get('engine') === 'off', 'pressing E with the cover closed started the engine');
      for (const cutAt of [0.02, 0.5, 1.2, 1.7, 1.81, 1.9, 2.5]) {
        await seated('L');
        state.set('startCover', true);
        await go(0.5);
        need(interact.run('btn_start'), 'the start button does not work with its cover open');
        await go(cutAt);
        state.set('engine', 'off');
        await go(0.1);
        state.set('engine', 'starting');
        await go(1.7);
        need(
          state.get('engine') === 'starting',
          `engine stopped ${cutAt} s after the first start, then restarted: it fired up too early`,
        );
        await go(0.3);
        need(state.get('engine') === 'on', 'engine stopped, then restarted: it is still not running after 2 s');
        await go(4);
        need(car.rpm > 850 && car.rpm < 1300, `idle rpm is ${car.rpm}`);
        await exec(['down', 'Space']);
        await go(3);
        need(car.rpm > 8000, `after 3 s on the throttle, rpm is only ${car.rpm}`);
        for (const k of ['KeyC', 'KeyF', 'KeyV', 'Escape', 'blur'].slice(0, 1 + ((cutAt * 10) % 5))) {
          if (k === 'blur') await exec(['blur']);
          else await tap(k);
          await go(0.05);
          break;
        }
        releaseAll();
        await go(0.1);
        if (bag.length) return;
      }
    },
    async leave_with_throttle_down() {
      for (const how of ['KeyF', 'KeyC', 'KeyV', 'Escape', 'blur']) {
        await seated('L');
        await run(3);
        await exec(['down', 'Space']);
        await go(2);
        need(car.rpm > 7000, `no response to the throttle, rpm is ${car.rpm}`);
        how === 'blur' ? await exec(['blur']) : await tap(how);
        await go(0.4);
        need(state.get('throttle') === 0, `${how} while on the throttle: the throttle stayed open`);
        await go(6);
        need(car.rpm < 1400, `rpm did not drop after leaving: ${car.rpm}`);
        await exec(['probe']);
        if (bag.length) return;
      }
    },
    async leave_while_steering() {
      for (const lock of [true, false])
        for (const how of ['KeyF', 'KeyC', 'KeyV', 'Escape', 'blur', 'chord']) {
          await seated('L', { lock });
          await exec(['aim', 'steering', 0.3, 0.5, 1 / 60]);
          need(interact.current?.id === 'steering', 'not aimed at the steering wheel but at ' + interact.current?.id);
          await exec(['mdown', 0]);
          for (let i = 0; i < 10; i++) {
            await exec(['look', 30, 0]);
            await go(0.02);
          }
          need(Math.abs(state.get('steer')) > 0.2, 'dragging does not turn the steering wheel');
          if (how === 'blur') await exec(['blur']);
          else if (how === 'chord') {
            await exec(['mdown', 2]);
            await exec(['mup', 0]);
            await exec(['mup', 2]);
          } else await tap(how);
          await go(3.4);
          await exec(['mup', 0]);
          if (ui() === 'menu') {
            await exec(['click', '#resume']);
            await go(0.5);
          }
          if (lock && (mode() === 'seated' || mode() === 'walk')) {
            await exec(['look', 60, 0]);
            await go(0.05);
          }
          need(
            Math.abs(state.get('steer')) < 0.01,
            `${how} while dragging the steering wheel: it did not return to center, steer is ${f2(state.get('steer'))}`,
          );
          await exec(['probe']);
          if (bag.length) return;
        }
    },
    async change_paint_in_menu() {
      await reset({});
      await tap('Escape');
      need(ui() === 'menu', 'Esc did not open the menu');
      await go(0.5);
      for (const k of ['Digit3', 'KeyN', 'KeyM', 'KeyL']) await tap(k);
    },
    async drag_to_look_triggers_nothing() {
      for (const s of SIDES) {
        await beside(s, { open: false, lock: false, x: 1.75, z: 0.1 });
        player.teleport(SIGN[s] * 1.75, 0.1, [SIGN[s] * 0.95, 0.6, 0.25]);
        cam = null;
        point(0, 0);
        await go(0.1);
        const id = interact.current?.id;
        const d0 = state.get('door' + s);
        const y0 = player.yaw;
        need(id === 'door_out_' + s, `not aimed at the car door but at ${id}`);
        await exec(['mdown', 0]);
        for (let i = 0; i < 8; i++) {
          await exec(['look', 25, 0]);
          await go(0.02);
        }
        await exec(['mup', 0]);
        await go(0.1);
        if (state.get('door' + s) !== d0)
          bad(
            'drag-trigger',
            `in hold-and-drag mode (the pointer cannot be locked), holding the left button on ${id} and dragging to look around ${d0 ? 'closed' : 'opened'} the door`,
          );
        need(player.yaw !== y0, 'dragging did not turn the view');
        await exec(['aim', 'door_out_' + s, 0.4, 0.5, 1 / 60]);
        await exec(['mdown', 0]);
        await go(0.09);
        await exec(['mup', 0]);
        need(state.get('door' + s) !== d0, 'clicking the car door did nothing');
        if (bag.length) return;
      }
    },
    async flick_within_one_frame() {
      await beside('L', { open: false, lock: false, x: 1.75, z: 0.1 });
      await exec(['aim', 'door_out_L', 0.4, 0.5, 1 / 60]);
      await exec(['mdown', 0]);
      await exec(['look', 60, 0]);
      await exec(['mup', 0]);
      await go(0.1);
    },
    async drag_to_look_from_driver_seat() {
      await seated('L', { lock: false });
      await go(0.5);
      const ids = {};
      let stuck = 0;
      for (let i = 0; i < 12; i++) {
        need(await blank(1 / 60), 'found no empty spot on the screen to drag from');
        await exec(['mdown', 0]);
        const y0 = player.yaw;
        const id = interact.current?.id;
        for (let j = 0; j < 6; j++) {
          await exec(['look', i % 2 ? 30 : -30, 2]);
          await go(0.02);
        }
        await exec(['mup', 0]);
        if (Math.abs(player.yaw - y0) < 1e-6) {
          stuck++;
          ids[id] = 1;
        }
        await go(0.6);
      }
      if (stuck > 2)
        bad(
          'drag-stuck',
          `in hold-and-drag mode in the driver's seat, ${stuck} of 12 drags did not turn the view; the crosshair happened to be on ${Object.keys(ids)}`,
        );
    },
    async shaky_click_to_resume() {
      for (const lock of [true, false])
        for (const at of ['car door', 'start button', 'steering wheel'])
          for (const [hold, dx] of [
            [0, 0],
            [0.09, 2],
            [0.18, 3],
            [0.3, -2],
          ]) {
            if (at === 'car door') {
              await beside('L', { open: false, x: 1.75, z: 0.1, lock });
              await exec(['aim', 'door_out_L', 0.4, 0.5, 1 / 60]);
            } else {
              await seated('L', { lock });
              if (at === 'start button') state.set('startCover', true);
              await go(0.5);
              await exec(['aim', at === 'start button' ? 'btn_start' : 'steering', 0.4, 0.5, 1 / 60]);
            }
            const id = interact.current?.id;
            need(id, `not aimed at the ${at}`);
            await tap('Escape');
            await go(1.6);
            const s0 = snap();
            const y0 = player.yaw;
            await exec(['canvas', hold, dx]);
            for (let i = 0; i < 6; i++) {
              await exec(['look', 12, 0]);
              await go(0.03);
            }
            await go(0.3);
            const s1 = snap();
            const ch = Object.keys(s0).filter((k) => !Object.is(s0[k], s1[k]));
            need(ui() === 'play', 'clicking the view did not return to play mode');
            if (ch.length)
              bad(
                'phantom',
                `clicking the view to close the menu (held ${hold} s, hand shook ${dx} px) also triggered ${id} under the crosshair, which changed ${ch}`,
              );
            if (lock) need(player.yaw !== y0, 'after clicking the view to resume, moving the mouse does not turn it');
            if (bag.length) return;
          }
    },
    async click_to_relock_pointer() {
      for (const s of SIDES) {
        await beside(s, { open: false });
        player.teleport(SIGN[s] * 1.75, 0.1, [SIGN[s] * 0.95, 0.6, 0.25]);
        cam = null;
        await go(0.1);
        need(interact.current?.id === 'door_out_' + s, `not aimed at the car door but at ${interact.current?.id}`);
        await tap('Escape');
        await go(1.6);
        await tap('Escape');
        await go(2);
        need(
          ui() === 'play' && !dev.locked,
          `after closing the menu with Esc, the UI state is ${ui()} ${dev.locked ? 'and the pointer is unexpectedly locked' : ''}`,
        );
        point(0.1, -0.1);
        await go(0.1);
        const d0 = state.get('door' + s);
        await exec(['mdown', 0]);
        await go(0.1);
        await exec(['mup', 0]);
        await go(0.3);
        need(dev.locked, 'clicking the view did not lock the pointer');
        if (state.get('door' + s) !== d0)
          bad(
            'relock-click',
            `after closing the menu with Esc, clicking the view to lock the pointer again, as the hint says, also ${d0 ? 'closed' : 'opened'} the car door`,
          );
        if (bag.length) return;
      }
    },
    async mash_e() {
      for (const s of SIDES)
        for (const gap of [0, 1 / 60, 0.05, 0.13, 0.3]) {
          await beside(s, { open: false, x: 1.8, z: 0.2 });
          await exec(['aim', 'door_out_' + s, 0.4, 0.5, 1 / 60]);
          for (let i = 0; i < 15 && !bag.length; i++) {
            await tap('KeyE', 0);
            await go(gap || 1 / 60);
          }
          await go(2);
          await exec(['probe']);
          if (bag.length) return;
        }
    },
    async get_in_from_many_poses() {
      for (const calm of [false, true])
        for (const s of SIDES)
          for (const how of ['crouching', 'running', 'far', 'rear', 'front']) {
            const at = {
              crouching: [1.5, 0],
              running: [2.4, -0.2],
              far: [2.55, 0.3],
              rear: [1.5, -1.4],
              front: [1.6, 1.7],
            }[how];
            await beside(s, { x: at[0], z: at[1], calm });
            if (how === 'crouching') {
              await tap('KeyC');
              await go(0.6);
            }
            if (how === 'running') {
              await exec(['down', 'KeyW']);
              await exec(['down', 'ShiftLeft']);
              await go(0.25);
            }
            await exec(['aim', 'enter_' + s, 0.5, 0.95, 1 / 60]);
            const id = interact.current?.id;
            if (id !== 'enter_' + s) {
              releaseAll();
              continue;
            }
            await tap('KeyE');
            releaseAll();
            await until(() => !player.action, 10);
            need(mode() === 'seated' && state.get('seat') === s, `${how}: could not get in, mode is ${mode()}`);
            await exec(['probe']);
            if (bag.length) return;
          }
    },
    async menu_and_help_panel() {
      await reset({});
      for (const seq of [
        ['KeyH', 'Escape', 'Escape'],
        ['Escape', 'KeyH', 'Escape', 'Escape'],
        ['Escape', 'Escape'],
        ['KeyH', 'KeyH', 'Escape', 'KeyH', 'KeyH', 'Escape'],
        ['Escape', 'KeyH', 'KeyH', 'KeyH', 'Escape', 'Escape'],
      ])
        for (const gap of [0.02, 0.1, 0.35, 1.4]) {
          for (const k of seq) {
            await tap(k, 0);
            await go(gap);
          }
          await go(2);
          releaseAll();
          await resume();
          await exec(['down', 'KeyD']);
          const { x, z } = player.pos;
          await go(0.5);
          await exec(['up', 'KeyD']);
          need(
            Math.hypot(player.pos.x - x, player.pos.z - z) > 0.2,
            `after pressing ${seq.map(kn)} (${gap} s apart), the player cannot walk`,
          );
          if (bag.length) return;
        }
    },
    async esc_right_after_resume() {
      for (const lock of [true, false])
        for (const gap of [0, 0.02, 0.05, 0.09, 0.11, 0.14, 0.25, 0.5]) {
          await reset({ lock });
          await tap('Escape');
          need(ui() === 'menu', 'Esc did not open the menu');
          await go(1.6);
          await exec(['click', '#resume']);
          if (gap) await go(gap);
          await tap('Escape', 0);
          await go(3);
          if (ui() !== 'menu')
            bad('esc-lost', `pressed Esc ${gap} s after clicking the resume button, but the menu is not open`);
          if (bag.length) return;
        }
    },
    async press_every_button() {
      await seated('L');
      for (const s of SIDES) {
        if (state.get('seat') !== s) {
          await tap('KeyC');
          await until(() => mode() === 'seated' && !player.action, 4);
        }
        for (const it of interact.list()) {
          if (it.zone === 'outside' || /^(switch|door)/.test(it.id)) continue;
          if (!interact.usable(it.id)) continue;
          await exec(['aim', it.id, 0.37, 0.6, 1 / 60]);
          await tap('KeyE');
          await go(0.3);
          if (bag.length) return;
        }
      }
    },
    async tap_all_over_center_touchscreen() {
      await seated('L');
      await run(4.5);
      for (let j = 0; j < 14; j++)
        for (let i = 0; i < 7 && !bag.length; i++) {
          ctx.screens.hint('center', (i + 0.5) / 7, (j + 0.5) / 14);
          ctx.screens.tap('center', (i + 0.5) / 7, (j + 0.5) / 14);
          await go(0.12);
          if (j % 3 === 0) ctx.screens.canvas('center');
        }
      await go(3);
    },
    async five_second_frames() {
      for (const s of SIDES) {
        await beside(s);
        await exec(['aim', 'enter_' + s, 0.5, 0.9, 1 / 60]);
        await tap('KeyE', 0);
        for (let i = 0; i < 6; i++) await frame(5);
        need(mode() === 'seated', 'with 5 s frames, getting in did not finish');
        await tap('KeyC', 0);
        await frame(5);
        await frame(5);
        need(mode() === 'seated' && state.get('seat') === OTHER[s], 'with 5 s frames, switching seats did not finish');
        await tap('KeyF', 0);
        for (let i = 0; i < 6; i++) await frame(5);
        need(mode() === 'walk', 'with 5 s frames, getting out did not finish');
        if (bag.length) return;
      }
    },
  };
  async function runCase(name) {
    caseName = name;
    history = [];
    const f0 = total.frames;
    try {
      await CASES[name]();
    } catch (e) {
      crash(`case ${name} `, e);
    }
    releaseAll();
    return {
      name,
      frames: total.frames - f0,
      bugs: bag.map((x) => ({ ...x, last: history.slice(-30).map((h) => `frame ${h.frame}, ${h.t}s  ${say(h.op)}`) })),
    };
  }

  window.__monkey = {
    play,
    replay,
    shrink,
    runCase,
    cases: Object.keys(CASES),
    stats: () => ({ total: { ...total, sim: Math.round(total.sim) }, cover, hits, extreme, again, cost }),
    breathe: () => new Promise((r) => realTimeout(r, 0)),
  };
  return { cases: Object.keys(CASES), ms: Math.round(wall() - t0) };
}

// ====================================================================================================
// Command line part
// ====================================================================================================
(async () => {
  const seeds = String(flag('seed', 1))
    .split(',')
    .flatMap((x) => {
      const [a, b] = x.split('-').map(Number);
      return b ? Array.from({ length: b - a + 1 }, (_, i) => a + i) : [a];
    });
  const seconds = +flag('seconds', 60);
  const cases = flag('cases', '1');
  const out = path.resolve(flag('out', path.join(os.tmpdir(), 'revuelto-monkey')));
  const doShrink = +flag('shrink', 9);
  const verbose = flag('verbose', '0') !== '0';
  const only = flag('round', null);
  const skip = flag('skip', '');
  const file = flag('replay', null);
  const begin = Date.now();
  const { page, errors, close } = await open({ root: ROOT, size: [480, 270] });
  await page.click('#start');
  const info = await page.evaluate(pageSide, {
    dt: flag('dt', 'mix'),
    full: cases === 'full',
    audio: flag('audio', '0') !== '0',
  });
  console.log(`Seed: ${seeds.join()}; site: ${ROOT}; loaded in ${((Date.now() - begin) / 1000).toFixed(1)} s`);
  // found: problem id → details of the first occurrence, and the count
  const found = new Map();
  const call = (fn, ...a) => page.evaluate(([fn, a]) => window.__monkey[fn](...a), [fn, a]);
  const tell = async (r, where, again) => {
    for (const b of r.bugs) {
      if (found.has(b.id)) {
        found.get(b.id).times++;
        continue;
      }
      const before = [...skip.split(',').filter(Boolean), ...found.keys()];
      found.set(b.id, { times: 1, where, msg: b.msg });
      console.log(`\n✗ [${b.id}] ${b.msg}\n  in ${where}, frame ${b.frame} (${b.t} s)  ${JSON.stringify(b.state)}`);
      if (!r.ops) {
        console.log('  Last inputs:\n    ' + b.last.slice(-12).join('\n    '));
        continue;
      }
      console.log('  Last inputs (30 at most):\n    ' + b.last.join('\n    '));
      fs.mkdirSync(out, { recursive: true });
      const save = path.join(out, `${r.seed ?? 'x'}-${r.round ?? 'replay'}-${b.id.replace(/[^\w-]+/g, '_')}.json`);
      let min = null;
      if (doShrink) min = await call('shrink', r.start, r.ops, b.id, doShrink * 1000, before);
      fs.writeFileSync(
        save,
        JSON.stringify(
          {
            id: b.id,
            msg: b.msg,
            seed: r.seed,
            round: r.round,
            skip: before,
            start: min?.start ?? r.start,
            ops: min?.ops ?? r.ops,
          },
          null,
          1,
        ),
      );
      if (min)
        console.log(
          `  Shortest reproduction (${min.tries} attempts, steps cut from ${r.ops.length} to ${min.ops.length}; start ${JSON.stringify(min.start)}):\n    ` +
            min.steps.join('\n    '),
        );
      else if (doShrink)
        console.log(
          '  (Replaying the inputs on their own did not reproduce it; rerun the whole round with the same seed and round number)',
        );
      console.log(
        `  Replay: --replay ${save}   Whole round: ${again && again + (before.length ? ' --skip ' + before.join() : '')}`,
      );
    }
  };
  if (file) {
    const d = JSON.parse(fs.readFileSync(file, 'utf8'));
    const r = await call('replay', d.start, d.ops, null, d.skip ?? []);
    console.log(r.bugs.length ? 'Reproduced' : 'Not reproduced');
    await tell({ ...r, ops: null }, 'replay ' + path.basename(file), '');
  } else {
    if (cases !== '0' && only === null) {
      let pass = 0;
      let n = 0;
      for (const name of info.cases) {
        if (!/^(1|only|full)$/.test(cases) && !name.includes(cases)) continue;
        n++;
        const t = Date.now();
        const r = await call('runCase', name);
        if (!r.bugs.length) pass++;
        if (verbose || r.bugs.length)
          console.log(
            `${r.bugs.length ? '✗' : '✓'} case ${name} (${r.frames} frames, ${((Date.now() - t) / 1000).toFixed(1)} s)`,
          );
        await tell(r, 'case ' + name, '');
      }
      console.log(`\nDirected cases: ${n} run, ${pass} passed (${((Date.now() - begin) / 1000).toFixed(1)} s)`);
    }
    if (!/^(1|0)$/.test(cases)) {
      /* Directed cases only */
    } else if (only !== null) {
      const seed = seeds[0];
      const r = await call('play', seed, +only, skip.split(',').filter(Boolean));
      console.log(
        `Round ${only}: ${r.frames} frames, ${r.sec} s of simulated time, ${r.dt} frame times, problems: ${r.bugs.length}`,
      );
      await tell(r, `seed ${seed}, round ${only} (${r.dt} frame times)`, `--seed ${seed} --round ${only}`);
    } else
      for (const [i, seed] of seeds.entries())
        for (
          let n = 0, end = i ? Date.now() + seconds * 1000 : Math.max(begin + seconds * 1000, Date.now() + 10000);
          Date.now() < end;
          n++
        ) {
          const r = await call('play', seed, n, [...skip.split(',').filter(Boolean), ...found.keys()]);
          if (verbose)
            console.log(`round ${n} ${r.dt} ${r.frames} frames ${r.sec}s ${r.bugs.map((b) => b.id).join() || 'ok'}`);
          await tell(r, `seed ${seed}, round ${n} (${r.dt} frame times)`, `--seed ${seed} --round ${n}`);
          await call('breathe');
        }
  }
  const s = await call('stats');
  console.log(
    `\nRounds: ${s.total.rounds}, frames: ${s.total.frames}, simulated time: ${s.total.sim} s, inputs: ${s.total.inputs}, real time: ${((Date.now() - begin) / 1000).toFixed(1)} s\nFrames per state: ${Object.entries(
      s.cover,
    )
      .sort((a, b) => b[1] - a[1])
      .map(([k, v]) => k + ' ' + v)
      .join(', ')}\nTriggered: ${Object.entries(s.hits)
      .sort((a, b) => b[1] - a[1])
      .map(([k, v]) => k + '×' + v)
      .join(' ')}`,
  );
  if (verbose)
    console.log('Extreme values: ' + JSON.stringify(s.extreme) + '\nTime spent (ms): ' + JSON.stringify(s.cost));
  for (const [id, n] of Object.entries(s.again)) if (found.has(id)) found.get(id).times += n;
  if (errors.length && !found.has('console') && !found.has('exception')) {
    found.set('console', { times: errors.length, where: 'page', msg: errors[0] });
    console.log('Page errors: ' + errors.slice(0, 5).join(' | '));
  }
  const only2 = Object.entries(s.again).filter(([id]) => !found.has(id));
  if (only2.length) console.log('Only counted because of --skip: ' + only2.map(([id, n]) => `${id} ×${n}`).join(', '));
  console.log(
    found.size
      ? `\nDistinct problems found: ${found.size}\n` +
          [...found].map(([id, f]) => `  [${id}] ×${f.times}  ${f.where}  ${f.msg}`).join('\n')
      : '\nNo problems found',
  );
  await close();
  process.exit(found.size ? 1 : 0);
})().catch((e) => {
  console.error('monkey.cjs itself failed:', e);
  process.exit(2);
});
