// The car's "skeleton": loads the five GLBs, finds the movable parts by node name and animates them from the state.
// Rule: every animation moves a little closer to its target each frame instead of running a one-shot tween. Reversing
// midway, rapid clicking or jumping between states therefore never leaves a part stuck halfway.
// The matrices of static nodes are frozen (matrixAutoUpdate = false). A module that wants to move a node on the car has
// to set it back to true first.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { readBinary } from '../core/asset.js';
import { meshoptDecoder } from './meshopt.js'; // Release GLBs are compressed, development GLBs are not; both load
import { CAR } from '../config.js';
import { buildBlockout } from './blockout.js';
import { createLights } from './lights.js';

const PARTS = ['exterior', 'wheels', 'details', 'dash', 'cabin'];
// Used to estimate progress when the server does not report file sizes
const GUESS = { exterior: 12e6, wheels: 8e6, details: 6e6, dash: 8e6, cabin: 8e6 };
const SIDES = [
  ['L', 1],
  ['R', -1],
];
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const smooth = (a, b, x) => {
  const t = clamp((x - a) / (b - a));
  return t * t * (3 - 2 * t);
};
const pause = () => new Promise((r) => setTimeout(r));
// Steering column axis, pointing at the driver
const TILT = (CAR.steering.tiltDeg * Math.PI) / 180;
const COLUMN = new THREE.Vector3(0, Math.sin(TILT), -Math.cos(TILT));

// Parts named in the contract: kept as they are when meshes are merged. If several GLBs contain the same name, the one
// listed in OWNER wins.
const KEEP = new RegExp(
  `^(${[
    'door_[LR]',
    'doorcard_[LR]',
    'handle_(in_)?[LR]',
    '(hub|wheel|caliper)_[FR][LR]',
    'wing',
    'mirror_([LR]|int)',
    'exhaust',
    'engine',
    'steering_wheel',
    'knob_[a-z]+',
    'paddle_[LR]',
    'screen_[a-z]+',
    'btn_[A-Za-z]+',
    'cover_[a-z]+',
    'pedal_[a-z]+',
    'seat_[LR]',
    'headliner',
    'carpet',
    'visor_[LR]',
    'lamp_read(_[LR])?',
  ].join('|')})$`,
);
const OWNER = [
  [/^(door|handle)_[LR]$/, 'exterior'],
  [/^(hub|wheel|caliper)_/, 'wheels'],
  [/^(wing|mirror_[LR]|exhaust|engine)$/, 'details'],
  [/^(steering_wheel|screen_|btn_|cover_|knob_|paddle_|pedal_)/, 'dash'],
  [/^(seat_|doorcard_|handle_in_|mirror_int|headliner|carpet|visor_|read)/, 'cabin'],
];
// Transparent and emissive materials cast no shadow
const NO_SHADOW = /^M_(glass|glass_tint|lens|light_\w+|screen_\w+|ambient|btn_lit|mirror)$/;

// ---------- Loading ----------

// Downloads all five files in parallel and reports progress from the real byte counts. If one is missing or broken,
// only that part is replaced with blockout boxes.
async function loadParts(ctx, onProgress) {
  // A custom car model may bring its own textures: read them through <img>, not fetch(blob:), which some sites block
  const loader = new GLTFLoader().setMeshoptDecoder(await meshoptDecoder()).register((p) => {
    p.textureLoader = new THREE.TextureLoader(p.options.manager);
    return { name: 'img_textures' };
  });
  const size = {};
  const got = {};
  const done = {};
  const loaded = {};
  const groups = {};
  let shown = 0;
  const report = () => {
    let a = 0;
    let b = 0;
    let n = 0;
    for (const p of PARTS) {
      const s = size[p] ?? GUESS[p];
      a += Math.min(got[p] ?? 0, s);
      b += s;
      n += done[p] ? 1 : 0;
    }
    const v = 0.88 * (b ? a / b : 1) + 0.12 * (n / PARTS.length);
    if (v > shown) onProgress((shown = v));
  };
  const download = async (part) =>
    (
      await readBinary(`assets/${part}.glb`, (n, total) => {
        got[part] = n;
        if (total) size[part] = total;
        report();
      })
    ).buffer;
  const load = async (part) => {
    try {
      if (ctx.params.get('car') === 'blockout') {
        groups[part] = buildBlockout(part);
        return;
      }
      const buf = await download(part);
      const g = (await loader.parseAsync(buf, 'assets/')).scene;
      let mesh = false;
      g.traverse((o) => {
        mesh ||= o.isMesh;
      });
      if (!mesh) throw new Error('no mesh in the file');
      groups[part] = g;
      loaded[part] = true;
    } catch (e) {
      console.warn(`[car] ${part}.glb replaced by placeholder blocks: ${e?.message ?? e}`);
      groups[part] = buildBlockout(part);
      if (!got[part]) size[part] = 0;
    } finally {
      done[part] = true;
      report();
    }
    await pause();
  };
  await Promise.all(PARTS.map(load));
  return { groups, loaded };
}

