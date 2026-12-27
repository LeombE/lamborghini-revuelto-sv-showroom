// Atmosphere: light shafts and a very thin haze. The bake has already worked out how bright each half-meter cell of the
// room is (light from the sky, sun shafts, night lights). This module accumulates that along the view ray into a very
// small texture (160×90, 4 channels = brightness accumulated up to 3, 8, 16 and 27 m), and the walls and floor look it
// up at their own distance. The haze is soft by nature, so a small texture is enough and there is no noise; the cost
// per frame is negligible.
import * as THREE from 'three';
import { ROOM } from './layout.js';
export const AIR_GLSL = /* glsl */ `
  // x on/off, y vertical offset (first half: main camera, second half: reflection camera), z attenuation
  uniform sampler2D uAir;
  uniform vec4 uAirP;
  uniform vec3 uAirDay, uAirNight;
  varying vec4 vClip;
  vec3 addAir(vec3 c, vec3 wp) {
    if (uAirP.x == 0.0) return c;
    float d = distance(cameraPosition, wp);
    vec2 uv = clamp(vClip.xy / vClip.w * 0.5 + 0.5, vec2(0.004, 0.008), vec2(0.996, 0.992));
    vec4 a = texture2D(uAir, vec2(uv.x, uv.y * 0.5 + uAirP.y));
    float v = d < 3.0 ? a.x * d / 3.0 : d < 8.0 ? mix(a.x, a.y, (d - 3.0) / 5.0) : d < 16.0
        ? mix(a.y, a.z, (d - 8.0) / 8.0) : mix(a.z, a.w, min(1.0, (d - 16.0) / 11.0));
    return c * exp(-d * uAirP.z) + v * mix(uAirDay, uAirNight, uAirP.w);
  }
`;
export function createAir(ctx, shared, bakeMax) {
  const gl = ctx.renderer.three;
  const W = 160;
  const H = 90;
  const rt = new THREE.WebGLRenderTarget(W, H * 2, {
    type: THREE.HalfFloatType,
    depthBuffer: false,
    minFilter: THREE.LinearFilter,
    magFilter: THREE.LinearFilter,
  });
  const inv = new THREE.Matrix4();
  const tri = new THREE.BufferGeometry();
  tri.setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3));
  Object.assign(shared, {
    uAir: { value: rt.texture },
    uAirP: { value: new THREE.Vector4(0, 0, 0.0045, 0) },
    uAirDay: { value: new THREE.Color(0.97, 1.0, 1.04) },
    uAirNight: { value: new THREE.Color(1.08, 1.0, 0.86) },
  });
  const mat = new THREE.ShaderMaterial({
    name: 'showroom_air',
    depthTest: false,
    depthWrite: false,
    toneMapped: false,
    uniforms: {
      uVol: shared.uVol,
      uConc: shared.uConc,
      uMood: shared.uMood,
      uSunDir: shared.uSunDir,
      uInv: { value: inv },
      uEye: { value: new THREE.Vector3() },
      uK: { value: new THREE.Vector4(0.0105, 1.7, 0.34, bakeMax) },
    },
    vertexShader: `
      varying vec2 vUv;
      void main() { vUv = position.xy; gl_Position = vec4(position.xy, 0.0, 1.0); }
    `,
    fragmentShader: /* glsl */ `
      // uK: x density, y sun shafts, z ambient, w maximum of the volume data
      varying vec2 vUv;
      uniform sampler3D uVol;
      uniform sampler2D uConc;
      uniform vec4 uMood, uK;
      uniform vec3 uSunDir, uEye;
      uniform mat4 uInv;
      void main() {
        vec4 q = uInv * vec4(vUv, 1.0, 1.0);
        vec3 rd = normalize(q.xyz / q.w - uEye),
          box = vec3(${(ROOM.x * 2).toFixed(1)}, ${ROOM.h.toFixed(1)}, ${(ROOM.z * 2).toFixed(1)});
        float c = dot(rd, uSunDir) * 0.5 + 0.5, ph = 0.55 + 0.85 * c * c * c * c, s = 0.0, t = 0.0;
        vec4 o = vec4(0.0);
        for (int i = 0; i < 44; i++) {
          float dt = i < 8 ? 0.375 : i < 18 ? 0.5 : i < 31 ? 0.61538 : 0.84615;
          vec3 p = uEye + rd * (t + dt * 0.5);
          t += dt;
          vec3 u = p / box + vec3(0.5, 0.0, 0.5);
          vec4 v = textureLod(uVol, clamp(u, 0.0, 1.0), 0.0);
          v *= v * uK.w;
          float inR = step(-0.02, u.y) * step(abs(u.x - 0.5), 0.52) * step(abs(u.z - 0.5), 0.52);
          float n = textureLod(uConc, p.xz * 0.045 + vec2(p.y * 0.07 + uMood.w * 0.006, uMood.w * 0.004), 5.0).r
              + textureLod(uConc, p.zx * 0.13 + vec2(p.y * 0.17 - uMood.w * 0.011, 0.37), 4.0).r - 1.0;
          s += dt * inR * max(0.0, 0.85 + n * 3.2) * (0.42 + 1.25 * exp(-max(p.y, 0.0) * 0.85))
              * (v.r * uMood.x * uK.z + v.g * uMood.y * uK.y * ph + v.b * uMood.z * uK.z * 1.6);
          if (i == 7) o.x = s;
          else if (i == 17) o.y = s;
          else if (i == 30) o.z = s;
        }
        o.w = s;
        gl_FragColor = o * uK.x;
      }
    `,
  });
  const quad = new THREE.Mesh(tri, mat);
  const scene = new THREE.Scene();
  const flat = new THREE.Camera();
  quad.frustumCulled = false;
  scene.add(quad);
  let on = true;
  return {
    set enabled(v) {
      on = v;
    },
    get enabled() {
      return on;
    },
    // slot 0 = main camera, 1 = reflection camera
    render(cam, slot) {
      if (!on) return;
      const prev = gl.getRenderTarget();
      const ac = gl.autoClear;
      mat.uniforms.uEye.value.setFromMatrixPosition(cam.matrixWorld);
      inv.multiplyMatrices(cam.matrixWorld, cam.projectionMatrixInverse);
      rt.viewport.set(0, slot * H, W, H);
      gl.autoClear = false;
      gl.setRenderTarget(rt);
      gl.render(scene, flat);
      gl.autoClear = ac;
      gl.setRenderTarget(prev);
    },
    // Called before drawing each mesh that uses the haze: the main camera and the reflection camera each use their own,
    // and it is off while capturing environment reflections
    select(cam, mirror) {
      const p = shared.uAirP.value;
      p.x = on && (cam === ctx.camera || cam === mirror) ? 1 : 0;
      p.y = cam === mirror ? 0.5 : 0;
      p.w = shared.uMood.value.z;
    },
  };
}
