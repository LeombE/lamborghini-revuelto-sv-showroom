// Everything on the car that can be operated: registers hit areas, prompt text and actions with interact. Parts that
// are not in the model are not registered.
// Hit boxes are computed from each part's own bounding box and then enlarged to at least DEG degrees as seen from the
// seat, without covering neighboring buttons, so a different car model needs no retuning.
import * as THREE from 'three';
import { AMBIENT_COLORS, CAR, DRIVE_MODES, EV_MODES } from '../config.js';

const DEG = 2.6;
const SIDES = [
  ['L', 1],
  ['R', -1],
];
const COLOR_NAME = {
  '#ff6a1a': 'orange',
  '#ff2d2d': 'red',
  '#39c2ff': 'blue',
  '#7c5cff': 'purple',
  '#6fe08a': 'green',
  '#ffffff': 'white',
};
const PARKED = 'The car stays in Park inside the showroom';
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const after = (list, v) => list[(list.indexOf(v) + 1) % list.length];

// The light strip is long and thin, so it is hard to aim at: a row of small boxes laid along it serves as the hit
// shape. size = their thickness in m.
function fatten(mesh, size) {
  const p = mesh.geometry.attributes.position;
  const cells = new Set();
  const one = new THREE.BoxGeometry(size * 1.15, size * 1.15, size * 1.15);
  const pos = [];
  const index = [];
  for (let i = 0; i < p.count; i++)
    cells.add([p.getX(i), p.getY(i), p.getZ(i)].map((v) => Math.round(v / size)).join());
  for (const c of cells) {
    const o = c.split(',').map((v) => v * size);
    const n = pos.length / 3;
    for (let i = 0; i < one.attributes.position.count; i++)
      pos.push(
        one.attributes.position.getX(i) + o[0],
        one.attributes.position.getY(i) + o[1],
        one.attributes.position.getZ(i) + o[2],
      );
    for (const k of one.index.array) index.push(k + n);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setIndex(index);
  const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial());
  m.name = 'hit_strip';
  m.visible = false;
  mesh.add(m);
  return m;
}