// ---------- Find parts, merge, freeze ----------

// Name → node. For duplicate names, take the GLB that owns the name in the contract. A node with Blender's automatic
// suffix (door_L.001) stands in when the exact name is absent.
function indexNodes(groups) {
  const all = new Map();
  const nodes = new Map();
  const put = (n, part, node) => {
    if (!all.has(n)) all.set(n, []);
    all.get(n).push({ part, node });
  };
  for (const part of PARTS)
    groups[part].traverse((o) => {
      if (o.name) put(o.name, part, o);
    });
  const pick = (name, list) => {
    const own = OWNER.find(([re]) => re.test(name))?.[1];
    return (list.find((x) => x.part === own) ?? list[0]).node;
  };
  for (const [name, list] of all) nodes.set(name, pick(name, list));
  for (const [name, list] of all) {
    const base = name.replace(/[._]?\d{1,3}$/, '');
    if (base !== name && KEEP.test(base) && !nodes.has(base)) nodes.set(base, pick(base, list));
  }
  return nodes;
}

// Merges static meshes that share a part and a material into one, which saves draw calls. Missing attributes get
// default values; meshes with a mirrored scale get their winding flipped.
function mergeInto(anchor, list) {
  const inv = new THREE.Matrix4().copy(anchor.matrixWorld).invert();
  const mat = new THREE.Matrix4();
  const nm = new THREE.Matrix3();
  const v = new THREE.Vector3();
  const first = list[0];
  const names = { position: 3, normal: 3, uv: 2 };
  for (const m of list) {
    if (m.geometry.attributes.uv1) names.uv1 = 2;
    if (m.geometry.attributes.color && first.material.vertexColors) names.color = 3;
    if (!m.geometry.attributes.normal) m.geometry.computeVertexNormals();
  }
  let nv = 0;
  let ni = 0;
  for (const m of list) {
    nv += m.geometry.attributes.position.count;
    ni += m.geometry.index?.count ?? m.geometry.attributes.position.count;
  }
  const out = {};
  for (const [n, k] of Object.entries(names)) out[n] = new Float32Array(nv * k).fill(n === 'color' ? 1 : 0);
  const index = nv > 65535 ? new Uint32Array(ni) : new Uint16Array(ni);
  let vo = 0;
  let io = 0;
  for (const m of list) {
    const g = m.geometry;
    const count = g.attributes.position.count;
    mat.multiplyMatrices(inv, m.matrixWorld);
    nm.getNormalMatrix(mat);
    for (const [n, k] of Object.entries(names)) {
      const a = g.attributes[n];
      const o = out[n];
      if (!a) continue;
      for (let i = 0, p = vo * k; i < count; i++, p += k) {
        if (k === 2) {
          o[p] = a.getX(i);
          o[p + 1] = a.getY(i);
          continue;
        }
        v.fromBufferAttribute(a, i);
        if (n === 'position') v.applyMatrix4(mat);
        else if (n === 'normal') v.applyMatrix3(nm).normalize();
        o[p] = v.x;
        o[p + 1] = v.y;
        o[p + 2] = v.z;
      }
    }
    const src = g.index;
    const c = src?.count ?? count;
    const flip = mat.determinant() < 0;
    for (let i = 0; i < c; i += 3) {
      const a = src ? src.getX(i) : i;
      const b = src ? src.getX(i + 1) : i + 1;
      const d = src ? src.getX(i + 2) : i + 2;
      index[io++] = vo + a;
      index[io++] = vo + (flip ? d : b);
      index[io++] = vo + (flip ? b : d);
    }
    vo += count;
  }
  const g = new THREE.BufferGeometry();
  for (const [n, k] of Object.entries(names)) g.setAttribute(n, new THREE.BufferAttribute(out[n], k));
  g.setIndex(new THREE.BufferAttribute(index, 1));
  g.computeBoundingSphere();
  const m = new THREE.Mesh(g, first.material);
  m.name = `${anchor.name || 'part'}_${first.material.name || 'mat'}`;
  m.castShadow = first.castShadow;
  m.receiveShadow = first.receiveShadow;
  m.renderOrder = first.renderOrder;
  m.layers.mask = first.layers.mask;
  for (const o of list) {
    while (o.children.length) o.parent.attach(o.children[0]);
    o.removeFromParent();
  }
  anchor.add(m);
  return m;
}
function optimize(root, groups, nodes) {
  root.updateMatrixWorld(true);
  const kept = new Set([...nodes].filter(([n]) => KEEP.test(n)).map(([, o]) => o));
  let before = 0;
  let after = 0;
  for (const part of PARTS) {
    const buckets = new Map();
    const walk = (o, anchor) => {
      if (kept.has(o) || KEEP.test(o.name)) anchor = o;
      else if (o.isMesh) {
        const m = o.material;
        const ok =
          !Array.isArray(m) &&
          !m.transparent &&
          !(m.transmission > 0) &&
          !o.isSkinnedMesh &&
          !o.isInstancedMesh &&
          !Object.keys(o.geometry.morphAttributes).length &&
          !o.customDepthMaterial &&
          !Object.hasOwn(o, 'onBeforeRender');
        if (ok) {
          const k = [anchor.uuid, m.uuid, o.castShadow, o.receiveShadow, o.renderOrder, o.layers.mask].join();
          if (!buckets.has(k)) buckets.set(k, { anchor, list: [] });
          buckets.get(k).list.push(o);
        }
      }
      if (o.isMesh) before++;
      for (const c of o.children) walk(c, anchor);
    };
    walk(groups[part], groups[part]);
    for (const { anchor, list } of buckets.values())
      if (list.length > 1) {
        const m = mergeInto(anchor, list);
        for (const [n, o] of nodes) if (list.includes(o)) nodes.set(n, m);
      }
  }
  root.traverse((o) => {
    if (o.isMesh) after++;
    o.updateMatrix();
    o.matrixAutoUpdate = false;
  });
  root.updateMatrixWorld(true);
  return { before, after };
}

