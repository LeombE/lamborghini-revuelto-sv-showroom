// Showroom entry point: architecture, lighting, floor reflection, day/night. This file only assembles the parts and
// schedules them each frame; the parts live in other files in this folder:
//   layout.js dimensions            lights.js lighting recipes       bake/ offline light bake (output: lightmap.bin)
//   concrete.js texture             surfaces.js concrete material    glass.js skylight and light strip
//   studio.js key light and cards   carshadow.js car shadow          reflection.js floor reflection
//   air.js light shafts and haze    dust.js floating dust
import * as THREE from 'three';
import { readBinary } from '../core/asset.js';
import { ROOM, SLABS, SUN, buildFaces, slabFootprint } from './layout.js';
import { LIGHTS } from './lights.js';
import { createConcrete } from './concrete.js';
import { buildGeometry, createSurfaceMaterial } from './surfaces.js';
import { createSky, createLine } from './glass.js';
import { createReflection } from './reflection.js';
import { createAir } from './air.js';
import { createDust } from './dust.js';
import { createCarShadow, isInterior } from './carshadow.js';
import { createKey, createCards } from './studio.js';

// Cost of the car shadow: w×h = output size, map = height map, passes = number of passes, live = update in real time
// while the doors move
const SHADOW = {
  high: { w: 320, h: 390, map: 384, passes: 24, live: true, defines: { STEPS: 14 } },
  medium: { w: 256, h: 312, map: 320, passes: 20, live: true, defines: { STEPS: 12 } },
  low: { w: 192, h: 234, map: 256, passes: 16, live: true, defines: { STEPS: 10 } },
  test: { w: 128, h: 156, map: 160, passes: 5, live: false, defines: { STEPS: 8 } },
};
// Only 60% of the key light hits the body: studio shots shape a car with large soft lights, and harsher direct light
// would blow pale paint out to white
const SOFTEN = 0.6;
const calm = () => {
  try {
    return matchMedia('(prefers-reduced-motion: reduce)').matches;
  } catch {
    return false;
  }
};

// Bake result: half floats compressed with deflate. If it cannot be read, uniform ambient light is used instead, so the
// showroom still opens
async function loadBake() {
  try {
    const zip = await readBinary(new URL('./lightmap.bin', import.meta.url).href);
    const b = await new Response(
      new Blob([zip]).stream().pipeThrough(new DecompressionStream('deflate-raw')),
    ).arrayBuffer();
    const [magic, w, h, vx, vy, vz] = new Uint32Array(b, 0, 6);
    if (magic !== 0x4c4d3031) throw new Error('unexpected format');
    const n = w * h * 4;
    const a = 28 + n * 4;
    const c = a + n;
    return {
      w,
      h,
      vx,
      vy,
      vz,
      max: new Float32Array(b, 24, 1)[0],
      lm: new Uint16Array(b.slice(28, a)),
      dir: new Uint8Array(b.slice(a, c)),
      vol: new Uint8Array(b.slice(c, c + vx * vy * vz * 4)),
    };
  } catch (e) {
    console.warn('[world] lightmap not available, using even light instead:', e.message);
    const H = (...v) => new Uint16Array(v.map(THREE.DataUtils.toHalfFloat));
    return {
      w: 1,
      h: 1,
      vx: 1,
      vy: 1,
      vz: 1,
      max: 0,
      lm: H(0.3, 0.31, 0.32, 0.4, 0.08, 0.075, 0.065, 1),
      dir: new Uint8Array([128, 128, 128, 128]),
      vol: new Uint8Array(4),
    };
  }
}

