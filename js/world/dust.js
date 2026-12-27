// Dust floating in the light: a few hundred very faint specks that are visible only where there is light (brightness is
// read from the baked light volume), drifting slowly up and down. The specks wrap around the camera, so they are there
// wherever you go, yet only this many are ever drawn.
import * as THREE from 'three';
import { ROOM } from './layout.js';
export function createDust(ctx, group, shared, bakeMax, count = 520) {
  const R = [9, 4.2, 9];
  const p = new Float32Array(count * 3);
  const s = new Float32Array(count * 2);
  let q = 5;
  const rnd = () => {
    q = (Math.imul(q, 1664525) + 1013904223) >>> 0;
    return q / 4294967296;
  };
  for (let i = 0; i < count; i++) {
    p.set([rnd() * R[0], rnd() * R[1], rnd() * R[2]], i * 3);
    s.set([rnd(), rnd()], i * 2);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(p, 3));
  g.setAttribute('aS', new THREE.BufferAttribute(s, 2));
  const m = new THREE.ShaderMaterial({
    name: 'showroom_dust',
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    toneMapped: false,
    uniforms: { uVol: shared.uVol, uMood: shared.uMood, uH: { value: 1 }, uK: { value: 0 } },
    vertexShader: /* glsl */ `
      attribute vec2 aS;
      uniform sampler3D uVol;
      uniform vec4 uMood;
      uniform float uH, uK;
      varying float vA;
      void main() {
        const vec3 R = vec3(${R.map((v) => v.toFixed(1)).join(', ')});
        float t = uMood.w, a = aS.x * 6.2831853;
        vec3 c = vec3(cameraPosition.x, 1.9, cameraPosition.z) - R * 0.5;
        vec3 w = position + vec3(sin(t * 0.11 + a) * 0.5 + t * 0.018, sin(t * 0.07 + a * 3.0) * 0.35 - t * 0.012,
            cos(t * 0.09 + a * 2.0) * 0.5);
        w = c + mod(w - c, R);
        vec3 u = w / vec3(${(ROOM.x * 2).toFixed(1)}, ${ROOM.h.toFixed(1)}, ${(ROOM.z * 2).toFixed(1)})
            + vec3(0.5, 0.0, 0.5);
        vec4 v = textureLod(uVol, clamp(u, 0.0, 1.0), 0.0);
        v *= v * ${bakeMax.toFixed(5)};
        vec4 mv = viewMatrix * vec4(w, 1.0);
        float d = -mv.z;
        gl_Position = projectionMatrix * mv;
        float px = uH * (0.0011 + 0.0016 * aS.y * aS.y) / max(d, 0.1), size = max(px, 1.6);
        gl_PointSize = size;
        float edge = min(min(w.x - c.x, c.x + R.x - w.x), min(w.z - c.z, c.z + R.z - w.z)),
          inR = step(0.0, u.y) * step(abs(u.x - 0.5), 0.5) * step(abs(u.z - 0.5), 0.5);
        vA = uK * inR * (v.g * uMood.y * 0.55 + v.r * uMood.x * 0.10 + v.b * uMood.z * 0.30)
            * min(1.0, px * px / (size * size)) * smoothstep(0.35, 0.9, d) * smoothstep(0.0, 1.2, edge)
            * (0.5 + 0.5 * sin(t * (0.5 + aS.y) + a * 5.0) * 0.6 + 0.2);
      }
    `,
    fragmentShader: `
        varying float vA;
        void main() {
          vec2 q = gl_PointCoord * 2.0 - 1.0;
          float a = max(0.0, 1.0 - dot(q, q));
          gl_FragColor = vec4(vec3(1.0, 0.98, 0.95) * vA * a * a, 1.0);
        }
      `,
  });
  const o = new THREE.Points(g, m);
  const size = new THREE.Vector2();
  o.name = 'dust';
  o.frustumCulled = false;
  o.matrixAutoUpdate = false;
  o.renderOrder = 5;
  group.add(o);
  o.onBeforeRender = (r, sc, cam) => {
    m.uniforms.uK.value = cam === ctx.camera ? 1 : 0;
    m.uniforms.uH.value = ctx.renderer.three.getDrawingBufferSize(size).y * cam.projectionMatrix.elements[5] * 0.5;
  };
  return o;
}
