// Material library: replaces the M_* materials in the GLBs with their web versions, by name.
// Each material = one line of parameters. The shading is in textures/shader.js (five families, each compiled once); the
// detail textures are in textures/maps.js (generated in code).
// Changing the paint, switching lights or swapping the reflection map only changes uniforms and never triggers a
// recompile.
import * as THREE from 'three';
import { PAINTS } from '../config.js';
import { createMaps } from './textures/maps.js';
import { patch } from './textures/shader.js';
import { stripUv } from './textures/strip.js';

// ---------------- Parameter table ----------------
// Colors are linear values (same as MATS in blender/common.py). r roughness, m metalness, f0 specular reflectance
// det: [texture, zoom, bump, groove darkening, tone variation]; mac: [repeats per meter, tone, normal tilt, roughness]
// large-scale mottling; fuzz: [r, g, b, narrowing] rim glow of fuzzy surfaces
// kind: special shading [type, params...] (1 brake disc, 2 exhaust, 3 honeycomb, 4 brushed, 5 tire, 6 stitching, 7
// rim); dir: texture direction; cabin: use the cabin reflections
const GRAIN = ['noise', 0.13, 0.1, 0, 0.15]; // Fine stipple on plastic and painted surfaces, about 0.5 mm
const PEEL = [9, 0, 0.0022, 0]; // Slight waviness on glossy surfaces, so reflection edges are not perfectly straight
const SOLID = {
  // Exterior
  M_black: { c: [0.015, 0.015, 0.0158], r: 0.56, det: GRAIN, mac: [2.2, 0.25, 0.01, 0.1] },
  M_gloss: { c: [0.0022, 0.0022, 0.0026], r: 0.045, mac: PEEL },
  M_rim: { c: [0.0026, 0.0026, 0.003], r: 0.06, f0: 0.08, mac: PEEL, kind: [7, 9, 0.28] },
  M_accent: { c: [0.36, 0.0045, 0.007], r: 0.16, mac: PEEL },
  M_caliper: { c: [0.42, 0.005, 0.006], r: 0.17, mac: [16, 0, 0.004, 0.05] },
  M_rubber: {
    c: [0.0232, 0.0227, 0.0221],
    r: 0.72,
    f0: 0.032,
    det: ['noise', 0.3, 0.1, 0, 0.25],
    mac: [3.5, 0.35, 0.015, 0.12],
    fuzz: [0.02, 0.0197, 0.0193, 3],
    kind: [5, 0.1],
  },
  M_disc: { c: [0.07, 0.072, 0.077], m: 0.45, r: 0.34, det: ['leather', 7, 0.012, 0.13, 0.05], kind: [1, 0.07] },
  M_metal: { c: [0.36, 0.37, 0.39], m: 1, r: 0.3, det: ['noise', 0.2, 0.02, 0, 0.06], mac: [9, 0.05, 0, 0.05] },
  M_chrome: { c: [0.8, 0.81, 0.83], m: 1, r: 0.06 },
  M_exhaust: {
    c: [0.105, 0.098, 0.092],
    m: 1,
    r: 0.3,
    det: ['noise', 0.25, 0.02, 0, 0.08],
    mac: [6, 0.1, 0, 0.07],
    kind: [2, -9, 1, 0],
  },
  M_mesh: { c: [0.0095, 0.0095, 0.01], r: 0.5, det: GRAIN },
  // Hexagonal mesh: the holes are drawn, so a flat surface is enough
  M_honeycomb: { c: [0.013, 0.013, 0.0138], r: 0.4, det: GRAIN, kind: [3, 0.017, 0.085] },
  // Dark red rear bumper reflectors and covers beside the taillight bar: glow faintly red with the taillights (see
  // lights.js)
  M_reflector: { c: [0.062, 0.002, 0.0026], r: 0.14, det: ['noise', 0.1, 0.03, 0, 0.1], mac: PEEL },
  M_engine: { c: [0.0175, 0.0177, 0.019], r: 0.44, det: ['leather', 0.62, 0.52, 0.45, 0.25], mac: [4, 0.2, 0.01, 0.1] },
  M_badge: { c: [0.74, 0.47, 0.16], m: 1, r: 0.22, det: ['noise', 0.2, 0.012, 0, 0.04] },
  M_plate: { c: [0.007, 0.007, 0.008], r: 0.14, mac: PEEL },
  // Sidewall lettering: only slightly lighter than the rubber
  M_rubber_text: {
    c: [0.047, 0.0462, 0.045],
    r: 0.66,
    f0: 0.036,
    det: ['noise', 0.3, 0.05, 0, 0.12],
    fuzz: [0.022, 0.0215, 0.021, 3],
  },
  M_white: { c: [0.74, 0.74, 0.73], r: 0.38, mac: PEEL },
  M_flag_green: { c: [0.006, 0.235, 0.05], r: 0.36, mac: PEEL },
  // Interior
  M_alcantara: {
    cabin: 1,
    c: [0.036, 0.0376, 0.0382],
    r: 1,
    f0: 0.012,
    det: ['suede', 1, 0.42, 0.5, 0.75],
    mac: [1.1, 0.6, 0.2, 0],
    fuzz: [0.132, 0.14, 0.143, 2.6],
  },
  M_headliner: {
    cabin: 1,
    c: [0.048, 0.0496, 0.0504],
    r: 1,
    f0: 0.012,
    det: ['suede', 1.3, 0.3, 0.45, 0.6],
    mac: [0.9, 0.35, 0.12, 0],
    fuzz: [0.13, 0.136, 0.139, 2.6],
  },
  M_leather: {
    cabin: 1,
    c: [0.0235, 0.0245, 0.0265],
    r: 0.48,
    f0: 0.042,
    det: ['leather', 1, 0.23, 0.28, 0.16],
    mac: [5, 0.15, 0.03, 0.1],
    fuzz: [0.028, 0.029, 0.032, 3],
  },
  M_leather_light: {
    cabin: 1,
    c: [0.335, 0.418, 0.438],
    r: 0.48,
    f0: 0.036,
    det: ['leather', 0.9, 0.17, 0.16, 0.05],
    mac: [4, 0.05, 0.03, 0.12],
    fuzz: [0.1, 0.11, 0.12, 3],
  },
  M_stitch: { cabin: 1, c: [0.5, 0.01, 0.012], r: 0.62, f0: 0.035, fuzz: [0.22, 0.02, 0.02, 2.2], kind: [6, 0.00085] },
  M_int_black: { cabin: 1, c: [0.0168, 0.0174, 0.0188], r: 0.62, det: GRAIN, mac: [3, 0.18, 0.012, 0.08] },
  M_int_gloss: { cabin: 1, c: [0.0024, 0.0024, 0.0028], r: 0.055, mac: PEEL },
  M_int_metal: {
    cabin: 1,
    c: [0.3, 0.31, 0.33],
    m: 1,
    r: 0.29,
    mac: [8, 0.04, 0, 0.05],
    kind: [4, 0.1, 26],
    dir: [0, 0, 1],
  },
  // Gear selector base: dark gray satin
  M_int_metal_dark: {
    cabin: 1,
    c: [0.135, 0.142, 0.156],
    m: 1,
    r: 0.36,
    det: ['noise', 0.14, 0.02, 0, 0.08],
    mac: [8, 0.05, 0, 0.06],
  },
  // Steering wheel knobs: dark red metal
  M_knob_red: { cabin: 1, c: [0.33, 0.006, 0.0085], m: 0.85, r: 0.27, det: ['noise', 0.12, 0.02, 0, 0.06], mac: PEEL },
  M_belt: {
    cabin: 1,
    c: [0.03, 0.031, 0.031],
    r: 0.62,
    f0: 0.045,
    det: ['belt', 1, 0.55, 0.62, 1.9],
    fuzz: [0.028, 0.029, 0.029, 2.2],
    strip: 1,
  },
  M_carpet: {
    cabin: 1,
    c: [0.03, 0.0286, 0.029],
    r: 1,
    f0: 0.01,
    det: ['carpet', 1, 0.62, 0.8, 0.7],
    mac: [2, 0.45, 0.12, 0],
    fuzz: [0.08, 0.076, 0.078, 2.2],
  },
  M_int_accent: {
    cabin: 1,
    c: [0.37, 0.008, 0.01],
    r: 0.44,
    f0: 0.036,
    det: ['leather', 0.9, 0.15, 0.2, 0.08],
    mac: [5, 0.06, 0.03, 0.1],
    fuzz: [0.12, 0.01, 0.01, 3],
  },
  M_btn: { cabin: 1, c: [0.019, 0.019, 0.0205], r: 0.4, det: ['noise', 0.1, 0.05, 0, 0.1] },
  M_mirror: { cabin: 1, c: [0.9, 0.92, 0.94], m: 1, r: 0 },
  // Screens: screens.js swaps in the live image; this is how they look when off
  M_screen_driver: { cabin: 1, c: [0.002, 0.0024, 0.0032], r: 0.07, mac: PEEL },
  M_screen_center: { cabin: 1, c: [0.002, 0.0024, 0.0032], r: 0.07, mac: PEEL },
  M_screen_passenger: { cabin: 1, c: [0.002, 0.0024, 0.0032], r: 0.07, mac: PEEL },
};
// Carbon fiber: coat = clear coat, aniso = directionality of the fibers
const CARBON = {
  M_carbon: { c: [0.037, 0.037, 0.039], r: 0.38, coat: 1, aniso: 0.78, bump: 0.75 },
  M_carbon_matte: { c: [0.074, 0.074, 0.077], r: 0.52, coat: 0, aniso: 0.66, bump: 0.6 },
  // Inside the headlights: almost completely black in the photos
  M_carbon_deep: { c: [0.015, 0.015, 0.016], r: 0.42, coat: 0, aniso: 0.6, bump: 0.55 },
  M_int_carbon: { cabin: 1, c: [0.068, 0.07, 0.075], r: 0.48, coat: 0, aniso: 0.56, bump: 0.42 },
};
// Glass: through = transmittance (linear RGB), ior sets the reflection strength, pane = car window
const GLASS = {
  // Showroom walls are bright: window reflections are cut to 60% so the cabin stays visible (as in the official press
  // photos)
  M_glass: { through: [0.84, 0.9, 0.862], ior: 1.56, pane: 1, gain: 0.62 },
  M_glass_tint: { through: [0.27, 0.3, 0.29], ior: 1.6, pane: 1 },
  // The lens mirrors the bright skylight, turning white and hiding its inside, so reflections are cut to 40%
  M_lens: { through: [0.95, 0.965, 0.975], ior: 1.5, pane: 0, gain: 0.4 },
};
// The door glass is slightly greener (measured on the wall behind two panes in photo 33)
const SIDE_GLASS = [0.8, 0.88, 0.832];
// Lamps: on = emission color (sRGB), k = normal brightness, off = color of the light bar itself when unlit; prism =
// [prism size, contrast, depth, edge darkening]
const LAMP = {
  // Semicircular cross-section: bright in the middle, dark at the edges, like a glowing tube
  M_light_drl: { on: '#eef5f0', k: 2.8, off: [0.33, 0.345, 0.365], r: 0.18, prism: [0.003, 0.25, 0.004, 0.88] },
  M_light_low: {
    on: '#fff4e2',
    k: 9,
    off: [0.045, 0.048, 0.054],
    r: 0.05,
    prism: [0.006, 0.25, 0.008, 0.45],
    start: 0,
  },
  M_light_tail: { on: '#ff2118', k: 5.5, off: [0.135, 0.005, 0.006], r: 0.14, prism: [0.0032, 0.7, 0.004, 0.86] },
  M_light_brake: {
    on: '#ff1216',
    k: 5,
    off: [0.105, 0.004, 0.005],
    r: 0.14,
    prism: [0.0032, 0.9, 0.004, 0.5],
    start: 0,
  },
  M_light_turn: {
    on: '#ff9010',
    k: 5,
    off: [0.17, 0.062, 0.012],
    r: 0.14,
    prism: [0.0032, 0.6, 0.004, 0.45],
    start: 0,
  },
  M_ambient: { cabin: 1, on: '#ff6a1a', k: 2, off: [0.11, 0.11, 0.115], r: 0.35, prism: [0.004, 0, 0, 0.25] },
  M_btn_lit: { cabin: 1, on: '#ffffff', k: 1, off: [0.18, 0.18, 0.185], r: 0.45, prism: [0.004, 0, 0, 0.1] },
};
// Cabin fill light [specular, diffuse]: diffuse light in the car measures only 1/10 of the light outside, while in the
// photos it is about 1/3 (eyes and cameras both adapt once inside a car). Overall exposure must not change, so the
// difference is made up here.
const FILL = [1.5, 4.5];
let cabinGain = 1;
// The red body gets bronze trim lines (like the official lava red car), all other colors get red lines
const ACCENT = { rosso: [0.34, 0.205, 0.105] };
// Exhaust tip surround: normally dark titanium gray (photos 03, 38), bronze on cars with bronze trim lines (photo 30)
const TITAN = [0.058, 0.055, 0.054];
const COPPER = [0.112, 0.071, 0.047];

