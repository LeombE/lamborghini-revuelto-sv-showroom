// Which objects emit light. Every glowing mesh gets a "stand-in" that only writes 0 to the image's alpha channel (=
// this is a light source) and does not touch the color.
// With this mask, bloom comes only from light sources, so white walls and glossy paint never turn hazy, however bright
// they are; ambient occlusion also leaves light sources out, so screens and lights are not darkened.
//
// How they are recognized: material names M_light_* / M_screen_* / M_ambient / M_btn_lit; mesh names screen_*; any
// MeshBasicMaterial brighter than 1 (light strips); materials with emission above 0.9.
// If the guess is wrong, set it yourself: userData.bloom = true / false on the mesh or material.
import * as THREE from 'three';
const MAT = /^M_(light_|screen_|ambient|btn_lit)/;
const MESH = /^screen_/;
const peak = (c) => Math.max(c.r, c.g, c.b);
const level = (m) =>
  !m || m.visible === false || m.opacity <= 0
    ? 0
    : m.isMeshBasicMaterial
      ? peak(m.color)
      : m.emissive
        ? peak(m.emissive) * (m.emissiveIntensity ?? 1)
        : m.isShaderMaterial
          ? 1
          : 0;
const need = (o, m) => {
  const f = o.userData.bloom ?? m?.userData.bloom;
  return f === true
    ? 0.02
    : f === false
      ? Infinity
      : MAT.test(m?.name) || MESH.test(o.name)
        ? 0.05
        : m?.isMeshBasicMaterial
          ? 1.01
          : m?.isShaderMaterial
            ? Infinity
            : 0.9;
};
const lit = (o, m) => level(m) > need(o, m);

export function createEmitters(ctx) {
  // Opaque light sources are marked during the scene render, translucent ones only after it is finished
  const early = new THREE.Scene();
  const late = new THREE.Scene();
  early.matrixWorldAutoUpdate = late.matrixWorldAutoUpdate = false;
  const mark = (side) =>
    new THREE.MeshBasicMaterial({
      name: 'emitter-mark',
      color: 0,
      side,
      transparent: true,
      opacity: 0,
      fog: false,
      toneMapped: false,
      depthWrite: false,
      polygonOffset: true,
      polygonOffsetFactor: -1,
      polygonOffsetUnits: -4,
      blending: THREE.CustomBlending,
      blendSrc: THREE.ZeroFactor,
      blendDst: THREE.OneFactor,
      blendSrcAlpha: THREE.ZeroFactor,
      blendDstAlpha: THREE.ZeroFactor,
    });
  const marks = [THREE.FrontSide, THREE.BackSide, THREE.DoubleSide].reduce((a, s) => ((a[s] = mark(s)), a), {});
  const none = new THREE.MeshBasicMaterial({ visible: false });
  let list = [];
  let age = Infinity;

  const shown = (o) => {
    if (!o.layers.test(ctx.camera.layers)) return false;
    for (let p = o; p; p = p.parent) if (!p.visible) return false;
    return true;
  };
  function scan() {
    age = 0;
    const found = [];
    ctx.scene.traverse((o) => {
      if (o.isMesh && o.geometry && !o.isBatchedMesh && !o.isSkinnedMesh)
        for (const m of [].concat(o.material))
          if (
            m &&
            need(o, m) < Infinity &&
            (level(m) > 0.5 || MAT.test(m.name) || MESH.test(o.name) || (o.userData.bloom ?? m.userData.bloom))
          ) {
            found.push(o);
            break;
          }
    });
    if (
      found.length === list.length &&
      found.every((o, i) => o === list[i].src && o.geometry === list[i].proxy.geometry)
    )
      return;
    early.clear();
    late.clear();
    list = found.map((src) => {
      let proxy;
      if (src.isInstancedMesh) {
        proxy = new THREE.InstancedMesh(src.geometry, none, 0);
        proxy.instanceMatrix = src.instanceMatrix;
        proxy.frustumCulled = false;
      } else {
        proxy = new THREE.Mesh(src.geometry, none);
        proxy.frustumCulled = src.frustumCulled;
      }
      proxy.matrixWorld = src.matrixWorld;
      proxy.matrixAutoUpdate = proxy.matrixWorldAutoUpdate = false;
      return { src, proxy, home: null };
    });
  }
  return {
    early,
    late,
    get count() {
      return early.children.reduce((n, p) => n + p.visible, 0) + late.children.reduce((n, p) => n + p.visible, 0);
    },
    get hasLate() {
      return late.children.some((p) => p.visible);
    },
    // Called every frame: switching lights or changing screen content needs no notification. Newly added meshes are
    // found within a second at most, or immediately with fresh = true.
    update(fresh) {
      if (fresh || ++age > 60) scan();
      for (const e of list) {
        const { src, proxy } = e;
        const ms = src.material;
        const many = Array.isArray(ms);
        const on = shown(src) && (many ? ms.some((m) => lit(src, m)) : lit(src, ms));
        proxy.visible = on;
        if (!on) continue;
        if (src.isInstancedMesh) proxy.count = src.count;
        proxy.material = many ? ms.map((m) => (lit(src, m) ? marks[m.side] : none)) : marks[ms.side];
        const home = (many ? ms.some((m) => m?.transparent && lit(src, m)) : ms.transparent) ? late : early;
        if (home !== e.home) {
          home.add(proxy);
          proxy.matrixWorld = src.matrixWorld;
          e.home = home;
        }
      }
    },
    rescan() {
      age = Infinity;
    },
    dispose() {
      early.clear();
      late.clear();
      list = [];
      age = Infinity;
      Object.values(marks).forEach((m) => m.dispose());
      none.dispose();
    },
  };
}