export function createControls(ctx) {
  const { state, interact, car, bus, input } = ctx;
  const node = car.node;
  const has = (n) => !!node(n);
  const toast = (text) => bus.emit('ui:toast', { text });
  const driver = () => state.get('seat') === 'L';
  const eye = (s) => new THREE.Vector3(...CAR.eye[s]);

  // ---------- Hit boxes ----------
  const keys = [...car.nodes.keys()].filter((n) => /^(btn_[A-Za-z]+|cover_start|knob_[a-z]+)$/.test(n));
  const at = new Map();
  for (const n of keys) {
    const b = car.bounds(n);
    const o = node(n);
    o.updateWorldMatrix(true, false);
    at.set(n, o.localToWorld(b ? b.getCenter(new THREE.Vector3()) : new THREE.Vector3()));
  }
  // name: the part; deg: minimum angular size as seen from the seat; seats: which seats it is seen from; pad: margin
  // added around the part; thick: maximum thickness along the press direction (local Y), because a thicker box would
  // block the buttons behind it
  const fit = (name, { deg = DEG, seats = 'LR', pad = 0.003, thick = 0.016 } = {}) => {
    const n = node(name);
    const b =
      car.bounds(name) ?? new THREE.Box3(new THREE.Vector3(-0.01, -0.005, -0.01), new THREE.Vector3(0.01, 0.005, 0.01));
    const size = b.getSize(new THREE.Vector3());
    const c = b.getCenter(new THREE.Vector3());
    n.updateWorldMatrix(true, false);
    const w = n.localToWorld(c.clone());
    const d = Math.max(...[...seats].map((s) => w.distanceTo(eye(s))));
    const want = 2 * d * Math.tan((deg * Math.PI) / 360);
    // Distance to the nearest neighbor; the enlarged box must not cross the midline
    let room = Infinity;
    for (const [k, p] of at)
      if (
        k !== name &&
        !(k === 'cover_start' && name === 'btn_start') &&
        !(k === 'btn_start' && name === 'cover_start')
      )
        room = Math.min(room, p.distanceTo(w) * 0.94);
    const s = ['x', 'y', 'z'].map((k) =>
      Math.max(size[k] + pad * 2, Math.min(want, room, k === 'y' ? thick : Infinity)),
    );
    return { parent: n, size: s, offset: c.toArray() };
  };
  // Pressing a physical button: emit the button event first (the part springs, the audio module plays a sound), then
  // run the action
  const key = (id, label, action, { hit = {}, ...opt } = {}) => {
    if (has(id))
      interact.register({
        id,
        box: fit(id, hit),
        label,
        action: (e) => {
          bus.emit('button', { id });
          action?.(e);
        },
        maxDist: 1.35,
        ...opt,
      });
  };

  // ---------- Doors ----------
  for (const [s, k] of SIDES) {
    const word = () => (state.get('door' + s) ? 'Close the door' : 'Open the door');
    const flip = () => state.toggle('door' + s);
    const name = 'door_' + s;
    // If the model has no separate doors, still place a hit box where the door would be; otherwise there is no way into
    // the car
    const b = has(name) ? car.bounds(name) : null;
    const size = b?.getSize(new THREE.Vector3());
    const c = b?.getCenter(new THREE.Vector3());
    const hinge = CAR.door.pivot[s];
    const ok = size && size.y > 0.3 && size.y < 1.3 && size.z > 0.6 && size.z < 2;
    interact.register({
      id: 'door_out_' + s,
      zone: 'outside',
      maxDist: 2.3,
      label: word,
      action: flip,
      box: {
        parent: node(name) ?? car.root,
        size: ok ? [Math.max(0.24, size.x * 0.7), size.y, size.z] : [0.28, 0.84, 1.34],
        offset: ok
          ? [c.x + 0.05 * k, c.y, c.z]
          : has(name)
            ? [0.03 * k, -0.02, -0.7]
            : [hinge[0] + 0.03 * k, hinge[1] - 0.02, hinge[2] - 0.7],
      },
    });
    // Inside the car: aim at the inner door pull. Once the door is up, the whole door card counts, so looking up is
    // enough to close it.
    const seated = () => state.get('seat') === s;
    const inner = 'handle_in_' + s;
    if (has(inner))
      interact.register({
        id: 'door_in_' + s,
        label: word,
        action: flip,
        enabled: seated,
        maxDist: 1.6,
        priority: 1,
        box: fit(inner, { deg: 6, seats: s, pad: 0.012, thick: 1 }),
      });
    else
      interact.register({
        id: 'door_in_' + s,
        label: word,
        action: flip,
        enabled: seated,
        maxDist: 1.6,
        box: {
          parent: node(name) ?? car.root,
          size: [0.12, 0.16, 0.34],
          offset: has(name) ? [-0.14 * k, 0, -0.55] : [0.74 * k, 0.6, 0.45],
        },
      });
    const card = node('doorcard_' + s) ?? node(name);
    if (card)
      interact.register({
        id: 'door_pull_' + s,
        label: word,
        action: flip,
        enabled: () => seated() && state.get('door' + s),
        maxDist: 1.7,
        priority: -1,
        box: { parent: card, size: [0.16, 0.5, 1.0], offset: [-0.13 * k, -0.06, -0.72] },
      });
  }

  // ---------- Engine start ----------
  key('cover_start', 'Lift the start button cover', () => state.set('startCover', true), {
    priority: 2,
    hit: { deg: 3.4 },
    enabled: () => !state.get('startCover'),
  });
  // When flipped up, the cover stands in front of the buttons behind it. Closing it is therefore registered separately
  // with a low priority, so that those buttons are picked first.
  if (has('cover_start'))
    interact.register({
      id: 'cover_close',
      box: fit('cover_start', { deg: 2 }),
      label: 'Close the start button cover',
      enabled: () => state.get('startCover'),
      priority: -1,
      maxDist: 1.35,
      action: () => {
        bus.emit('button', { id: 'cover_start' });
        state.set('startCover', false);
      },
    });
  key(
    'btn_start',
    () =>
      state.get('engine') === 'off'
        ? driver()
          ? 'Start the engine'
          : "Start the engine (from the driver's seat)"
        : 'Stop the engine',
    () => {
      if (state.get('engine') !== 'off') state.set('engine', 'off');
      else if (driver()) state.set('engine', 'starting');
      else toast("The engine only starts from the driver's seat, with a foot on the brake");
    },
    {
      priority: 1,
      hit: { deg: 3.2 },
      enabled: () => (state.get('startCover') || !has('cover_start')) && state.get('engine') !== 'starting',
    },
  );

  // ---------- Buttons ----------
  key(
    'btn_lights',
    () =>
      ({ off: 'Turn on daytime running lights', drl: 'Turn on low beams', low: 'Turn off all lights' })[
        state.get('headlights')
      ],
    () => state.set('headlights', after(['off', 'drl', 'low'], state.get('headlights'))),
    { priority: 2, hit: { seats: 'L', deg: 3 }, enabled: driver },
  );
  key(
    'btn_hazard',
    () => (state.get('hazard') ? 'Turn off hazard lights' : 'Turn on hazard lights'),
    () => state.toggle('hazard'),
  );
  key(
    'btn_wing',
    () => (state.get('wing') ? 'Lower the wing' : 'Raise the wing'),
    () => state.toggle('wing'),
  );
  // Ambient lighting: the button switches it on and off, and aiming at the light strip itself changes the color. If the
  // model has no strip, the button cycles through "next color ... off ... on".
  const strips = [];
  car.root.traverse((o) => {
    if (o.isMesh && o.material?.name === 'M_ambient') strips.push(o);
  });
  const nextColor = () => after(AMBIENT_COLORS, state.get('ambientColor'));
  const colorWord = () => `Change ambient light to ${COLOR_NAME[nextColor()] ?? 'the next color'}`;
  const on = () => state.get('ambient');
  if (strips.length)
    key(
      'btn_ambient',
      () => (on() ? 'Turn off ambient light' : 'Turn on ambient light'),
      () => state.toggle('ambient'),
    );
  else
    key(
      'btn_ambient',
      () =>
        !on() ? 'Turn on ambient light' : nextColor() === AMBIENT_COLORS[0] ? 'Turn off ambient light' : colorWord(),
      () => {
        if (!on()) state.set('ambient', true);
        else {
          if (nextColor() === AMBIENT_COLORS[0]) state.set('ambient', false);
          state.set('ambientColor', nextColor());
        }
      },
    );
  strips.forEach((o, i) =>
    interact.register({
      id: 'ambient_color_' + i,
      object: fatten(o, 0.035),
      label: colorWord,
      enabled: on,
      maxDist: 1.2,
      priority: -2,
      action: () => state.set('ambientColor', nextColor()),
    }),
  );
  // Reading light: registered only if the headliner has a lamp
  const lamp = car.lights?.readingLamp;
  if (lamp)
    interact.register({
      id: 'reading',
      box: { parent: car.root, size: lamp.size, offset: lamp.at },
      label: () => (car.lights.reading ? 'Turn off reading light' : 'Turn on reading light'),
      maxDist: 1.2,
      action: () => {
        bus.emit('button', { id: 'reading' });
        car.lights.setReading(!car.lights.reading);
      },
    });
  for (const [id, label] of [
    ['btn_P', 'Press P for Park'],
    ['btn_R', 'Press R for Reverse'],
    ['btn_M', 'Press M for manual shifting'],
  ])
    key(id, label, () => toast(PARKED));

  // ---------- On the steering wheel ----------
  const name = (list, id) => list.find((m) => m.id === id)?.label ?? id;
  const ids = DRIVE_MODES.map((m) => m.id);
  const evs = EV_MODES.map((m) => m.id);
  key(
    'knob_drive',
    () => `Switch to ${name(DRIVE_MODES, after(ids, state.get('driveMode')))} mode`,
    () => state.set('driveMode', after(ids, state.get('driveMode'))),
    { priority: 2, enabled: driver, hit: { seats: 'L', thick: 0.03 } },
  );
  key(
    'knob_ev',
    () => `Set the hybrid system to ${name(EV_MODES, after(evs, state.get('evMode')))}`,
    () => state.set('evMode', after(evs, state.get('evMode'))),
    { priority: 2, enabled: driver, hit: { seats: 'L', thick: 0.03 } },
  );
  // Long, thin shape: hit-test the mesh itself; a bounding box would block the light panel behind
  for (const [s, word] of [
    ['L', 'Pull the left paddle to shift down'],
    ['R', 'Pull the right paddle to shift up'],
  ])
    if (has('paddle_' + s))
      interact.register({
        id: 'paddle_' + s,
        object: node('paddle_' + s),
        label: word,
        enabled: driver,
        maxDist: 1,
        action: () => {
          bus.emit('button', { id: 'paddle_' + s });
          toast(PARKED);
        },
      });

  // The steering wheel's hit area is a ring plus the hub in the middle; through the gaps you can still point at the
  // driver display and the buttons behind
  let held = false;
  let returning = false;
  let grip = [0, 1];
  const wheel = node('steering_wheel');
  const letGo = () => {
    if (held) {
      held = false;
      returning = true;
    }
  };
  if (wheel) {
    const size = car.bounds('steering_wheel')?.getSize(new THREE.Vector3());
    const R = size ? clamp(Math.max(size.x, size.z) / 2 - 0.016, 0.12, 0.24) : CAR.steering.radius;
    const hit = new THREE.Group();
    const mat = new THREE.MeshBasicMaterial();
    const ring = new THREE.Mesh(new THREE.TorusGeometry(R, 0.024, 6, 28), mat);
    const hub = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.075, 0.05, 16), mat);
    ring.rotation.x = Math.PI / 2;
    hit.name = 'hit_steering';
    hit.visible = false;
    hit.add(ring, hub);
    wheel.add(hit);
    // The driver's right is -X
    const ray = new THREE.Raycaster();
    const plane = new THREE.Plane();
    const p = new THREE.Vector3();
    const nrm = new THREE.Vector3();
    const up = new THREE.Vector3();
    const right = new THREE.Vector3(-1, 0, 0);
    const c = new THREE.Vector3();
    interact.register({
      id: 'steering',
      object: hit,
      label: 'Drag to turn the steering wheel',
      enabled: driver,
      maxDist: 1.2,
      action: () => toast('Hold the left mouse button and drag sideways to steer'),
      drag: {
        // The wheel turns along the tangent at the grab point: dragging the top edge left turns left, and so does
        // dragging the left side down
        start() {
          held = true;
          returning = false;
          wheel.getWorldPosition(c);
          nrm.copy(car.column);
          plane.setFromNormalAndCoplanarPoint(nrm, c);
          up.crossVectors(nrm, right).normalize();
          if (up.y < 0) up.negate();
          ray.setFromCamera(interact.aim, ctx.camera);
          grip = [0, 1];
          if (ray.ray.intersectPlane(plane, p)) {
            p.sub(c);
            const x = p.dot(right);
            const y = p.dot(up);
            const l = Math.hypot(x, y);
            if (l > R * 0.5) grip = [x / l, y / l];
          }
        },
        move(dx, dy) {
          if (!held || (!dx && !dy)) return;
          const along = grip[1] * dx + grip[0] * dy;
          state.set('steer', clamp(state.get('steer') - along * 0.0028, -1, 1));
        },
        end: letGo,
      },
    });
  }

  // ---------- Screens ----------
  for (const s of ['driver', 'center', 'passenger']) {
    // The center touchscreen also works without starting the engine
    const o = node('screen_' + s);
    const live = () => state.get('engine') === 'on' || ctx.screens.touchable(s);
    if (!o) continue;
    interact.register({
      id: 'screen_' + s,
      object: o,
      enabled: () => state.get('engine') !== 'starting',
      maxDist: 1.35,
      label: ({ uv }) => (live() ? ctx.screens.hint(s, uv?.x, uv?.y) : 'Start the engine to wake the screen'),
      action: ({ uv }) => {
        if (!live())
          toast(
            driver()
              ? 'Lift the red cover first, then press the start button'
              : "Start the engine from the driver's seat to wake this screen",
          );
        else if (uv) ctx.screens.tap(s, uv.x, uv.y);
      },
    });
  }

  return {
    update(dt) {
      const seated = state.get('mode') === 'seated';
      const drive = seated && driver();
      state.set('throttle', drive && state.get('engine') === 'on' && input.down('Space') ? 1 : 0);
      // B also lights the brake lights from outside the car, so you can walk to the rear and look
      car.brake = input.down('KeyB') && state.get('mode') !== 'intro' ? 1 : 0;
      if (held && !drive) letGo();
      // Returns slowly to center when released
      if (returning) {
        const v = state.get('steer');
        const n = Math.abs(v) - (1.25 * Math.abs(v) + 0.12) * dt;
        if (n <= 0) {
          returning = false;
          state.set('steer', 0);
        } else state.set('steer', Math.sign(v) * n);
      }
    },
  };
}
