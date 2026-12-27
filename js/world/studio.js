// The key light and the "reflection-only" light cards. The cards are on layer 2: visible to the environment capture,
// invisible to the player's camera, like softboxes just out of frame in a photo studio.
import * as THREE from 'three';
import { SUN } from './layout.js';
// Key light: same direction as the sun in the bake. Its shadow map frames only the car, so the shadow is crisp; on the
// building, the baked sun mask does the shadowing (see surfaces.js)
export function createKey(ctx, group) {
  const key = new THREE.DirectionalLight('#ffffff', 1);
  const d = new THREE.Vector3(...SUN);
  key.name = 'key';
  key.position
    .copy(d)
    .multiplyScalar(8)
    .add(new THREE.Vector3(0, 0.6, 0));
  key.target.position.set(0, 0.6, 0);
  key.castShadow = true;
  const sh = key.shadow;
  const cam = sh.camera;
  key.updateMatrixWorld();
  const m = new THREE.Matrix4()
    .lookAt(key.position, key.target.position, new THREE.Vector3(0, 1, 0))
    .setPosition(key.position)
    .invert();
  const box = new THREE.Box3();
  const p = new THREE.Vector3();
  // Extent of the car (open doors included) as seen from the light
  for (const x of [-1.45, 1.45])
    for (const y of [0, 1.95]) for (const z of [-2.6, 2.6]) box.expandByPoint(p.set(x, y, z).applyMatrix4(m));
  Object.assign(cam, {
    left: box.min.x,
    right: box.max.x,
    bottom: box.min.y,
    top: box.max.y,
    near: Math.max(0.1, -box.max.z - 0.2),
    far: -box.min.z + 0.3,
  });
  cam.updateProjectionMatrix();
  sh.autoUpdate = false;
  sh.needsUpdate = true;
  sh.bias = -0.0004;
  sh.normalBias = 0.012;
  sh.radius = 3.5;
  group.add(key, key.target);
  return {
    light: key,
    setSize(n) {
      if (sh.mapSize.x !== n) {
        sh.mapSize.set(n, n);
        sh.map?.depthTexture?.dispose();
        sh.map?.dispose();
        sh.map = null;
      }
      sh.needsUpdate = true;
    },
    dirty() {
      sh.needsUpdate = true;
    },
  };
}

// Light cards: rectangles, bright in the middle and fading toward all four edges. pos = position, look = the point they
// face, size = [width, height], day / night = brightness (linear), soft = feathered share of the edge
const CARDS = [
  {
    name: 'top',
    pos: [0.4, 4.6, 0.2],
    look: [0, 0.8, 0],
    size: [2.6, 8.2],
    soft: [0.75, 0.35],
    day: 2.0,
    night: 0.55,
    tint: ['#f4f8ff', '#eef3ff'],
  },
  {
    name: 'sideL',
    pos: [5.2, 2.75, 0.2],
    look: [0, 0.75, 0],
    size: [9.4, 0.9],
    soft: [0.35, 0.9],
    day: 1.3,
    night: 1.2,
    tint: ['#ffffff', '#fff1de'],
  },
  {
    name: 'sideR',
    pos: [-5.2, 2.75, 0.2],
    look: [0, 0.75, 0],
    size: [9.4, 0.9],
    soft: [0.35, 0.9],
    day: 1.2,
    night: 1.2,
    tint: ['#f2f7ff', '#fff1de'],
  },
  {
    name: 'nose',
    pos: [1.2, 3.6, 5.4],
    look: [0, 0.7, 1.6],
    size: [4.2, 1.0],
    soft: [0.6, 0.9],
    day: 1.1,
    night: 0.9,
    tint: ['#f4f8ff', '#eef3ff'],
  },
];
export function createCards(group) {
  const g = new THREE.Group();
  const geo = new THREE.PlaneGeometry(1, 1);
  g.name = 'reflection_cards';
  group.add(g);
  const list = CARDS.map((c) => {
    const m = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
      toneMapped: false,
      uniforms: { uC: { value: new THREE.Color() }, uS: { value: new THREE.Vector2(...c.soft) } },
      vertexShader: `
          varying vec2 vUv;
          void main() {
            vUv = uv * 2.0 - 1.0;
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          }
        `,
      fragmentShader: `
          varying vec2 vUv;
          uniform vec3 uC;
          uniform vec2 uS;
          void main() {
            vec2 e = smoothstep(vec2(0.0), uS, 1.0 - abs(vUv));
            gl_FragColor = vec4(uC * e.x * e.y, 1.0);
          }
        `,
    });
    const o = new THREE.Mesh(geo, m);
    o.position.set(...c.pos);
    o.scale.set(c.size[0], c.size[1], 1);
    o.up.set(0, 1, 0);
    if (c.name === 'top') o.rotation.x = Math.PI / 2;
    else o.lookAt(...c.look);
    o.layers.set(2);
    o.name = 'card_' + c.name;
    g.add(o);
    return {
      c,
      m,
      a: new THREE.Color(c.tint[0]).multiplyScalar(c.day),
      b: new THREE.Color(c.tint[1]).multiplyScalar(c.night),
    };
  });
  return {
    group: g,
    set(day, night) {
      for (const l of list)
        l.m.uniforms.uC.value.setRGB(
          l.a.r * day + l.b.r * night,
          l.a.g * day + l.b.g * night,
          l.a.b * day + l.b.b * night,
        );
    },
  };
}
