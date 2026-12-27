// Environment bake: from one position, capture one image in each of the six directions (linear HDR, no tone mapping),
// then blur them level by level by roughness; materials use the result for reflections and ambient light.
// Two passes: in the first, everything receives direct light only, which gives the ambient light; the second is
// captured with that ambient light applied, so that corners and the ceiling are not pitch black.
// Every bake starts from scratch and does not depend on the previous result, so the image stays the same however often
// you switch between day and night.
import * as THREE from 'three';
const SIZE = { high: 1024, medium: 512, low: 512, test: 256 };

export function createEnvBake(ctx, gl, { software }) {
  const pm = new THREE.PMREMGenerator(gl);
  const slots = new Map();
  const box = new THREE.Box3(new THREE.Vector3(-0.7, 0.15, -0.6), new THREE.Vector3(0.7, 1.12, 0.8));
  let px = 256;
  let main = 0;
  let cabin = 0;
  // The capture may be twice the size of the final map, so the final size is set here
  pm._setSize = () => {
    pm._cubeSize = px;
  };
  const draw = pm._renderCube;
  let rough = false;
  pm._renderCube = function (t, lod, m) {
    if (m === this._ggxMaterial) {
      // The first pass only needs diffuse light, so the most expensive level (half size, 256 samples per pixel) is
      // simply copied
      if (rough && lod === 1) m.uniforms.roughness.value = 0;
      // Without a GPU (automated tests), cut the samples to 64: three to four times faster, no visible difference
      if (software && !m.userData.fast) {
        m.userData.fast = true;
        m.fragmentShader = m.fragmentShader
          .replace('GGX_SAMPLES 256u', 'GGX_SAMPLES 64u')
          .replace('+ lodBias', '+ lodBias + 1.0');
      }
    }
    draw.call(this, t, lod, m);
  };

  return function bake({ at = [0, 0.8, 0], hide = [], size } = {}, quality) {
    const { scene } = ctx;
    const t0 = performance.now();
    const key = `${at.map((v) => v.toFixed(3))}|${hide.map((o) => o.uuid)}`;
    const car = ctx.car?.root;
    const role =
      car && hide.includes(car)
        ? 'room'
        : !hide.length && ctx.materials?.setCabinEnvironment && box.containsPoint(new THREE.Vector3(...at))
          ? 'cabin'
          : 'other';
    // The main reflection keeps the size it gets the first time: a new size would force every material to recompile and
    // cause a hitch
    if (!size) size = main ||= Math.min(SIZE[quality] ?? 512, software ? 512 : 1024);
    // The rear-view mirror is flat, and at 256 its reflection looks like a mosaic; this size is also fixed once set
    if (role === 'cabin') size = cabin ||= quality === 'high' && !software ? 512 : 256;
    px = Math.max(256, THREE.MathUtils.floorPowerOfTwo(Math.min(size, gl.capabilities.maxCubemapSize)));
    let slot = slots.get(key);
    if (slot && slot.px !== px) {
      slot.rt.dispose();
      slot = null;
    }
    if (!slot) {
      pm._setSize();
      slots.set(key, (slot = { px, rt: pm._allocateTarget() }));
    }
    const { rt } = slot;
    const shot = new THREE.WebGLCubeRenderTarget(software || role !== 'room' || px > 512 ? px : px * 2, {
      type: THREE.HalfFloatType,
      generateMipmaps: true,
      minFilter: THREE.LinearMipmapLinearFilter,
    });
    // Layer 2 = light panels that show up only in reflections
    const cam = new THREE.CubeCamera(0.05, ctx.camera.far, shot);
    cam.layers.enable(2);
    cam.position.set(...at);

    const undo = [];
    const off = (o, k, v) => {
      const old = o[k];
      undo.push(() => (o[k] = old));
      o[k] = v;
    };
    const map = gl.shadowMap;
    const shadows = [];
    // To hide something, hide only its meshes and set its lights to 0; do not toggle visible, because any change in the
    // number of lights makes every material recompile. Things attached to the camera (for the player only) are never
    // captured.
    for (const root of [...hide, ...ctx.camera.children])
      root.traverse((o) => {
        if (o.isLight) off(o, 'intensity', 0);
        else if (o.isMesh || o.isLine || o.isPoints || o.isSprite) off(o.layers, 'mask', 0);
      });
    scene.traverse((o) => {
      if (o.isLight && o.castShadow && o.shadow) shadows.push(o.shadow);
    });
    const auto = map.autoUpdate;
    const clear = gl.autoClear;
    const env = scene.environment;
    const power = scene.environmentIntensity;
    const relight = () => {
      map.needsUpdate = true;
      for (const s of shadows) s.needsUpdate = true;
    };
    const snap = () => {
      cam.update(gl, scene);
      pm.fromCubemap(shot.texture, rt);
    };
    try {
      // Redraw the shadows once for "what is visible now"; all six faces share them
      gl.autoClear = true;
      map.autoUpdate = false;
      relight();
      let dim = () => {};
      let lit = () => {};
      if (role === 'room') {
        scene.environment = rt.texture;
        dim = () => (scene.environmentIntensity = 0);
        lit = () => (scene.environmentIntensity = power);
      }
      if (role === 'cabin') {
        ctx.materials.setCabinEnvironment(rt.texture);
        const mats = new Map();
        car.traverse((o) => {
          for (const m of [].concat(o.material ?? [])) if (m.envMap === rt.texture) mats.set(m, m.envMapIntensity);
        });
        dim = () => mats.forEach((v, m) => (m.envMapIntensity = 0));
        lit = () => mats.forEach((v, m) => (m.envMapIntensity = v));
      }
      undo.push(lit);
      dim();
      rough = role !== 'other';
      snap();
      rough = false;
      if (role !== 'other') {
        lit();
        snap();
      }
    } finally {
      // The car is visible again, so the shadows must be drawn once more
      rough = false;
      undo.reverse().forEach((f) => f());
      if (role === 'room') {
        scene.environment = env ?? null;
        scene.environmentIntensity = power;
      }
      map.autoUpdate = auto;
      gl.autoClear = clear;
      relight();
      shot.dispose();
      pm._sourceTarget?.dispose();
      pm._sourceTarget = null;
      gl.setRenderTarget(null);
    }
    bake.last = { role, size: px, passes: role === 'other' ? 1 : 2, ms: Math.round(performance.now() - t0) };
    return rt.texture;
  };
}