// A part's own bounding box, in its own local coordinates. Named parts attached below it are not included; returns null
// when there is no mesh.
function boundsOf(n) {
  const box = new THREE.Box3();
  const inv = n.matrixWorld.clone().invert();
  const m = new THREE.Matrix4();
  const walk = (o) => {
    if (o !== n && KEEP.test(o.name)) return;
    if (o.isMesh && !o.name.startsWith('hit_')) {
      if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
      box.union(o.geometry.boundingBox.clone().applyMatrix4(m.multiplyMatrices(inv, o.matrixWorld)));
    }
    o.children.forEach(walk);
  };
  walk(n);
  return box.isEmpty() ? null : box;
}

// ---------- Motion ----------

// Spring: f = frequency (Hz), z = damping (closer to 1 = less overshoot, must stay below 1). Uses the analytic
// solution, so the result is the same at
// any frame rate.
class Spring {
  constructor(x, f, z) {
    this.x = this.target = x;
    this.v = 0;
    this.w = f * Math.PI * 2;
    this.z = z;
  }
  step(dt) {
    const d = this.x - this.target;
    if (Math.abs(d) < 1e-5 && Math.abs(this.v) < 1e-4) {
      const m = d !== 0;
      this.x = this.target;
      this.v = 0;
      return m;
    }
    const { w, z } = this;
    const k = w * Math.sqrt(1 - z * z);
    const e = Math.exp(-z * w * dt);
    const c = Math.cos(k * dt);
    const s = Math.sin(k * dt);
    const b = (this.v + z * w * d) / k;
    this.x = this.target + e * (d * c + b * s);
    this.v = e * ((b * k - z * w * d) * c - (d * k + z * w * b) * s);
    return true;
  }
}
// Motor-driven parts: constant speed, accelerating at the start and decelerating at the end
class Motor {
  constructor(x, speed, acc) {
    this.x = this.target = x;
    this.v = 0;
    this.speed = speed;
    this.acc = acc;
  }
  step(dt) {
    const d = this.target - this.x;
    if (Math.abs(d) < 1e-5 && Math.abs(this.v) < 2e-3) {
      const m = d !== 0;
      this.x = this.target;
      this.v = 0;
      return m;
    }
    const want = Math.sign(d) * Math.min(this.speed, Math.sqrt(2 * this.acc * Math.abs(d)));
    const a = this.acc * 1.6 * dt;
    this.v += clamp(want - this.v, -a, a);
    const n = this.x + this.v * dt;
    if ((this.target - n) * d <= 0 && Math.abs(this.v) < this.speed * 0.5) {
      this.x = this.target;
      this.v = 0;
    } else this.x = n;
    return true;
  }
}

