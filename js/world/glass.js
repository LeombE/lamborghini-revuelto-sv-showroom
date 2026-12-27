// The two things overhead: the glass of the skylight and of the light slots around the room (thin clouds by day, almost
// black at night), and the light strip that runs around the skylight.
import * as THREE from 'three';
import { ROOM, ROOF, OCULUS } from './layout.js';
const pos = (p) => {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
  return g;
};
const f = (v) => v.toFixed(3);

export function createSky(shared) {
  const p = [];
  const { x, z, top } = ROOM;
  const { x0, x1, z0, z1 } = ROOF;
  const quad = (a, b, c, d) => [a, b, c, a, c, d].forEach(([u, v]) => p.push(u, top - 0.001, v));
  quad(...OCULUS);
  quad([-x, -z], [x0, -z], [x0, z], [-x, z]);
  quad([x1, -z], [x, -z], [x, z], [x1, z]);
  quad([x0, -z], [x1, -z], [x1, z0], [x0, z0]);
  quad([x0, z1], [x1, z1], [x1, z], [x0, z]);
  const slope = (OCULUS[1][1] - OCULUS[0][1]) / (OCULUS[1][0] - OCULUS[0][0]);
  return [
    pos(p),
    new THREE.ShaderMaterial({
      name: 'showroom_sky',
      uniforms: { uConc: shared.uConc, uMood: shared.uMood },
      vertexShader: `
          varying vec3 w;
          void main() {
            w = position;
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          }
        `,
      fragmentShader: /* glsl */ `
        varying vec3 w;
        uniform sampler2D uConc;
        uniform vec4 uMood;
        // Window frame
        float bar(float x, float s, float hw, float fw) {
          float d = abs(fract(x / s + 0.5) - 0.5) * s;
          return clamp((hw - d) / max(fw, 1e-4) + 0.5, 0.0, 1.0) * min(1.0, 2.0 * hw / max(fw, 1e-4));
        }
        void main() {
          bool side = w.x < ${f(x0)} || w.x > ${f(x1)}, oc = !side && w.z > ${f(z0)} && w.z < ${f(z1)};
          vec3 rd = normalize(w - cameraPosition);
          // Clouds: reuse the low frequencies of the concrete texture
          vec2 p = rd.xz / max(rd.y, 0.12) * 0.05 + vec2(uMood.w * 0.0007, 0.0);
          float c = texture2D(uConc, p, 3.0).r * 0.6 + texture2D(uConc, p * 2.3 + 0.4, 3.0).r * 0.4,
            fw = length(fwidth(w.xz)) * 0.7;
          float k = oc
              ? max(bar(w.x - ${f(OCULUS[0][0])}, 1.7, 0.03, fw), bar(w.z - w.x * ${f(slope)} - 0.5, 2.45, 0.03, fw))
              : side ? bar(w.z, 2.4, 0.025, fw) : bar(w.x, 2.4, 0.025, fw);
          vec3 day = (oc ? vec3(1.16, 1.25, 1.43) : vec3(2.55, 2.68, 3.02)) * (0.82 + 0.42 * c);
          gl_FragColor = vec4((day * uMood.x + vec3(0.012, 0.017, 0.03)) * (1.0 - 0.9 * k), 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
        }
      `,
    }),
  ];
}

// Light strip: on the underside of the ceiling slab, 10 cm from the edge of the skylight. It is the main light at
// night; by day it is just a milky white diffuser
export function createLine() {
  // Push the quad outward by d meters
  const cc = OCULUS.length;
  const offset = (d) =>
    OCULUS.map((a, i) => {
      const l = OCULUS[(i + cc - 1) % cc];
      const r = OCULUS[(i + 1) % cc];
      const n = (u, v) => {
        const e = [v[0] - u[0], v[1] - u[1]];
        const m = Math.hypot(...e);
        return [e[1] / m, -e[0] / m];
      };
      const n1 = n(l, a);
      const n2 = n(a, r);
      const k = d / (1 + n1[0] * n2[0] + n1[1] * n2[1]);
      return [a[0] + (n1[0] + n2[0]) * k, a[1] + (n1[1] + n2[1]) * k];
    });
  const a = offset(0.075);
  const b = offset(0.175);
  const p = [];
  const e = [];
  for (let i = 0; i < cc; i++) {
    const j = (i + 1) % cc;
    [
      [a[i], -1],
      [b[j], 1],
      [b[i], 1],
      [a[i], -1],
      [a[j], -1],
      [b[j], 1],
    ].forEach(([[x, z], s]) => {
      p.push(x, ROOM.h - 0.004, z);
      e.push(s * 0.05);
    });
  }
  const g = pos(p);
  g.setAttribute('aX', new THREE.Float32BufferAttribute(e, 1));
  return [
    g,
    new THREE.ShaderMaterial({
      name: 'showroom_led',
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
      uniforms: { uC: { value: new THREE.Color() } },
      vertexShader: `
          attribute float aX;
          varying float x;
          void main() { x = aX; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }
        `,
      // Edge coverage is computed from the pixel width and then reduced a little further: the strip is so bright that
      // its edges would look jagged otherwise
      fragmentShader: `
        varying float x;
        uniform vec3 uC;
        void main() {
          float w = max(fwidth(x), 1e-5), c = clamp((0.024 - abs(x)) / w + 0.5, 0.0, 1.0) * min(1.0, 0.048 / w);
          gl_FragColor = vec4(uC * c * c, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
        }
      `,
    }),
  ];
}
