// Exterior and interior lights. Two separate jobs:
//  1. Whether the lamps themselves glow: glow() in the material library controls the overall brightness; a short shader
//     snippet added here to the lamp materials lights them up segment by segment, handles left and right separately,
//     and turns them amber when signaling.
//  2. Light cast on other things: the low beams, ambient lighting and reading light are real light sources. Their
//     number is fixed, all of them are created at startup, and switching one off only sets its intensity to 0 (toggling
//     visible would recompile every material and cause a stutter).
//     The faint light that the DRLs, taillights and turn signals throw on the ground is a light-pool texture,
//     precomputed from the actual lamp shapes and laid on the floor (see groundGlow).
// The light sources cast no shadows and shine through the car's shell, so each one is contained by distance and angle:
// interior lights do not reach the ground, exterior lights all point outward.
import * as THREE from 'three';
import { CAR } from '../config.js';

const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const ease = (dt, tau) => 1 - Math.exp(-dt / tau);
const smooth = (a, b, x) => {
  const t = clamp((x - a) / (b - a));
  return t * t * (3 - 2 * t);
};
// Turn signal flashes per minute; distance (m) at which the car greets an approaching visitor
const PER_MIN = 85;
const WELCOME_DIST = 4;
// At night eyes adapt and the same lamp looks brighter. Overall exposure is fixed, so the lamps are boosted instead.
const NIGHT_GAIN = 2.6;

// ---------- Lamp materials ----------

const LAMP_VERT = `
  attribute vec2 aLamp;
  varying vec2 vLamp;
`;
const LAMP_FRAG = `
  uniform vec4 uLampOn;
  uniform vec4 uLampFx;
  uniform vec3 uLampAmber;
  varying vec2 vLamp;
`;
const LAMP_CODE = `
  { // vLamp.x: 0..1 from the lamp's inner end to its outer end; vLamp.y: left +1, right -1
    bool lampL = vLamp.y >= 0.0;
    float lampW = lampL ? uLampOn.z : uLampOn.w;
    float lampLit = smoothstep( 0.0, 0.14, lampW * 1.14 - vLamp.x ), lampRun = ( vLamp.x - uLampFx.x ) / 0.11;
    // The material's own prism pattern, kept when it turns amber
    float lampBase = dot( emissive, vec3( 1.0 ) ),
      lampTex = lampBase > 0.01 ? dot( totalEmissiveRadiance, vec3( 1.0 ) ) / lampBase : 1.0;
    totalEmissiveRadiance = totalEmissiveRadiance * ( lampL ? uLampOn.x : uLampOn.y ) * lampLit
        * ( 1.0 + uLampFx.y * exp( - lampRun * lampRun ) ) + uLampAmber * lampTex * ( lampL ? uLampFx.z : uLampFx.w );
  }
`;
// Adds to the material's existing shader without changing its original code. Returns null if the material is not a
// standard type; then only the overall on/off of glow() is left.
function patchLamp(mat, name, amber) {
  if (!mat?.isMeshStandardMaterial) return null;
  const u = {
    uLampOn: { value: new THREE.Vector4(1, 1, 1, 1) },
    uLampFx: { value: new THREE.Vector4(-1, 0, 0, 0) },
    uLampAmber: { value: amber },
  };
  const before = mat.onBeforeCompile;
  const key = Object.hasOwn(mat, 'customProgramCacheKey')
    ? mat.customProgramCacheKey.bind(mat)
    : () => before.toString();
  mat.onBeforeCompile = function (s, r) {
    before.call(this, s, r);
    Object.assign(s.uniforms, u);
    s.vertexShader =
      LAMP_VERT + s.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvLamp = aLamp;');
    const at = ['#include <emissivemap_fragment>', '#include <lights_fragment_begin>'].find((x) =>
      s.fragmentShader.includes(x),
    );
    if (at)
      s.fragmentShader =
        LAMP_FRAG + s.fragmentShader.replace(at, at.includes('emissive') ? at + LAMP_CODE : LAMP_CODE + '\n' + at);
  };
  mat.customProgramCacheKey = () => `lamp:${name}:${key()}`;
  mat.needsUpdate = true;
  return u;
}
const lampMeshes = (root, name) => {
  const out = [];
  root.traverse((o) => {
    if (o.isMesh && o.material?.name === name) out.push(o);
  });
  return out;
};
// Records for every lamp vertex its place in the lighting order (distance from the inner end) and its side; also
// returns the positions of the left and right lamps, used to place the light sources
function measureLamp(root, name) {
  const v = new THREE.Vector3();
  const sides = { 1: null, [-1]: null };
  const meshes = lampMeshes(root, name);
  const each = (fn) => {
    for (const m of meshes) {
      const p = m.geometry.attributes.position;
      for (let i = 0; i < p.count; i++) {
        v.fromBufferAttribute(p, i).applyMatrix4(m.matrixWorld);
        fn(v, m, i);
      }
    }
  };
  each((p) => {
    const k = p.x >= 0 ? 1 : -1;
    const s = (sides[k] ??= {
      tip: new THREE.Vector3(1e9, 0, 0),
      sum: new THREE.Vector3(),
      n: 0,
      far: 1e-6,
      box: new THREE.Box3(),
    });
    if (Math.abs(p.x) < Math.abs(s.tip.x)) s.tip.copy(p);
    s.sum.add(p);
    s.n++;
    s.box.expandByPoint(p);
  });
  each((p) => {
    const s = sides[p.x >= 0 ? 1 : -1];
    s.far = Math.max(s.far, p.distanceTo(s.tip));
  });
  for (const m of meshes)
    m.geometry.setAttribute(
      'aLamp',
      new THREE.BufferAttribute(new Float32Array(m.geometry.attributes.position.count * 2), 2),
    );
  each((p, m, i) => {
    const k = p.x >= 0 ? 1 : -1;
    const s = sides[k];
    m.geometry.attributes.aLamp.setXY(i, p.distanceTo(s.tip) / s.far, k);
  });
  for (const k of [1, -1]) if (sides[k]) sides[k].mid = sides[k].sum.divideScalar(sides[k].n);
  return { meshes, L: sides[1], R: sides[-1] };
}