// Scissor door. Opening: lifted by hand with help from the gas strut; heavy at first, fast in the middle, then slowed
// by the strut near the top with a slight bounce. Closing: falls under its own weight, is caught by an air cushion just
// before the frame, and is pulled shut by the latch at the very end.
const DOOR = {
  push: 5.2,
  drag: 3,
  w: 7,
  z: 0.74,
  from: 0.55,
  to: 0.8,
  fall: 1.18,
  cushion: 0.5,
  snap: 1.2,
  acc: 4.4,
  unlatch: 0.12,
};
class Door {
  constructor() {
    this.x = 0;
    this.v = 0;
    this.open = false;
    this.wait = 0;
    this.busy = false;
  }
  // From fully closed, wait for the handle to pop out before moving
  set(open) {
    this.wait = open && this.x === 0 ? DOOR.unlatch : 0;
    this.open = open;
    this.busy = true;
  }
  step(dt) {
    // Returns true at the moment the door reaches its end position
    let arrived = false;
    if (!this.busy && this.x === (this.open ? 1 : 0)) return false;
    if (this.wait > 0) {
      this.wait -= dt;
      if (this.wait > 0) return false;
      dt = -this.wait;
      this.wait = 0;
    }
    for (const n = Math.max(1, Math.ceil(dt * 240)), h = dt / n, i = { v: 0 }; i.v < n; i.v++) {
      if (this.open) {
        const near = smooth(DOOR.from, DOOR.to, this.x);
        const up = DOOR.push * (0.3 + 0.7 * smooth(0, 0.3, this.x)) - DOOR.drag * this.v;
        const strut = DOOR.w ** 2 * (1 - this.x) - 2 * DOOR.z * DOOR.w * this.v;
        this.v += (up * (1 - near) + strut * near) * h;
        this.x += this.v * h;
        if (this.x < 0) {
          this.x = 0;
          this.v = Math.max(0, this.v);
        }
        /* Reopened when almost closed: never sinks into the body */ if (this.busy && this.x >= 0.999) {
          this.busy = false;
          arrived = true;
        }
      } else {
        const want = -(
          DOOR.fall * (0.26 + 0.74 * smooth(1, 0.6, this.x)) * (1 - DOOR.cushion * smooth(0.4, 0.12, this.x)) +
          DOOR.snap * smooth(0.075, 0, this.x)
        );
        const a = this.x < 0.08 ? 30 : DOOR.acc;
        this.v += clamp((want - this.v) * 20, -a, 14) * h;
        this.x += this.v * h;
        if (this.x <= 0) {
          this.x = 0;
          this.v = 0;
          this.wait = 0;
          if (this.busy) {
            this.busy = false;
            arrived = true;
          }
          break;
        }
      }
    }
    if (this.open && !this.busy && Math.abs(this.x - 1) < 2e-4 && Math.abs(this.v) < 2e-3) {
      this.x = 1;
      this.v = 0;
    }
    return arrived;
  }
}

