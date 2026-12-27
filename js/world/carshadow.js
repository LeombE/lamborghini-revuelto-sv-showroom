// The car's shadow on the floor. The car hardly ever moves, so instead of a per-frame shadow map, one careful map is
// computed on the floor plane:
//   R = how much key light (a sun with an angular radius) arrives → crisp near the tires, naturally softer farther out
//   G = share of the daytime ambient light (skylight + light slots + bounce) that gets past the car → the soft dark
//   area under it
//   B = the same for the night lights
// Method: first render the car into a "height map" (the lowest and highest point in each cell), then cast rays outward
// from every point on the floor to see whether they pass through the car.
// Each frame computes only a small part; it converges in a dozen or so frames and costs nothing after that. It is only
// recomputed when the doors, rear wing or steering wheel move. Every quality level uses it, so the car looks grounded
// even at low quality.
import * as THREE from 'three';
import { CAR } from '../config.js';
import { OCULUS, SUN, SUN_RADIUS, ROOM, ROOF } from './layout.js';
const INSIDE =
  /^M_(alcantara|leather|leather_light|stitch|int_|belt|carpet|ambient|btn|start_red|screen|mirror$|headliner)/;
const CLEAR = /^M_(glass|glass_tint|lens)$/;
export const isInterior = (m) => INSIDE.test(m?.name ?? '');
const BOX = { x: 1.75, z: 2.95 }; // Half width and half length covered by the height map (must fit the open doors)
export function createCarShadow(ctx, uniforms) {
  const gl = ctx.renderer.three;
  const RECT = [-4.6, -5.6, 9.2, 11.2];
  const proxies = [];
  const scene = new THREE.Scene();
  const flat = new THREE.Camera();
  scene.matrixWorldAutoUpdate = false;
  let height = null;
  let acc = null;
  let passes = 0;
  let target = 0;
  let cfg = null;
  let ready = false;
  let stale = false;
  let moving = false;
  // Height map: drawn in one pass; max blending yields both -(lowest point) and the highest point
  const hm = new THREE.ShaderMaterial({
    name: 'showroom_carheight',
    side: THREE.DoubleSide,
    depthTest: false,
    depthWrite: false,
    toneMapped: false,
    transparent: true,
    blending: THREE.CustomBlending,
    blendEquation: THREE.MaxEquation,
    blendSrc: THREE.OneFactor,
    blendDst: THREE.OneFactor,
    blendEquationAlpha: THREE.MaxEquation,
    blendSrcAlpha: THREE.OneFactor,
    blendDstAlpha: THREE.OneFactor,
    vertexShader: `
      varying float y;
      void main() {
        vec4 w = modelMatrix * vec4(position, 1.0);
        y = w.y;
        gl_Position = vec4(w.x / ${BOX.x.toFixed(2)}, w.z / ${BOX.z.toFixed(2)}, 0.0, 1.0);
      }
    `,
    fragmentShader: `
      varying float y;
      void main() { gl_FragColor = vec4(-y, y, 0.0, 0.0); }
    `,
  });
  const q = OCULUS;
  const area =
    Math.abs(
      q.reduce((s, a, i) => {
        const b = q[(i + 1) % 4];
        return s + a[0] * b[1] - b[0] * a[1];
      }, 0),
    ) / 2;
  const V3 = (a) => new THREE.Vector2(...a);
  const sm = new THREE.ShaderMaterial({
    name: 'showroom_carshadow',
    depthTest: false,
    depthWrite: false,
    toneMapped: false,
    transparent: true,
    blending: THREE.NormalBlending,
    defines: { STEPS: 12, NS: 4, NO: 6, NC: 8, NR: 6 },
    uniforms: {
      tH: { value: null },
      uTop: { value: 1.3 },
      uK: { value: new THREE.Vector2() },
      uQ: { value: q.map(V3) },
    },
    vertexShader: `
      varying vec2 vP;
      void main() { vP = position.xy * 0.5 + 0.5; gl_Position = vec4(position.xy, 0.0, 1.0); }
    `,
    fragmentShader: /* glsl */ `
      varying vec2 vP;
      uniform sampler2D tH;
      uniform float uTop;
      uniform vec2 uK, uQ[4];
      const vec3 SUN = vec3(${SUN.map((v) => v.toFixed(6)).join(', ')});
      const vec2 HB = vec2(${BOX.x.toFixed(2)}, ${BOX.z.toFixed(2)});
      vec2 r2(float i) { return fract(vec2(0.7548776662, 0.5698402910) * i); }
      // Whether a ray hits the car: sample heights follow a square law, so steps are denser near the floor
      float vis(vec3 o, vec3 d, float j) {
        vec3 iv = 1.0 / d,
          a = (vec3(-HB.x, 0.0, -HB.y) - o) * iv,
          b = (vec3(HB.x, uTop, HB.y) - o) * iv,
          lo = min(a, b),
          hi = max(a, b);
        float t0 = max(max(lo.x, lo.z), 0.0), t1 = min(min(hi.x, hi.z), hi.y);
        if (t0 >= t1) return 1.0;
        float p = t0;
        for (int i = 0; i < STEPS; i++) {
          float k = (float(i) + j) / float(STEPS), t = t0 + (t1 - t0) * k * mix(k, 1.0, step(0.02, t0));
          vec3 x = o + d * t;
          vec2 h = textureLod(tH, x.xz / HB * 0.5 + 0.5, 0.0).rg;
          float y0 = o.y + d.y * p - 0.006, y1 = x.y + 0.006;
          if (y1 > -h.x && y0 < h.y) return 0.0;
          p = t;
        }
        return 1.0;
      }
      void main() {
        vec3 o = vec3(vP.x * ${RECT[2].toFixed(2)} + ${RECT[0].toFixed(2)}, 0.004, vP.y * ${RECT[3].toFixed(2)}
            + ${RECT[1].toFixed(2)});
        vec2 px = floor(gl_FragCoord.xy);
        float n = fract(52.9829189 * fract(dot(px, vec2(0.06711056, 0.00583715))) + uK.x * 0.61803399),
          n2 = fract(n * 7.13 + dot(px, vec2(0.754877, 0.569840)));
        vec2 cp = vec2(n, n2);
        vec3 t = normalize(cross(SUN, vec3(0.0, 1.0, 0.0))), b = cross(SUN, t);
        float s = 0.0, da = 0.0, dv = 0.0, na = 0.0, nv = 0.0;
        for (int i = 0; i < NS; i++) {
          vec2 u = fract(cp + r2(float(i) + uK.x * float(NS)));
          float r = sqrt(u.x) * ${SUN_RADIUS.toFixed(4)}, a = u.y * 6.2831853;
          s += vis(o, normalize(SUN + t * r * cos(a) + b * r * sin(a)), fract(u.x * 9.7 + u.y));
        }
        // Skylight: sample points across its area
        for (int i = 0; i < NO; i++) {
          vec2 u = fract(cp.yx + r2(float(i) + uK.x * float(NO) + 40.0));
          vec2 p = mix(mix(uQ[0], uQ[1], u.x), mix(uQ[3], uQ[2], u.x), u.y);
          vec3 d = vec3(p.x, ${ROOM.h.toFixed(2)}, p.y) - o;
          float d2 = dot(d, d);
          d /= sqrt(d2);
          float w = 0.94 * d.y * d.y / d2 * ${(area / Math.PI / 1).toFixed(4)} / float(NO),
            v = vis(o, d, fract(u.x * 7.3 + u.y));
          da += w;
          dv += w * v;
        }
        // Other directions: light bounced off the walls and ceiling, plus the light slots all around
        for (int i = 0; i < NC; i++) {
          vec2 u = fract(cp + r2(float(i) + uK.x * float(NC) + 90.0));
          float r = sqrt(u.x), a = u.y * 6.2831853;
          vec3 d = vec3(r * cos(a), sqrt(1.0 - u.x) + 1e-3, r * sin(a)),
            k = (vec3(sign(d.x) * 11.0, 6.0, sign(d.z) * 12.0) - o) / d;
          float tm = min(k.x, k.z), y = o.y + d.y * min(tm, k.y);
          bool top = k.y < tm;
          vec2 hp = o.xz + d.xz * k.y;
          float inO = 0.0;
          if (top) {
            float side = 1.0;
            for (int e = 0; e < 4; e++) {
              vec2 A = uQ[e], B = uQ[(e + 1) % 4];
              side = min(side, sign((B.x - A.x) * (hp.y - A.y) - (B.y - A.y) * (hp.x - A.x)));
            }
            inO = max(side, 0.0);
          }
          float slot = top && (hp.x < ${ROOF.x0.toFixed(2)} || hp.x > ${ROOF.x1.toFixed(2)} || hp.y
              < ${ROOF.z0.toFixed(2)} || hp.y > ${ROOF.z1.toFixed(2)}) ? 1.0 : 0.0,
            wd = (top ? mix(0.02, 2.4, slot) : 0.05 + 0.20 * smoothstep(1.5, 5.5, y)) * (1.0 - inO) / float(NC),
            wn = 0.045 * (1.0 - inO) / float(NC),
            v = vis(o, d, fract(u.x * 5.1 + u.y));
          da += wd;
          dv += wd * v;
          na += wn;
          nv += wn * v;
        }
        // Night: the light strip around the skylight
        for (int i = 0; i < NR; i++) {
          float u = fract(cp.y + (float(i) + uK.x * float(NR)) * 0.61803399) * 4.0;
          int e = int(u);
          vec2 A = uQ[e], B = uQ[(e + 1) % 4], p = mix(A, B, fract(u));
          vec3 d = vec3(p.x, ${ROOM.h.toFixed(2)}, p.y) - o;
          float d2 = dot(d, d);
          d /= sqrt(d2);
          float w = 1.58 * distance(A, B) * 4.0 / 3.1415927 * d.y * d.y / d2 / float(NR),
            v = vis(o, d, fract(u * 3.7));
          na += w;
          nv += w * v;
        }
        gl_FragColor = vec4(s / float(NS), dv / max(da, 1e-5), nv / max(na, 1e-6), uK.y);
      }
    `,
  });
  const tri = new THREE.BufferGeometry();
  tri.setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3));
  const quad = new THREE.Mesh(tri, sm);
  const qs = new THREE.Scene();
  quad.frustumCulled = false;
  qs.add(quad);
  uniforms.uCarRect.value.set(...RECT);
  const collect = () => {
    ctx.car.root.updateMatrixWorld(true);
    ctx.car.root.traverse((o) => {
      const m = Array.isArray(o.material) ? o.material[0] : o.material;
      if (!o.isMesh || !m || /^hit_/.test(o.name) || CLEAR.test(m.name) || isInterior(m)) return;
      const p = new THREE.Mesh(o.geometry, hm);
      p.matrixAutoUpdate = p.matrixWorldAutoUpdate = false;
      p.frustumCulled = false;
      p.userData.src = o;
      proxies.push(p);
      scene.add(p);
    });
  };
  const shoot = () => {
    ctx.car.root.updateMatrixWorld(true);
    for (const p of proxies) {
      p.matrixWorld.copy(p.userData.src.matrixWorld);
      let v = true;
      for (let o = p.userData.src; o && o !== ctx.car.root; o = o.parent) v &&= o.visible;
      p.visible = v;
    }
    const c = new THREE.Color();
    const a = gl.getClearAlpha();
    gl.getClearColor(c);
    gl.setClearColor(new THREE.Color(-100, -100, -100), 1);
    gl.setRenderTarget(height);
    gl.clear();
    const ac = gl.autoClear;
    gl.autoClear = false;
    gl.render(scene, flat);
    gl.autoClear = ac;
    gl.setClearColor(c, a);
    sm.uniforms.uTop.value =
      ctx.car.doorAmount?.('L') > 0.02 || ctx.car.doorAmount?.('R') > 0.02 ? 1.98 : CAR.height + 0.16;
  };
  const pass = (k, mix) => {
    sm.uniforms.uK.value.set(k, mix);
    const ac = gl.autoClear;
    gl.autoClear = false;
    gl.setRenderTarget(acc);
    gl.render(qs, flat);
    gl.autoClear = ac;
  };
  return {
    get ready() {
      return ready;
    },
    // cfg: { w, h = output size, map = height map width, passes = total passes, live = update in real time while the
    // doors move }
    setQuality(c) {
      cfg = c;
      height?.dispose();
      acc?.dispose();
      const opt = {
        depthBuffer: false,
        minFilter: THREE.LinearFilter,
        magFilter: THREE.LinearFilter,
        generateMipmaps: false,
      };
      height = new THREE.WebGLRenderTarget(c.map, Math.round((c.map * BOX.z) / BOX.x), {
        ...opt,
        type: THREE.HalfFloatType,
        minFilter: THREE.NearestFilter,
        magFilter: THREE.NearestFilter,
      });
      acc = new THREE.WebGLRenderTarget(c.w, c.h, { ...opt, type: THREE.HalfFloatType });
      sm.uniforms.tH.value = height.texture;
      uniforms.uCarShadow.value = acc.texture;
      Object.assign(sm.defines, c.defines);
      sm.needsUpdate = true;
      ready = false;
      if (ctx.car) this.refresh();
    },
    move(on) {
      moving = on;
      stale = true;
    },
    // Finish the whole computation now (used at startup and when the quality level changes)
    refresh() {
      if (!proxies.length) collect();
      const prev = gl.getRenderTarget();
      shoot();
      for (let i = 0; i < cfg.passes; i++) pass(i, 1 / (i + 1));
      gl.setRenderTarget(prev);
      ready = true;
      passes = target = cfg.passes;
      stale = false;
    },
    update() {
      if (!ready) return this.refresh();
      const prev = gl.getRenderTarget();
      // Moving: redraw the height map every frame and blend new into old for a smooth shadow; levels without live
      // updates wait until it stops
      if (stale) {
        if (moving && !cfg.live) return;
        shoot();
        if (moving) {
          pass(Math.floor(Math.random() * 512), 0.35);
          gl.setRenderTarget(prev);
          return;
        }
        stale = false;
        if (!cfg.live) {
          gl.setRenderTarget(prev);
          return this.refresh();
        }
        passes = 0;
        target = cfg.passes;
      }
      if (passes < target) {
        for (let i = 0; i < 2 && passes < target; i++) {
          pass(passes + 7, Math.max(1 / (passes + 3), 1 / target));
          passes++;
        }
        gl.setRenderTarget(prev);
      }
    },
  };
}