// ---------- Ground glow ----------

// Splits the lamps into small emitters a few cm across and adds up how brightly each one lights every point on the
// ground. Four channels: DRLs, taillights, turn signals, puddle lights under the doors.
// Real light sources are not used for this: on the glossy floor they would show a "bulb reflection" that should not be
// there, and the shape would not look like a strip lamp either.
function emitters(root, name) {
  const cells = new Map();
  const a = new THREE.Vector3();
  const b = new THREE.Vector3();
  const c = new THREE.Vector3();
  const n = new THREE.Vector3();
  const mid = new THREE.Vector3();
  for (const m of lampMeshes(root, name)) {
    const p = m.geometry.attributes.position;
    const ix = m.geometry.index;
    const count = ix?.count ?? p.count;
    const at = (i) => (ix ? ix.getX(i) : i);
    for (let i = 0; i < count; i += 3) {
      a.fromBufferAttribute(p, at(i)).applyMatrix4(m.matrixWorld);
      b.fromBufferAttribute(p, at(i + 1)).applyMatrix4(m.matrixWorld);
      c.fromBufferAttribute(p, at(i + 2)).applyMatrix4(m.matrixWorld);
      mid.copy(a).add(b).add(c).divideScalar(3);
      n.crossVectors(b.sub(a), c.sub(a)).multiplyScalar(0.5);
      const area = n.length();
      if (area < 1e-9) continue;
      const k = [mid.x, mid.y, mid.z].map((v) => Math.round(v / 0.08)).join();
      const e = cells.get(k) ?? { p: new THREE.Vector3(), n: new THREE.Vector3(), area: 0 };
      e.p.addScaledVector(mid, area);
      e.n.add(n);
      e.area += area;
      cells.set(k, e);
    }
  }
  return [...cells.values()]
    .map((e) => ({ p: e.p.divideScalar(e.area), n: e.n.divideScalar(e.area), area: e.area }))
    .sort((x, y) => y.area - x.area)
    .slice(0, 48);
}
// Distance from the car's top-view outline, negative under the car
const outsideBy = (x, z) => {
  const f = CAR.footprint;
  let d = 1e9;
  let inside = false;
  for (let i = 0, j = f.length - 1; i < f.length; j = i++) {
    const [xi, zi] = f[i];
    const [xj, zj] = f[j];
    const dx = xi - xj;
    const dz = zi - zj;
    const k = clamp(((x - xj) * dx + (z - zj) * dz) / (dx * dx + dz * dz));
    d = Math.min(d, Math.hypot(x - xj - dx * k, z - zj - dz * k));
    if (zi > z !== zj > z && x < (dx * (z - zi)) / dz + xi) inside = !inside;
  }
  return inside ? -d : d;
};
function groundGlow(root, parent, front, rear) {
  const HX = 3;
  const z0 = rear - 2.6;
  const z1 = front + 2.8;
  const W = 96;
  const H = 160;
  const data = new Float32Array(W * H * 4);
  const w = new THREE.Vector3();
  const dir = new THREE.Vector3();
  // Outward: mainly the lamp normal; where a closed bar's normals cancel out, away from the car's center
  const src = ['M_light_drl', 'M_light_tail', 'M_light_turn'].map((n, ch) =>
    emitters(root, n).map((e) => {
      dir.set(Math.sign(e.p.x) * 0.35, -0.25, ch === 0 ? 0.9 : ch === 1 ? -0.9 : Math.sign(e.p.z) * 0.5).normalize();
      return { ...e, f: e.n.clone().multiplyScalar(0.8).add(dir).normalize() };
    }),
  );
  for (let j = 0; j < H; j++)
    for (let i = 0; i < W; i++) {
      const x = (((i + 0.5) / W) * 2 - 1) * HX;
      const z = z0 + ((j + 0.5) / H) * (z1 - z0);
      const o = (j * W + i) * 4;
      const out = outsideBy(x, z);
      const shade = smooth(-0.3, 0.12, out);
      const rim = smooth(HX, HX - 0.7, Math.abs(x)) * smooth(z0, z0 + 0.7, z) * smooth(z1, z1 - 0.7, z);
      if (!shade || !rim) continue;
      src.forEach((list, ch) => {
        let e = 0;
        for (const l of list) {
          w.set(x - l.p.x, -l.p.y, z - l.p.z);
          const d2 = w.lengthSq();
          const d = Math.sqrt(d2);
          const facing = (w.dot(l.f) / d + 0.25) / 1.25;
          if (facing > 0) e += (l.area * facing * l.p.y) / (d * d2);
        }
        data[o + ch] = e * shade * rim;
      });
      data[o + 3] = Math.exp(-(((Math.abs(x) - 1.36) / 0.36) ** 2) - ((z - 0.3) / 0.5) ** 2) * smooth(-0.02, 0.2, out);
    }
  const top = [0, 0, 0];
  const weight = src.map((list) => Math.min(1, list.reduce((n, l) => n + l.area, 0) / 0.05));
  for (let i = 0; i < data.length; i += 4) for (let c = 0; c < 3; c++) top[c] = Math.max(top[c], data[i + c]);
  // Normalize channels to their peak, then scale by emitting area (tiny mirror lamps light little ground); a uniform
  // sets strength
  const half = new Uint16Array(data.length);
  for (let i = 0; i < data.length; i++)
    half[i] = THREE.DataUtils.toHalfFloat(
      i % 4 < 3 && top[i % 4] > 0 ? (data[i] / top[i % 4]) * weight[i % 4] : data[i],
    );
  const map = new THREE.DataTexture(half, W, H, THREE.RGBAFormat, THREE.HalfFloatType);
  map.minFilter = map.magFilter = THREE.LinearFilter;
  map.needsUpdate = true;
  const u = {
    map: { value: map },
    uDrl: { value: new THREE.Color(0) },
    uTail: { value: new THREE.Color(0) },
    uTurn: { value: new THREE.Color(0) },
    uDoor: { value: new THREE.Vector2() },
  };
  const mat = new THREE.ShaderMaterial({
    name: 'ground_glow',
    uniforms: u,
    transparent: true,
    depthWrite: false,
    blending: THREE.CustomBlending,
    blendSrc: THREE.OneFactor,
    blendDst: THREE.OneFactor,
    blendSrcAlpha: THREE.ZeroFactor,
    blendDstAlpha: THREE.OneFactor,
    vertexShader: `
        varying vec2 vUv;
        varying float vX;
        void main() {
          vUv = uv;
          vX = position.x;
          gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );
        }
      `,
    fragmentShader: `
        uniform sampler2D map;
        uniform vec3 uDrl, uTail, uTurn;
        uniform vec2 uDoor;
        varying vec2 vUv;
        varying float vX;
        void main() {
          vec4 g = texture2D( map, vUv );
          gl_FragColor = vec4( uDrl * g.r + uTail * g.g + uTurn * ( 0.8 * g.r + 0.7 * g.g + g.b )
              + vec3( 0.86, 0.93, 1.0 ) * g.a * ( vX > 0.0 ? uDoor.x : uDoor.y ), 1.0 );
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
        }
      `,
  });
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute([-HX, 0, z0, HX, 0, z0, HX, 0, z1, -HX, 0, z1], 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute([0, 0, 1, 0, 1, 1, 0, 1], 2));
  g.setIndex([0, 2, 1, 0, 3, 2]);
  const mesh = new THREE.Mesh(g, mat);
  mesh.name = 'ground_glow';
  mesh.position.y = 0.004;
  mesh.renderOrder = 3;
  mesh.castShadow = mesh.receiveShadow = false;
  mesh.raycast = () => {};
  parent.add(mesh);
  mesh.updateMatrixWorld(true);
  mesh.matrixAutoUpdate = false;
  return u;
}