export async function createShowroom(ctx) {
  const group = new THREE.Group();
  const gl = ctx.renderer.three;
  const still = calm();
  const testing = ctx.state.get('quality') === 'test';
  group.name = 'showroom';
  ctx.scene.add(group);
  ctx.scene.background = new THREE.Color('#050607');
  const loading = loadBake();
  const tex = createConcrete(testing ? 512 : 1024);
  const bake = await loading;

  // ---------- Textures and parameters shared by all materials ----------
  const T = (t, o) =>
    Object.assign(t, { needsUpdate: true, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, ...o });
  const V4 = (...a) => ({ value: new THREE.Vector4(...a) });
  const C3 = (...a) => ({ value: new THREE.Color(...a) });
  const shared = {
    uConc: {
      value: T(new THREE.DataTexture(tex.data, tex.size, tex.size), {
        wrapS: THREE.RepeatWrapping,
        wrapT: THREE.RepeatWrapping,
        minFilter: THREE.LinearMipmapLinearFilter,
        generateMipmaps: true,
        anisotropy: testing ? 2 : Math.min(8, gl.capabilities.getMaxAnisotropy()),
      }),
    },
    uLm: { value: T(new THREE.DataArrayTexture(bake.lm, bake.w, bake.h, 2), { type: THREE.HalfFloatType }) },
    uLmDir: { value: T(new THREE.DataTexture(bake.dir, bake.w, bake.h)) },
    uVol: { value: T(new THREE.Data3DTexture(bake.vol, bake.vx, bake.vy, bake.vz), { format: THREE.RGBAFormat }) },
    // uMood: daytime ambient light, sun, night lights, time
    uMood: V4(1, 1, 0, 0),
    uSunDir: { value: new THREE.Vector3(...SUN) },
    uSunGain: { value: 1 / SOFTEN },
    // Written by carshadow.js
    uCarShadow: { value: null },
    uCarRect: V4(),
    // Written by reflection.js
    uRefl: { value: null },
    uReflMat: { value: new THREE.Matrix4() },
    uReflP: V4(0, 1, 1, 0),
    // What the floor reflects when there is no real-time reflection
    uEnv: { value: null },
    uEnvP: { value: new THREE.Vector2(0, 1) },
    uReflDay: C3(0.2, 0.21, 0.22),
    uReflNight: C3(0.05, 0.043, 0.034),
  };
  const air = createAir(ctx, shared, bake.max);

  // ---------- Architecture ----------
  // One mesh for the concrete, one for the floor, the skylight, the light strip
  const geo = buildGeometry(buildFaces());
  const add = (g, m, name) => {
    const o = new THREE.Mesh(g, m);
    o.name = name;
    o.matrixAutoUpdate = false;
    o.receiveShadow = true;
    group.add(o);
    return o;
  };
  const wallMat = createSurfaceMaterial(shared);
  const floorMat = createSurfaceMaterial(shared, { floor: true });
  const walls = add(geo.wall, wallMat, 'concrete');
  const floor = add(geo.floor, floorMat, 'floor');
  add(...createSky(shared), 'sky');
  const [lineGeo, lineMat] = createLine();
  add(lineGeo, lineMat, 'led');
  const dust = still ? null : createDust(ctx, group, shared, bake.max);

  // ---------- Lights, reflection, shadow ----------
  // mirror: strength of the reflection, 0–1
  const key = createKey(ctx, group);
  const cards = createCards(group);
  const shadow = createCarShadow(ctx, shared);
  let seen = false;
  let mirror = 1;
  let envLod = 0;
  let inner = null;
  // The reflection leaves out the floor itself, the interior (not visible) and the dust
  const hidden = () => {
    if (!inner && ctx.car) {
      inner = [];
      ctx.car.root.traverse((o) => {
        if (o.isMesh && isInterior([o.material].flat()[0])) inner.push(o);
      });
    }
    return [floor, ...(inner ?? []), ...(dust ? [dust] : [])];
  };
  const reflection = createReflection(ctx, shared, hidden, (cam) => air.render(cam, 1));
  // The same material is drawn by three kinds of camera: the player's, the reflection camera, and the cube camera that
  // captures environment reflections. Parameters are switched per camera before drawing; the last two do not apply the
  // reflection again, which avoids recursion
  floor.onBeforeRender = (r, s, cam) => {
    // Compute the car shadow before the first environment capture, so the lower body mirrors the real dark floor
    if (ctx.car && !shadow.ready) {
      const t = gl.getRenderTarget();
      const f = gl.getActiveCubeFace();
      const l = gl.getActiveMipmapLevel();
      shadow.refresh();
      gl.setRenderTarget(t, f, l);
    }
    const mine = cam === ctx.camera;
    shared.uReflP.value.x = mine && seen ? mirror : 0;
    shared.uEnvP.value.x = mine ? envLod : 0;
    air.select(cam, reflection.camera);
  };
  walls.onBeforeRender = (r, s, cam) => air.select(cam, reflection.camera);
  const applyQuality = () => {
    const name = ctx.state.get('quality');
    const q = ctx.renderer.quality;
    const lite = name === 'test';
    key.setSize(q.shadow);
    reflection.setQuality(q.reflection);
    shadow.setQuality(SHADOW[name] ?? SHADOW.medium);
    air.enabled = !lite;
    if (dust) dust.visible = !lite;
    for (const m of [wallMat, floorMat]) {
      m.defines.REFL_TAPS = name === 'high' ? 4 : 3;
      if (q.reflection) m.defines.USE_REFLECTION = '';
      else delete m.defines.USE_REFLECTION;
      m.needsUpdate = true;
    }
  };
  applyQuality();
  ctx.bus.on('quality:applied', applyQuality);
  // After a GPU reset the car shadow texture is empty; unless it is recomputed, the floor is black
  ctx.bus.on('renderer:restored', () => shadow.refresh());
  // The shadow is not recomputed while the car is still. It updates while the doors, rear wing or front wheels move,
  // then gets one careful pass once they stop
  let busy = 0;
  const settle = () => {
    busy = 0;
    key.dirty();
    shadow.move(false);
  };
  const stir = (sec) => {
    busy = Math.max(busy, sec);
    shadow.move(true);
  };
  ctx.bus.on('door:moving', () => stir(2.5));
  ctx.bus.on('door:done', settle);
  ctx.state.on('steer', () => stir(0.5));
  ctx.state.on('wing', () => stir(1.1));

  // ---------- Day / night: mood 0 = day, 1 = night ----------
  const ease = (x) => x * x * (3 - 2 * x);
  const lerp3 = (a, b, d, n) => a.map((v, i) => v * d + b[i] * n);
  let mood = ctx.state.get('mood') === 'night' ? 1 : 0;
  let from = mood;
  let to = mood;
  let k = 1;
  let half = false;
  let baked = 1;
  // Approximate brightness of the environment reflections, used only to avoid a jump between the two recaptures
  const glow = () => ease(1 - mood) + 0.2 * ease(mood);
  const apply = () => {
    const d = ease(1 - mood);
    const n = ease(mood);
    shared.uMood.value.set(d, d, n, shared.uMood.value.w);
    key.light.color.setRGB(...lerp3(LIGHTS.day.sun, LIGHTS.night.key, d, n));
    key.light.intensity = Math.PI * SOFTEN;
    lineMat.uniforms.uC.value.setRGB(...lerp3([0.42, 0.44, 0.46], [10, 9.7, 9.2], d, n));
    cards.set(d, n);
  };
  const relit = () => {
    ctx.scene.environmentIntensity = 1;
    baked = glow();
    ctx.bus.emit('world:relit');
  };
  apply();
  baked = glow();
  ctx.state.on('mood', ({ value }) => {
    from = mood;
    to = value === 'night' ? 1 : 0;
    k = 0;
    half = false;
  });

  // ---------- Collision and spawn point ----------
  const X = ROOM.x - 0.05;
  const Z = ROOM.z - 0.05;
  ctx.colliders.setRoom([
    [-X, -Z],
    [X, -Z],
    [X, Z],
    [-X, Z],
  ]);
  SLABS.forEach((s, i) => ctx.colliders.addBox('slab_' + i, ...slabFootprint(s)));

  return {
    group,
    spawn: { x: 4.7, z: 5.9, lookAt: [0, 0.75, 0.2] },
    update(dt, t) {
      if (!still) shared.uMood.value.w = t;
      if (busy > 0) {
        busy -= dt;
        key.dirty();
        if (busy <= 0) settle();
      }
      if (ctx.car) shadow.update();
      if (k < 1) {
        k = Math.min(1, k + dt / 1.05);
        mood = from + (to - from) * k;
        apply();
        ctx.scene.environmentIntensity = glow() / baked;
        if (k === 1) relit();
        else if (!half && k > 0.5) {
          half = true;
          relit();
        }
      }
      const env = ctx.scene.environment;
      const mode = ctx.state.get('mode');
      if (env !== shared.uEnv.value) {
        shared.uEnv.value = env;
        envLod = env ? Math.max(1, (env.mipmaps?.length ?? 9) - 1) : 0;
      }
      // The floor is hardly visible from inside the car, so skip the reflection, fading it out on sitting down and in
      // on getting up
      ctx.camera.updateMatrixWorld();
      air.render(ctx.camera, 0);
      const inside = mode === 'seated' || mode === 'switching';
      mirror = still ? +!inside : Math.min(1, Math.max(0, mirror + (inside ? -dt : dt) / 0.35));
      seen = mirror > 0 && reflection.render();
    },
  };
}