const V4 = (x = 0, y = 0, z = 0, w = 0) => ({ value: new THREE.Vector4(x, y, z, w) });
const RGB = (c) => new THREE.Color().setRGB(c[0], c[1], c[2], THREE.LinearSRGBColorSpace);
const TEXTURED = ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'emissiveMap', 'alphaMap', 'bumpMap', 'aoMap'];

export function createMaterials(ctx) {
  const t0 = performance.now();
  const maps = createMaps();
  const lib = {};
  const twins = new Map();
  const told = new Set();
  let lite = ctx.state.get('quality') === 'test';
  let fade = null; // Paint change in progress: { time, seconds, show(t) }
  const shared = {
    tNoise: { value: null },
    tCabin: { value: null },
    uCabin: V4(0, 5, ...FILL),
    uTrim: { value: RGB(TITAN) },
  };

  // ---------------- Build materials ----------------
  // opt is for "twins": the same material with cabin or exterior reflections, its own UVs, another texture direction
  // and so on. They share a shader, so nothing extra is compiled.
  const build = (name, opt = {}) => {
    const s = SOLID[name];
    const c = CARBON[name];
    const g = GLASS[name];
    const l = LAMP[name];
    const spec = s ?? c ?? g ?? l ?? {};
    const family = s ? 'solid' : c ? 'carbon' : g ? 'glass' : l ? 'lamp' : 'paint';
    const cabin = opt.cabin ?? (spec.cabin || name === 'M_start_red' ? 1 : 0);
    const u = { ...shared, uGen: V4(cabin, opt.uv ? 1 : 0, 0, 0), uDet: V4(), tDetail: { value: null } };
    const p = { name, side: THREE.DoubleSide };
    const f0 = (v) => {
      const q = Math.sqrt(Math.max(v, 0.04));
      p.ior = (1 + q) / (1 - q);
      p.specularIntensity = Math.min(1, v / 0.04);
    };
    if (s) {
      Object.assign(p, { color: RGB(s.c), roughness: s.r, metalness: s.m ?? 0 });
      if (s.f0) f0(s.f0);
      const [tex, zoom, ...rest] = s.det ?? [];
      u.detail = tex ?? null;
      if (tex) u.uDet = V4(maps.scale(tex) / zoom, ...rest);
      const d = opt.dir ?? s.dir ?? [0, 0, 1];
      u.uMac = V4(...(s.mac ?? []));
      u.uFuzz = V4(...(s.fuzz ?? [0, 0, 0, 1]));
      u.uKind = V4(...(opt.kind ?? s.kind ?? []));
      u.uDir = V4(d[0], d[1], d[2], d[3] ?? 0);
    } else if (c) {
      // The clear coat is a tiny value instead of 0, so gloss and matte share one shader
      Object.assign(p, {
        color: RGB(c.c),
        roughness: c.r,
        metalness: 0.94,
        clearcoat: c.coat || 1e-4,
        clearcoatRoughness: 0.03,
        anisotropy: 1,
      });
      u.detail = 'weave';
      u.uDet = V4(maps.scale('weave'), c.bump, 0.9, 0);
      u.uCarbon = V4(c.aniso, c.coat ? 0.0022 : 0);
    } else if (g) {
      // Destination color × glass transmittance + reflection at full strength. The transmitted light does not depend on
      // the drawing order, so stacked panes never hide one another.
      Object.assign(p, {
        color: 0x000000,
        roughness: 0.02,
        metalness: 0,
        ior: g.ior,
        transparent: true,
        depthWrite: false,
        forceSinglePass: true,
        blending: THREE.CustomBlending,
        blendSrc: THREE.OneFactor,
        blendDst: THREE.ConstantColorFactor,
        blendSrcAlpha: THREE.ZeroFactor,
        blendDstAlpha: THREE.OneFactor,
        blendColor: RGB(opt.through ?? g.through),
      });
      u.uGlass = V4(g.pane, 0.28, g.gain ?? 1);
    } else if (l) {
      Object.assign(p, {
        color: RGB(l.off),
        roughness: l.r,
        metalness: 0,
        emissive: new THREE.Color(l.on),
        emissiveIntensity: l.k * (l.start ?? 1),
      });
      u.uLamp = V4(...l.prism);
    } else {
      Object.assign(p, {
        color: RGB([0.4, 0.4, 0.4]),
        roughness: 0.44,
        metalness: 1,
        clearcoat: 1,
        clearcoatRoughness: 0.02,
      });
      u.uPigment = { value: RGB([0, 0, 0]) };
      u.uFlake = { value: RGB([1, 1, 1]) };
      u.uPaint = V4(0.00022, 0.85, 0.003, 0.42);
      if (name === 'M_start_red') {
        p.color = RGB([0.52, 0.01, 0.012]);
        u.uPigment.value = RGB([0.16, 0.001, 0.002]);
        u.uFlake.value = RGB([1, 0.12, 0.08]);
        u.uPaint.value.x = 0.00018;
      }
    }
    // Our own uniforms; changing value takes effect immediately
    const m = new THREE.MeshPhysicalMaterial(p);
    m.car = u;
    return patch(m, family, u);
  };
  for (const n of [
    'M_paint',
    'M_start_red',
    ...Object.keys(SOLID),
    ...Object.keys(CARBON),
    ...Object.keys(GLASS),
    ...Object.keys(LAMP),
  ])
    lib[n] = build(n);
  const all = () => [...Object.values(lib), ...twins.values()];
  const every = (name, fn) => {
    if (lib[name]) fn(lib[name]);
    for (const [k, m] of twins) if (k.startsWith(name + '|')) fn(m);
  };

  // Detail textures: the normal quality levels prepare them all at once; the test level generates none and catches up
  // when switching back to a normal level
  const detail = (m) => {
    if (!lite && m.car.detail) m.car.tDetail.value = maps.get(m.car.detail);
    if (lite) m.defines.LITE = '';
    else delete m.defines.LITE;
  };
  // Deferred at the test quality level, run when switching back to a normal one
  const later = [];
  const fine = (fn) => (lite ? later.push(fn) : fn());
  const setLite = (on) => {
    lite = on;
    if (!lite) {
      shared.tNoise.value = maps.get('noise');
      later.splice(0).forEach((fn) => fn());
    }
    for (const m of all()) {
      detail(m);
      m.needsUpdate = true;
    }
  };
  setLite(lite);
  ctx.state.on('quality', ({ value }) => {
    if ((value === 'test') !== lite) setLite(value === 'test');
  });

  // ---------------- Apply to the model ----------------
  const _v = new THREE.Vector3();
  const _a = new THREE.Vector3();
  const _b = new THREE.Vector3();
  const _c = new THREE.Vector3();
  const _box = new THREE.Box3();
  // Checks whether a mesh has its own UVs or just the box projection made by the export script (1 UV = 1 m). A box
  // projection is replaced by projection from object coordinates (cleaner seams); custom UVs are respected.
  const customUv = (o) => {
    const {
      position: P,
      uv,
      index,
    } = o.geometry.attributes.uv ? { ...o.geometry.attributes, index: o.geometry.index } : {};
    if (!uv) return false;
    const n = (index ? index.count : P.count) / 3;
    const k = (i) => (index ? index.getX(i) : i);
    let bad = 0;
    let sum = 0;
    for (let j = 0; j < 48; j++) {
      const t = Math.floor(((j + 0.5) / 48) * n) * 3;
      const [i0, i1, i2] = [k(t), k(t + 1), k(t + 2)];
      _a.fromBufferAttribute(P, i0).applyMatrix4(o.matrixWorld);
      _b.fromBufferAttribute(P, i1).applyMatrix4(o.matrixWorld).sub(_a);
      _c.fromBufferAttribute(P, i2).applyMatrix4(o.matrixWorld).sub(_a);
      _v.crossVectors(_b, _c);
      const x = Math.abs(_v.x);
      const y = Math.abs(_v.y);
      const z = Math.abs(_v.z);
      const l = Math.max(_b.length(), _c.length());
      if (l < 1e-4 || _v.length() < 1e-9) continue;
      sum++;
      const e = (d, i) => {
        const du = uv.getX(i) - uv.getX(i0);
        const dv = uv.getY(i) - uv.getY(i0);
        const u = x >= y && x >= z ? -d.z : d.x;
        const v = y > x && y > z ? -d.z : d.y;
        return Math.hypot(du - u, dv + v);
      };
      if (Math.max(e(_b, i1), e(_c, i2)) > l * 0.15) bad++;
    }
    return sum > 4 && bad > sum * 0.3;
  };
  // Whether to use cabin or exterior reflections: an exterior material counts as inside only if the whole mesh is
  // within the cabin; an interior material counts as outside only if its center is clearly outside the car (both tests
  // leave a margin so the dashboard and door cards are not misjudged)
  const insideCar = (b, home) => {
    b.getCenter(_v);
    return home
      ? Math.abs(_v.x) < 0.88 && _v.y < 1.2 && _v.z > -0.75 && _v.z < 1.6
      : b.min.x > -0.8 && b.max.x < 0.8 && b.min.y > 0.12 && b.max.y < 1.15 && b.min.z > -0.68 && b.max.z < 1.2;
  };
  const pick = (o, name) => {
    const opt = {};
    const spec = SOLID[name] ?? CARBON[name] ?? GLASS[name] ?? LAMP[name] ?? {};
    const home = spec.cabin || name === 'M_start_red' ? 1 : 0;
    if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
    _box.copy(o.geometry.boundingBox).applyMatrix4(o.matrixWorld);
    // Exterior material inside the car (steering wheel badge), interior material outside (side mirror glass): swap
    // reflections
    if (!GLASS[name]) {
      const inside = insideCar(_box, home) ? 1 : 0;
      if (inside !== home) opt.cabin = inside;
    }
    if (name === 'M_glass' && Math.abs(_box.getCenter(_v).x) > 0.45) opt.through = SIDE_GLASS;
    // Only one copy of each lamp material: the lights module edits the one from get() directly
    if (LAMP[name]) return lib[name];
    if (customUv(o)) opt.uv = 1;
    // Seat belts: the weave follows the strap
    if (spec.strip && !opt.uv) {
      opt.uv = 1;
      fine(() => o.geometry.setAttribute('uv', new THREE.BufferAttribute(stripUv(o.geometry), 2)));
    }
    // Exhaust tips at the rear (not the pipes in the engine bay): outlet position and surround size are measured from
    // the mesh
    if (name === 'M_exhaust' && _box.max.z < -1.8) {
      const { min: a, max: b } = _box;
      const two = a.x < -0.05 && b.x > 0.05;
      const r = (v) => +v.toFixed(2);
      const cx = two ? b.x / 2 : Math.abs(a.x + b.x) / 2;
      opt.kind = [2, r(a.z), Math.max(0.05, r(b.z - a.z)), 1];
      opt.dir = [r(cx), r((a.y + b.y) / 2), r(two ? b.x / 2 : (b.x - a.x) / 2), r((b.y - a.y) / 2)];
    }
    if (name === 'M_rim') {
      const { min: a, max: b } = o.geometry.boundingBox;
      const k = o.matrixWorld.getMaxScaleOnAxis();
      opt.kind = [7, +((_box.min.x + _box.max.x > 0 ? b.x : a.x) * k).toFixed(3), +(((b.y - a.y) * k) / 2).toFixed(3)];
    }
    if (!Object.keys(opt).length) return lib[name];
    const key = name + '|' + JSON.stringify(opt);
    if (!twins.has(key)) {
      const m = build(name, opt);
      detail(m);
      m.color.copy(lib[name].color);
      m.emissive.copy(lib[name].emissive);
      m.emissiveIntensity = lib[name].emissiveIntensity;
      twins.set(key, m);
    }
    return twins.get(key);
  };

  // ---------------- Paint ----------------
  const look = (id) => {
    const p = PAINTS.find((x) => x.id === id);
    if (!p) return null;
    const base = new THREE.Color(p.color);
    const flake = new THREE.Color(p.flake);
    const pig = base.clone();
    // The pigment layer is darker and more vivid than the surface; it is what shows on the dark side
    for (const k of ['r', 'g', 'b']) pig[k] = Math.pow(base[k], 1 + p.metal) * (1 - 0.75 * p.metal);
    // Weakly colored paints (silver, gray, black): nearly neutral on the bright side, blue tint only on the dark side
    // (photos 28, 33)
    const face = base.clone().lerp(flake, 0.34);
    const top = Math.max(base.r, base.g, base.b, 1e-4);
    const sat = 1 - Math.min(base.r, base.g, base.b) / top;
    const l = face.r * 0.2126 + face.g * 0.7152 + face.b * 0.0722;
    face.lerp(new THREE.Color(l, l, l), Math.min(0.5, Math.max(0, 0.9 - sat) * 0.69));
    return {
      face,
      pig,
      flake,
      accent: RGB(ACCENT[id] ?? SOLID.M_accent.c),
      metal: ACCENT[id] ? 1 : 0,
      trim: RGB(ACCENT[id] ? COPPER : TITAN),
      rough: ACCENT[id] ? 0.3 : SOLID.M_accent.r,
    };
  };
  const api = {
    stat: () => ({
      ms: +created.toFixed(1),
      textureMs: +maps.stat.ms.toFixed(1),
      textureMB: +(maps.stat.bytes / 1048576).toFixed(2),
      textures: maps.stat.count,
      materials: all().length,
      twins: twins.size,
      lite,
    }),
    get: (name) => lib[name] ?? null,
    has: (name) => name in lib,
    names: () => Object.keys(lib),
    // Walks the model and replaces every known M_* material. Textured materials are the user's own and stay untouched;
    // unknown M_* materials are kept and reported once.
    apply(root) {
      root.updateMatrixWorld(true);
      const odd = new Set();
      root.traverse((o) => {
        if (!o.isMesh) return;
        const swap = (m) => {
          const n = m?.name ?? '';
          if (!n.startsWith('M_') || m.car || TEXTURED.some((k) => m[k])) return m;
          if (!lib[n]) {
            if (!told.has(n)) odd.add(n);
            return m;
          }
          return pick(o, n);
        };
        o.material = Array.isArray(o.material) ? o.material.map(swap) : swap(o.material);
        // Glass does not block light
        if (GLASS[o.material?.name]) {
          o.castShadow = o.receiveShadow = false;
        }
      });
      if (odd.size) {
        odd.forEach((n) => told.add(n));
        console.info('[materials] unknown material names, keeping the materials of the model: ' + [...odd].join(', '));
      }
    },
    setPaint(id, seconds = 0.6) {
      const to = look(id);
      if (!to) return;
      const m = lib.M_paint;
      const u = m.car;
      const a = lib.M_accent;
      const now = {
        face: m.color.clone(),
        pig: u.uPigment.value.clone(),
        flake: u.uFlake.value.clone(),
        accent: a.color.clone(),
        metal: a.metalness,
        rough: a.roughness,
        trim: shared.uTrim.value.clone(),
      };
      const show = (t) => {
        shared.uTrim.value.lerpColors(now.trim, to.trim, t);
        every('M_paint', (x) => {
          x.color.lerpColors(now.face, to.face, t);
          x.car.uPigment.value.lerpColors(now.pig, to.pig, t);
          x.car.uFlake.value.lerpColors(now.flake, to.flake, t);
        });
        every('M_accent', (x) => {
          x.color.lerpColors(now.accent, to.accent, t);
          x.metalness = now.metal + (to.metal - now.metal) * t;
          x.roughness = now.rough + (to.rough - now.rough) * t;
        });
      };
      fade = seconds > 0 ? { time: 0, seconds, show } : null;
      if (!fade) show(1);
    },
    update(dt) {
      if (!fade) return;
      fade.time = Math.min(fade.seconds, fade.time + dt);
      const x = fade.time / fade.seconds;
      fade.show(x < 0.5 ? 4 * x ** 3 : 1 - (2 - 2 * x) ** 3 / 2); // Ease in and out
      if (x === 1) fade = null;
    },
    // Brightness of emissive materials: 0 off, 1 normal
    glow: (name, k) =>
      every(name, (m) => {
        m.emissiveIntensity = (LAMP[name]?.k ?? 1) * k;
      }),
    tint: (name, color) => every(name, (m) => m.emissive.set(color)),
    // Reflection map captured inside the car: all cabin materials share this one uniform, so changing the map
    // recompiles nothing. intensity scales the overall brightness.
    setCabinEnvironment(tex, intensity = 1) {
      shared.tCabin.value = tex ?? null;
      cabinGain = intensity;
      shared.uCabin.value.set(
        tex ? 1 : 0,
        Math.max(1, (tex?.mipmaps?.length || 6) - 1),
        FILL[0] * intensity,
        FILL[1] * intensity,
      );
    },
    // The cabin reflections are captured with the doors closed; an open door lets in light from outside. k = how far
    // the door is open, 0..1
    setCabinOpen(k) {
      const u = shared.uCabin.value;
      u.z = FILL[0] * cabinGain * (1 + 0.45 * k);
      u.w = FILL[1] * cabinGain * (1 + 1.1 * k);
    },
  };
  api.setPaint(ctx.state.get('paint'), 0);
  ctx.state.on('paint', ({ value }) => api.setPaint(value));
  const created = performance.now() - t0;
  return api;
}