// ---------- Low-beam pattern ----------

// A low beam on a wall shows a sharp cutoff line: held flat on the left (oncoming traffic), raised on the right. Both
// axes are computed as angles, so the ground close to the car is not overexposed.
function beamTexture(half) {
  const W = 512;
  const cv = Object.assign(document.createElement('canvas'), { width: W, height: W });
  const g = cv.getContext('2d');
  const img = g.createImageData(W, W);
  const T = Math.tan(half);
  const deg = 180 / Math.PI;
  const srgb = (x) => 255 * (x <= 0.0031308 ? 12.92 * x : 1.055 * x ** (1 / 2.4) - 0.055);
  for (let j = 0; j < W; j++)
    for (let i = 0; i < W; i++) {
      // d < 0: below the cutoff line
      const h = Math.atan((((i + 0.5) / W) * 2 - 1) * T) * deg;
      const e = Math.atan((1 - ((j + 0.5) / W) * 2) * T) * deg;
      const cut = clamp(h * 1.0, 0, 1.1);
      const d = e - cut;
      const wide = 0.7 * Math.exp(-((h / 19) ** 2)) + 0.3 * Math.exp(-((h / 36) ** 2));
      const below = 1 / (1 + (Math.max(0, -d) / 4.5) ** 1.5);
      const spot = 0.9 * Math.exp(-(((h - 1.5) / 8) ** 2) - ((d + 1.6) / 1.9) ** 2);
      // foot: fades toward the near ground and is gone before the cone's edge, or the glossy floor would show a hard
      // line
      const edge = 1 - smooth(-0.35, 0.3, d);
      const haze = 0.012 * Math.exp(-Math.max(0, d) / 5) * wide;
      const foot = smooth(-34, -9, e);
      const k = clamp((edge * (0.62 * below * wide + 0.38 * spot) + haze) * foot);
      // A touch of blue-violet along the cutoff line, typical of projector headlights
      const blue = smooth(-0.5, 0.25, d) * edge;
      const o = (j * W + i) * 4;
      img.data[o] = srgb(k * (1 - 0.35 * blue));
      img.data[o + 1] = srgb(k * (1 - 0.22 * blue));
      img.data[o + 2] = srgb(clamp(k * (1 + 0.25 * blue)));
      img.data[o + 3] = 255;
    }
  g.putImageData(img, 0, 0);
  const t = new THREE.CanvasTexture(cv);
  t.colorSpace = THREE.SRGBColorSpace;
  t.generateMipmaps = false;
  t.minFilter = THREE.LinearFilter;
  return t;
}