// Engine: rpm is integrated, so it has inertia; fuel is cut at 9400 rpm, and off the throttle friction brings it down
const ENGINE = { idle: 950, flare: 2800, limit: 9400, check: 1.25, start: 1.8 };
class Engine {
  constructor() {
    this.rpm = 0;
    this.gas = 0;
    this.t = 0;
    this.run = 0;
    this.cut = 0;
    this.flare = false;
    this.kick = 0;
    this.vibe = 0;
    this.phase = 0;
  }
  // Driver display self-test starts
  crank() {
    this.t = 0;
  }
  fire() {
    this.run = 0;
    this.flare = true;
    this.kick = 1;
  }
  stop() {
    if (this.rpm > 300) this.kick = Math.max(this.kick, 0.45);
    this.flare = false;
    this.cut = 0;
  }
  step(dt, state, throttle) {
    this.gas += (throttle - this.gas) * (1 - Math.exp(-dt / (throttle > this.gas ? 0.07 : 0.05)));
    this.t += dt;
    this.kick *= Math.exp(-dt / 0.3);
    if (state === 'on') this.run += dt;
    for (let n = Math.max(1, Math.ceil(dt * 240)), h = dt / n; n > 0; n--) {
      if (state === 'off') {
        this.rpm -= (700 + 1.3 * this.rpm) * h;
        if (this.rpm < 40) this.rpm = 0;
        continue;
      }
      // After the self-test, the starter motor turns the engine over
      if (state === 'starting') {
        const want = this.t > ENGINE.check ? 250 : 0;
        this.rpm += (want - this.rpm) * Math.min(1, h * 14);
        continue;
      }
      // Rev flare on ignition
      if (this.flare) {
        this.rpm += 13500 * h;
        if (this.rpm >= ENGINE.flare) this.flare = false;
        continue;
      }
      if (this.cut > 0) this.cut -= h;
      else if (this.rpm >= ENGINE.limit && this.gas > 0.4) this.cut = 0.05;
      const r = this.rpm;
      const idle = ENGINE.idle + 240 * Math.exp(-this.run / 2.2);
      const torque =
        this.cut > 0 ? 0 : this.gas * (16500 + 4000 * smooth(1500, 5000, r) - 7500 * smooth(7400, 9600, r));
      // Idle valve: catches the rpm just before it falls to idle
      const drag = (1900 + 0.55 * r) * (this.cut > 0 ? 1.15 : 1);
      const hold = r < idle * 1.5 ? clamp((idle - r) * 9 + drag * smooth(idle * 1.5, idle * 1.02, r), 0, 9000) : 0;
      this.rpm = Math.max(0, r + (torque - drag + hold) * h);
    }
    const r = this.rpm / ENGINE.limit;
    const idleShake = state === 'on' ? 0.09 : this.rpm > 0 ? 0.16 * smooth(0, 200, this.rpm) : 0;
    this.vibe = clamp(
      idleShake + 0.52 * r ** 1.6 + this.gas * 0.08 * (r > 0.12 ? 1 : 0) + (this.cut > 0 ? 0.28 : 0) + this.kick * 0.9,
    );
  }
  // The rpm that other modules see: a slight wobble is added at idle, which shrinks as the throttle opens
  shown(t) {
    if (this.rpm < 5) return 0;
    const k = smooth(400, 900, this.rpm) * (1 - 0.6 * this.gas);
    return Math.max(0, this.rpm + k * (Math.sin(t * 1.9) * 9 + Math.sin(t * 5.3 + 1) * 6 + Math.sin(t * 13.7 + 2) * 4));
  }
}

// ---------- Assembly ----------