// ---------- Assembly ----------

export function createLights(ctx, car) {
  const { state, scene, materials, bus } = ctx;
  const glow = (n, k) => materials.glow?.(n, k);
  // Taillight covers and reflectors: no glow by default, lit red when the taillights are on
  materials.tint?.('M_reflector', '#ff1512');
  glow('M_reflector', 0);
  // When the DRLs turn amber, they match the color of the other turn signals
  glow('M_light_turn', 1);
  const turnMat = materials.get?.('M_light_turn');
  const amber = turnMat?.emissive
    ? turnMat.emissive.clone().multiplyScalar(turnMat.emissiveIntensity)
    : new THREE.Color('#ff6a08').multiplyScalar(4);
  const spots = {};
  const lamps = {};
  for (const n of ['M_light_drl', 'M_light_low', 'M_light_tail']) {
    spots[n] = measureLamp(car.root, n);
    lamps[n] = patchLamp(materials.get?.(n), n, amber);
  }
  const body = new THREE.Box3();
  for (const o of [car.parts?.exterior, car.parts?.details]) if (o) body.expandByObject(o);
  const front = body.isEmpty() ? CAR.zFront : body.max.z;
  const rear = body.isEmpty() ? CAR.zRear : body.min.z;

  // The light sources and the ground glow form their own group, attached to the scene and not to the car. The car is
  // hidden temporarily while environment reflections are captured, and the car shadow treats every mesh under the car
  // node as an occluder: with the glow plane on the floor among them, the whole floor would turn black.
  const group = new THREE.Group();
  group.name = 'car_lights';
  scene.add(group);
  // Each light: the light object + day, its intensity at full brightness in daytime
  const rig = [];
  const place = (l, day, pos, at) => {
    l.intensity = 0;
    l.position.set(...pos);
    if (at) {
      l.target.position.set(...at);
      group.add(l.target);
      l.target.updateMatrixWorld(true);
    }
    group.add(l);
    l.updateMatrixWorld(true);
    const r = { l, day, k: 0 };
    rig.push(r);
    return r;
  };
  const spot = (color, day, range, angle, soft, pos, at) =>
    place(new THREE.SpotLight(color, 0, range, angle, soft, 2), day, pos, at);
  const point = (color, day, range, pos) => place(new THREE.PointLight(color, 0, range, 2), day, pos);

  const HALF = 0.72;
  const beam = beamTexture(HALF);
  const low = {};
  // Low beams: the source sits in the car's frontmost plane, or it would blow out its own bumper first
  for (const [s, k] of [
    ['L', 1],
    ['R', -1],
  ]) {
    const p = spots.M_light_low[s]?.mid ?? new THREE.Vector3(0.74 * k, 0.56, 0);
    const x = clamp(Math.abs(p.x), 0.4, 0.95) * k;
    low[s] = spot('#f4f7ff', 125, 17, HALF, 0.35, [x, p.y, front + 0.04], [x, p.y - 0.105, front + 10.04]);
    low[s].l.map = beam;
    low[s].l.shadow.camera.near = 0.02;
    low[s].l.shadow.camera.updateProjectionMatrix();
  }
  const floor = groundGlow(car.root, group, front, rear);
  // Interior light positions derive from the eye position, so they follow when hard points change
  const [ex, ey, ez] = CAR.eye.L;
  const foot = [ey - 0.45, ez + 0.86];
  // Ambient lighting: footwells under the dashboard on both sides, and between the seats; none reaches the showroom
  // floor
  const cabin = [
    point('#fff', 0.17, 0.49, [ex, ...foot]),
    point('#fff', 0.17, 0.49, [-ex, ...foot]),
    point('#fff', 0.13, 0.55, [0, ey - 0.2, ez - 0.3]),
  ];
  // Reading light, also used as the courtesy light when a door is open
  const dome = spot('#ffe3c4', 1.5, 1.08, 0.95, 0.9, [0, 1.085, ez + 0.1], [0, 0, ez]);

  // Small interior lamps: each gets its own copy of the material for separate control. The shader stays the same, so
  // nothing extra is compiled.
  const own = (mesh, over = {}) => {
    const src = mesh.material;
    const m = src.clone();
    m.onBeforeCompile = src.onBeforeCompile;
    m.customProgramCacheKey = src.customProgramCacheKey;
    Object.assign(m, over);
    mesh.material = m;
    return m;
  };
  const box = new THREE.Box3();
  const litMeshes = lampMeshes(car.root, 'M_btn_lit');
  const under = (o, re) => {
    while (o) {
      if (re.test(o.name)) return o;
      o = o.parent;
    }
    return null;
  };
  // Button icons: brighter while their function is on; the hazard button blinks along, and the start button pulses
  // slowly while it waits to be pressed
  const keyLit = {};
  for (const m of litMeshes) {
    const k = under(m, /^btn_[A-Za-z]+$/);
    if (k) (keyLit[k.name] ??= []).push(own(m));
  }
  // Reading light in the headliner
  let readingLamp = null;
  const readLit = [];
  for (const m of litMeshes) {
    box.setFromObject(m);
    if (box.min.y < 0.95 || under(m, /^btn_/)) continue;
    readLit.push(own(m));
    const c = box.getCenter(new THREE.Vector3());
    const s = box.getSize(new THREE.Vector3());
    readingLamp ??= { at: [c.x, c.y - 0.008, c.z], size: [s.x + 0.03, 0.03, s.z + 0.03] };
  }
  // Car name on the sill: lettering that uses the lit-icon material and glows white when the door opens (official press
  // photos 07, 14)
  const sillLit = litMeshes
    .filter((o) => {
      box.setFromObject(o);
      return box.max.y < 0.38 && box.max.x > 0.62;
    })
    .map((o) => own(o, { emissive: new THREE.Color('#dce8ff') }));
  // Red warning light at the rear end of the door: positioned from the rearmost red area of the door card and added as
  // a glowing plane, lit only while the door is open
  const doorLit = new THREE.MeshStandardMaterial({
    color: '#200000',
    emissive: '#ff1508',
    emissiveIntensity: 0,
    roughness: 0.4,
  });
  for (const s of ['L', 'R']) {
    const card = car.node('doorcard_' + s);
    const red = card?.children.find((o) => o.isMesh && o.material.name === 'M_int_accent');
    if (!red) continue;
    const p = red.geometry.attributes.position;
    const v = new THREE.Vector3();
    red.geometry.computeBoundingBox();
    const end = red.geometry.boundingBox.min.z;
    box.makeEmpty();
    for (let i = 0; i < p.count; i++) {
      v.fromBufferAttribute(p, i);
      if (v.z < end + 0.02) box.expandByPoint(v);
    }
    const c = box.getCenter(new THREE.Vector3());
    const z = box.getSize(new THREE.Vector3());
    if (end > -1.2 || z.x < 0.01 || z.y < 0.02 || z.x > 0.12) continue;
    const m = new THREE.Mesh(new THREE.PlaneGeometry(z.x * 0.8, z.y * 0.86), doorLit);
    m.name = 'door_lamp_' + s;
    m.rotation.y = Math.PI;
    m.position.set(c.x, c.y, end - 0.0008).applyMatrix4(red.matrix);
    card.add(m);
    m.updateMatrixWorld(true);
    m.matrixAutoUpdate = false;
  }

  // State values: each moves a little closer to its target every frame
  // The glow on the ground has the same color as the lamp
  const lampColor = (n, or) => {
    const c = new THREE.Color(or);
    const e = materials.get?.(n)?.emissive;
    if (e && Math.max(e.r, e.g, e.b) > 0) c.copy(e).multiplyScalar(1 / Math.max(e.r, e.g, e.b));
    return c;
  };
  const hue = new THREE.Color(state.get('ambientColor'));
  const hueTo = hue.clone();
  const WHITE = lampColor('M_light_drl', '#dfe9ff');
  const PURE = new THREE.Color(1, 1, 1);
  const RED = lampColor('M_light_tail', '#ff1c0c');
  const ORANGE = lampColor('M_light_turn', '#ff9010');
  let awake = false;
  let hello = 9;
  let drl = 0;
  let drlW = 0;
  let tail = 0;
  let tailW = 0;
  let lowOn = 0;
  let lowW = 0;
  let run = 9;
  let brake = 0;
  let blink = 0;
  let phase = 0;
  let turning = 0;
  let amb = 0;
  let court = 0;
  let courtHold = 0;
  let read = 0;
  let reading = false;
  let gain = 1;
  let icons = 0;
  let tinted = '';
  // Within 4 m of the car, the turn signals answer with one blink, then the DRLs light up from the inside out. At
  // screenshot viewpoints, in the free camera or when the lights are switched manually, they come on directly without
  // the show.
  const near = () => {
    const p = ctx.player?.pos ?? ctx.camera.position;
    const f = CAR.footprint;
    let d = 1e9;
    for (let i = 0, j = f.length - 1; i < f.length; j = i++) {
      const ax = f[j][0];
      const az = f[j][1];
      const dx = f[i][0] - ax;
      const dz = f[i][1] - az;
      const k = clamp(((p.x - ax) * dx + (p.z - az) * dz) / (dx * dx + dz * dz));
      d = Math.min(d, Math.hypot(p.x - ax - dx * k, p.z - az - dz * k));
    }
    return d;
  };
  const wake = (show) => {
    if (awake) return;
    awake = true;
    if (show) hello = 0;
    else {
      drlW = tailW = 1;
      drl = tail = state.get('headlights') === 'off' ? 0 : 1;
    }
  };
  state.on('headlights', ({ value }) => {
    if (value === 'low') run = 0;
    wake(false);
  });
  state.on('ambientColor', ({ value }) => hueTo.set(value));
  // The showroom is about to recapture reflections: go dark so the lamps are not baked in; the next update restores
  // them
  bus.on('world:relit', () => {
    for (const r of rig) r.l.intensity = 0;
    for (const k of ['uDrl', 'uTail', 'uTurn', 'uDoor']) floor[k].value.multiplyScalar(0);
    glow('M_ambient', 0);
  });

  const api = {
    blink: 0,
    rig,
    group,
    readingLamp,
    get awake() {
      return awake;
    },
    wake,
    // Reading light switch
    get reading() {
      return reading;
    },
    setReading(on) {
      reading = !!on;
    },
    update(dt, t) {
      const h = state.get('headlights');
      const mode = state.get('mode');
      const hazard = state.get('hazard');
      if (!awake) {
        if (ctx.freezeCamera || !['intro', 'walk'].includes(mode)) wake(false);
        else if (mode === 'walk' && near() < WELCOME_DIST) wake(true);
      }
      hello += dt;

      // DRLs, taillights, low beams: on = sweep from the inside out; off = quick fade, and the progress resets to zero
      // only after the fade is done
      const on = awake && h !== 'off';
      const lowWant = awake && h === 'low';
      const sweep = (w, lit, want, sec, wait = 0) =>
        want ? (wait > 0 ? w : Math.min(1, w + dt / sec)) : lit < 0.01 ? 0 : w;
      drl += ((on ? 1 : 0) - drl) * ease(dt, on ? 0.02 : 0.07);
      drlW = sweep(drlW, drl, on, 0.95, 0.3 - hello);
      tail += ((on ? 1 : 0) - tail) * ease(dt, on ? 0.02 : 0.07);
      tailW = sweep(tailW, tail, on, 0.7, 0.55 - hello);
      lowOn += ((lowWant ? 1 : 0) - lowOn) * ease(dt, lowWant ? 0.02 : 0.06);
      lowW = sweep(lowW, lowOn, lowWant, 0.55);
      run += dt;
      brake += ((car.braking ? 1 : 0) - brake) * ease(dt, 0.03);

      // Turn signals: a short fade both on and off, like a filament, not a hard switch
      phase = hazard ? phase + (dt * PER_MIN) / 60 : 0;
      const lit = (hazard && phase % 1 < 0.52) || (hello > 0.02 && hello < 0.24);
      blink += ((lit ? 1 : 0) - blink) * ease(dt, lit ? 0.035 : 0.06);
      if (blink < 0.002) blink = 0;
      turning += ((hazard ? 1 : 0) - turning) * ease(dt, 0.06);
      api.blink = blink;

      glow('M_light_drl', drl);
      glow('M_light_low', lowOn);
      glow('M_light_tail', tail);
      glow('M_reflector', tail * (0.035 + 0.09 * brake));
      glow('M_light_brake', brake);
      glow('M_light_turn', blink);
      const D = lamps.M_light_drl;
      const T = lamps.M_light_tail;
      const B = lamps.M_light_low;
      const wave = run < 0.9 ? -0.15 + run * 1.7 : -1;
      // On the real car the DRLs double as turn signals: with the hazard lights on, white gives way to amber
      if (D) {
        const k = 1 - 0.96 * turning;
        D.uLampOn.value.set(k, k, drlW, drlW);
        D.uLampFx.value.set(wave, run < 0.9 ? 0.9 : 0, blink, blink);
      }
      if (T) {
        const k = (1 - blink) * (1 + 0.9 * brake);
        T.uLampOn.value.set(k, k, tailW, tailW);
        T.uLampFx.value.set(-1, 0, blink * 0.8, blink * 0.8);
      }
      if (B) B.uLampOn.value.set(1, 1, lowW, lowW);

      // Cabin: the courtesy and puddle lights are on while a door is open; with the engine off they stay on for three
      // seconds after it closes, then fade slowly
      const oL = car.doorAmount('L');
      const oR = car.doorAmount('R');
      const open = Math.max(oL, oR) > 0.02;
      courtHold = open ? 3 : Math.max(0, courtHold - dt);
      const courtWant = open ? 1 : courtHold > 0 && state.get('engine') === 'off' ? 1 : 0;
      court += (courtWant - court) * ease(dt, courtWant ? 0.22 : 0.55);
      materials.setCabinOpen?.(smooth(0.03, 0.6, Math.max(oL, oR)));
      read += ((reading ? 1 : 0) - read) * ease(dt, 0.09);
      amb += ((state.get('ambient') ? 1 : 0) - amb) * ease(dt, 0.3);
      hue.lerp(hueTo, ease(dt, 0.18));
      const css = '#' + hue.getHexString();
      if (css !== tinted) materials.tint?.('M_ambient', (tinted = css));
      glow('M_ambient', amb);
      icons += ((state.get('engine') !== 'off' || open || mode === 'seated' ? 1 : 0.35) - icons) * ease(dt, 0.25);
      glow('M_btn_lit', icons);
      const lib = materials.get?.('M_btn_lit')?.emissiveIntensity ?? 1;
      const eng = state.get('engine');
      const wait = mode === 'seated' && state.get('seat') === 'L' && eng === 'off';
      const level = {
        btn_start: wait ? 1.25 + 0.75 * Math.sin(t * 3.2) : eng === 'starting' ? 0.6 : 1.3,
        btn_hazard: hazard || blink ? 0.5 + 2.2 * blink : 0.8,
        btn_ambient: 0.75 + 1.1 * amb,
        btn_wing: state.get('wing') ? 1.9 : 0.8,
        btn_lights: h === 'low' ? 1.9 : h === 'drl' ? 1.1 : 0.7,
        btn_P: eng === 'off' ? 0.8 : 2,
      };
      for (const n in keyLit) for (const m of keyLit[n]) m.emissiveIntensity = lib * (level[n] ?? 0.8);
      const lampK = Math.max(court * 0.6, read);
      for (const m of readLit) m.emissiveIntensity = 0.12 + 4.5 * lampK;
      for (const m of sillLit) m.emissiveIntensity = 2.4 * court;
      doorLit.emissiveIntensity = 3.2 * court;

      gain += ((state.get('mood') === 'night' ? NIGHT_GAIN : 1) - gain) * ease(dt, 0.6);
      // The two lamp sections light up in turn, so the light on the ground also comes in two steps
      const step = 0.45 * smooth(0, 0.35, lowW) + 0.55 * smooth(0.5, 0.9, lowW);
      low.L.k = low.R.k = lowOn * step;
      const G = 0.036 * (1 + (gain - 1) * 1.3);
      floor.uDrl.value.copy(WHITE).multiplyScalar(G * drl * drlW * (1 - turning));
      floor.uTail.value.copy(RED).multiplyScalar(G * (tail * tailW * (1 - blink) * (0.9 + 1.5 * brake) + brake * 0.4));
      floor.uTurn.value.copy(ORANGE).multiplyScalar(G * 1.7 * blink);
      floor.uDoor.value.set(court * smooth(0.02, 0.3, oL), court * smooth(0.02, 0.3, oR)).multiplyScalar(G * 3.4);
      // Mix in a little white: purely colored light looks dull on the dark interior
      for (const c of cabin) {
        c.k = amb;
        c.l.color.copy(hue).lerp(PURE, 0.08);
      }
      dome.k = lampK;
      for (const r of rig) r.l.intensity = r.day * r.k * gain;
    },
  };
  // Everything is off until the first frame update
  for (const n of ['M_light_drl', 'M_light_low', 'M_light_tail', 'M_light_brake', 'M_light_turn', 'M_ambient'])
    glow(n, 0);
  return api;
}