export async function createCar(ctx, onProgress = () => {}) {
  const { state, bus } = ctx;
  const root = new THREE.Group();
  root.name = 'car';
  root.matrixAutoUpdate = false;
  ctx.scene.add(root);
  const { groups, loaded } = await loadParts(ctx, onProgress);
  for (const p of PARTS) {
    groups[p].name = 'part_' + p;
    root.add(groups[p]);
  }
  const nodes = indexNodes(groups);
  const node = (n) => nodes.get(n) ?? null;
  root.updateMatrixWorld(true);
  // Attach the door card to the door so that both lift together (attach keeps its current position)
  // The side mirrors are mounted on the doors and lift with them
  for (const [s] of SIDES) {
    const d = node('door_' + s);
    for (const c of [node('doorcard_' + s), node('mirror_' + s)]) if (d && c) d.attach(c);
  }
  ctx.materials.apply(root);
  root.traverse((o) => {
    if (!o.isMesh) return;
    const m = [].concat(o.material);
    o.receiveShadow = true;
    if (!o.geometry.boundingSphere) o.geometry.computeBoundingSphere();
    o.castShadow = o.geometry.boundingSphere.radius > 0.012 && !m.every((x) => NO_SHADOW.test(x.name) || x.transparent);
  });
  const draws = optimize(root, groups, nodes);
  await pause();

  // Movable parts. Nodes that do not exist are skipped.
  let dirty = false;
  const movers = [];
  const touch = (n) => {
    n.updateMatrix();
    dirty = true;
  };
  const add = (name, make) => {
    const n = node(name);
    if (n) {
      const m = make(n, n.position.clone(), n.quaternion.clone());
      if (m) movers.push(m);
    }
  };
  const q = new THREE.Quaternion();
  const X = new THREE.Vector3(1, 0, 0);
  const Y = new THREE.Vector3(0, 1, 0);
  // Which way to turn about local X so that the part's center moves toward dir (the cover flips up, the pedals go
  // forward). prefer is the direction given in the contract, used when the geometry is inconclusive.
  const turnSign = (n, dir, prefer) => {
    const c = boundsOf(n)?.getCenter(new THREE.Vector3());
    if (!c) return prefer;
    const go = (k) =>
      c
        .clone()
        .applyAxisAngle(X, 0.3 * k)
        .sub(c)
        .applyQuaternion(n.getWorldQuaternion(new THREE.Quaternion()))
        .dot(dir);
    const a = go(1);
    const b = go(-1);
    return Math.abs(a - b) < 1e-4 ? prefer : a > b ? 1 : -1;
  };
  // Direction in car space → direction in the space of this part's parent
  const local = (n, dir) =>
    dir.clone().applyQuaternion(n.parent.getWorldQuaternion(new THREE.Quaternion()).invert()).normalize();
  const presses = new Map();
  const engine = new Engine();
  const doors = { L: new Door(), R: new Door() };
  const steer = new Spring(0, 3.2, 0.9);
  const wing = new Motor(0, 0.085, 0.28);
  const cover = new Spring(0, 2.6, 0.62);
  const gas = new Spring(0, 6, 0.95);
  const brakePedal = new Spring(0, 5, 0.95);
  let brakeHold = 0;

  // Press and spring back: buttons travel 1.5 mm along their own -Y, paddles move toward the driver, door handles pop
  // outward (or inward)
  const pushable = (name, dir, dist, { f = 13, z = 0.62, hold = 0.075 } = {}) =>
    add(name, (n, p) => {
      const s = new Spring(0, f, z);
      const d = dir(n);
      let left = 0;
      presses.set(name, () => {
        left = hold;
        s.target = 1;
      });
      return (dt) => {
        if (left > 0 && (left -= dt) <= 0) s.target = 0;
        if (s.step(dt)) {
          n.position.copy(p).addScaledVector(d, s.x * dist);
          touch(n);
        }
      };
    });
  for (const name of [...nodes.keys()].filter((n) => /^btn_[A-Za-z]+$/.test(n)))
    pushable(name, (n) => Y.clone().negate().applyQuaternion(n.quaternion), 0.0015);
  for (const [s, k] of SIDES) {
    pushable('paddle_' + s, (n) => local(n, COLUMN), 0.007, { f: 9, z: 0.7, hold: 0.11 });
    pushable('handle_' + s, (n) => local(n, new THREE.Vector3(k, 0, 0)), 0.016, { f: 6, z: 0.6, hold: 0.22 });
    pushable('handle_in_' + s, (n) => local(n, new THREE.Vector3(-k, 0, 0)), 0.014, { f: 6, z: 0.6, hold: 0.22 });
    add('door_' + s, (n, p, rest) => {
      // The hinge axis is slanted: the door swings outward as it lifts
      const {
        axis: [ax, ay, az],
        angle,
      } = CAR.door;
      const axis = new THREE.Vector3(ax, ay * k, az * k).normalize();
      let last = 0;
      return () => {
        const x = doors[s].x;
        if (x !== last) {
          last = x;
          n.quaternion.setFromAxisAngle(axis, angle * x).multiply(rest);
          touch(n);
        }
      };
    });
  }
  // By contract local Y is the column axis, pointing at the driver; if not, use the measured axis
  add('steering_wheel', (n, p, rest) => {
    const column = COLUMN.clone().applyQuaternion(n.getWorldQuaternion(new THREE.Quaternion()).invert()).normalize();
    const axis = Math.abs(column.y) > 0.9 ? new THREE.Vector3(0, Math.sign(column.y), 0) : column;
    return () => {
      if (steer.moved) {
        n.quaternion.copy(rest).multiply(q.setFromAxisAngle(axis, steer.x * CAR.steering.maxTurn));
        touch(n);
      }
    };
  });
  // The inner wheel turns a little more
  for (const [s, k] of SIDES)
    add('hub_F' + s, (n, p, rest) => () => {
      if (steer.moved) {
        n.quaternion.setFromAxisAngle(Y, steer.x * CAR.steerMax * (steer.x * k > 0 ? 1 : 0.88)).multiply(rest);
        touch(n);
      }
    });
  add('wing', (n, p) => (dt) => {
    if (wing.step(dt)) {
      n.position.copy(p).y += wing.x;
      touch(n);
      api.moving = true;
    }
  });
  add('cover_start', (n, p, rest) => {
    const k = turnSign(n, Y, -1);
    return (dt) => {
      // Hard stops at both ends: it knocks and rebounds slightly
      if (!cover.step(dt)) return;
      if (cover.x < 0) {
        cover.x = 0;
        cover.v *= -0.28;
      }
      if (cover.x > 1) {
        cover.x = 1;
        cover.v *= -0.3;
      }
      n.quaternion.copy(rest).multiply(q.setFromAxisAngle(X, 1.9 * k * cover.x));
      touch(n);
    };
  });
  const pedal = (name, s, angle, want) =>
    add(name, (n, p, rest) => {
      const k = turnSign(n, new THREE.Vector3(0, 0, 1), 1);
      return (dt) => {
        s.target = want();
        if (s.step(dt)) {
          n.quaternion.copy(rest).multiply(q.setFromAxisAngle(X, angle * k * s.x));
          touch(n);
        }
      };
    });
  pedal('pedal_gas', gas, 0.24, () => state.get('throttle'));
  pedal('pedal_brake', brakePedal, 0.15, () => (brakeHold > 0 || (api.brake && state.get('seat') === 'L') ? 1 : 0));
  // Knobs: one notch per mode change. A stiff spring with little damping gives a "click" feel when they stop.
  const knob = (name, key, ids, stepDeg) =>
    add(name, (n, p, rest) => {
      const s = new Spring(0, 7.5, 0.42);
      const axis = knobAxis(n);
      state.on(key, ({ value, old }) => {
        let d = ids.indexOf(value) - ids.indexOf(old);
        const m = ids.length;
        if (d > m / 2) d -= m;
        if (d < -m / 2 || d === -(m - 1)) d += m;
        s.target -= (d * stepDeg * Math.PI) / 180;
      });
      return (dt) => {
        if (s.step(dt)) {
          n.quaternion.copy(rest).multiply(q.setFromAxisAngle(axis, s.x));
          touch(n);
        }
      };
    });
  knob('knob_drive', 'driveMode', ['citta', 'strada', 'sport', 'corsa'], 40);
  knob('knob_ev', 'evMode', ['recharge', 'hybrid', 'performance'], 40);
  // With the engine running, the engine block and the exhaust shake slightly
  for (const [name, amp] of [
    ['engine', 0.0011],
    ['exhaust', 0.0009],
  ])
    add(name, (n, p) => {
      let on = false;
      return (dt, t) => {
        const k = engine.rpm > 0 ? Math.min(engine.vibe, 0.6) * amp : 0;
        if (!k && !on) return;
        on = k > 0;
        n.position.set(
          p.x + Math.sin(t * 81) * k,
          p.y + Math.sin(t * 67 + 1) * k,
          p.z + Math.sin(t * 73 + 2) * k * 0.5,
        );
        touch(n);
      };
    });

  const api = {
    root,
    nodes,
    node,
    loaded,
    parts: groups,
    draws,
    column: COLUMN,
    // Parts that did not load and are shown as blockout boxes
    missing: ctx.params.get('car') === 'blockout' ? [] : PARTS.filter((p) => !loaded[p]),
    rpm: 0, // Engine rpm, read by the audio and the driver display
    vibe: 0, // 0..1 body vibration, read by the camera
    blink: 0, // 0..1 current turn signal brightness; the display arrows and the ticking sound can sync to it
    brake: 0, // 1 = brake pedal held down (written by controls.js)
    braking: false, // Whether the brake lights are lit now (including the automatic press at engine start and stop)
    moving: false, // Car outline changes this frame (doors, wing, front wheels); shadows only need a redraw then
    doorAmount: (s) => clamp(doors[s]?.x ?? 0),
    press: (id) => presses.get(id)?.(), // Plays one press-and-spring-back motion on a part
    bounds: (n) => (node(n) ? boundsOf(node(n)) : null),
    lights: null,
    update(dt, t) {
      api.moving = false;
      for (const [s] of SIDES) {
        const d = doors[s];
        const was = d.x;
        if (d.step(dt)) bus.emit('door:done', { side: s, open: d.open });
        if (d.x !== was) api.moving = true;
      }
      if (state.get('engine') === 'starting' && engine.t + dt >= ENGINE.start) {
        engine.t = 0;
        state.set('engine', 'on');
      }
      engine.step(dt, state.get('engine'), state.get('throttle'));
      api.rpm = engine.shown(t);
      api.vibe = engine.vibe;
      steer.target = state.get('steer');
      steer.moved = steer.step(dt);
      if (steer.moved) api.moving = true;
      brakeHold = Math.max(0, brakeHold - dt);
      api.braking = !!api.brake || brakeHold > 0;
      for (const m of movers) m(dt, t);
      // Recomputes only the branches that moved; the crosshair hits their new position in the same frame
      if (dirty) {
        root.updateMatrixWorld();
        dirty = false;
      }
      api.lights.update(dt, t);
      api.blink = api.lights.blink;
    },
  };
  api.lights = createLights(ctx, api);

  for (const [s] of SIDES) {
    state.on('door' + s, ({ value }) => {
      if (value && doors[s].x === 0) api.press(state.get('mode') === 'seated' ? 'handle_in_' + s : 'handle_' + s);
      doors[s].set(value);
      bus.emit('door:moving', { side: s, open: value });
    });
    if (state.get('door' + s)) doors[s].set(true);
  }
  state.on('engine', ({ value, old }) => {
    // Starting requires the brake to be held
    if (value === 'starting') {
      engine.crank();
      brakeHold = ENGINE.start + 0.5;
    }
    if (value === 'on') engine.fire();
    // The brake lights flash briefly as the engine shuts off
    if (value === 'off') {
      engine.stop();
      brakeHold = old === 'on' ? 0.9 : 0;
    }
  });
  state.on('startCover', ({ value }) => {
    cover.target = value ? 1 : 0;
  });
  state.on('wing', ({ value }) => {
    wing.target = value ? 0.07 : 0;
  });
  cover.target = state.get('startCover') ? 1 : 0;
  wing.target = state.get('wing') ? 0.07 : 0;
  bus.on('button', ({ id }) => api.press(id));
  ctx.colliders.addPoly('car', CAR.footprint);
  return api;
}

// The axis a knob turns about: local Y by contract. If the model does not follow the contract, pick the bounding box
// axis whose other two sides are closest in length.
function knobAxis(n) {
  const box = boundsOf(n);
  if (!box) return new THREE.Vector3(0, 1, 0);
  const s = box.getSize(new THREE.Vector3());
  const diff = [Math.abs(s.y - s.z), Math.abs(s.x - s.z), Math.abs(s.x - s.y)];
  const best = diff.indexOf(Math.min(...diff));
  return diff[1] <= diff[best] + 0.15 * Math.max(s.x, s.z)
    ? new THREE.Vector3(0, 1, 0)
    : new THREE.Vector3(best === 0 ? 1 : 0, 0, best === 2 ? 1 : 0);
}
