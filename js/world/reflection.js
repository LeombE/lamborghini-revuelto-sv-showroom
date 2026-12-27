// Floor reflection: flips the camera below the floor and renders once (half resolution, floating point, linear
// brightness, no tone mapping), writes how far the reflected object is from the floor into the alpha channel, then
// generates mipmaps. The floor shader picks the mip level from distance and roughness, so the reflection is crisp at
// the tires, blurred at the roof, and blurrier the farther away it is.
import * as THREE from 'three';
export function createReflection(ctx, uniforms, hidden, before = () => {}) {
  const gl = ctx.renderer.three;
  const cam = new THREE.PerspectiveCamera();
  const bias = new THREE.Matrix4().set(0.5, 0, 0, 0.5, 0, 0.5, 0, 0.5, 0, 0, 0.5, 0.5, 0, 0, 0, 1);
  const size = new THREE.Vector2();
  const inv = new THREE.Matrix4();
  const f = new THREE.Vector3();
  const v = new THREE.Vector3();
  let rt = null;
  let out = null;
  let quality = 0;
  const post = new THREE.Scene();
  const flat = new THREE.Camera();
  const tri = new THREE.BufferGeometry();
  tri.setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3));
  const mat = new THREE.ShaderMaterial({
    name: 'showroom_reflection',
    depthTest: false,
    depthWrite: false,
    toneMapped: false,
    uniforms: { tColor: { value: null }, tDepth: { value: null }, uInv: { value: inv }, uEye: { value: cam.position } },
    vertexShader: `
        varying vec2 vUv;
        void main() { vUv = position.xy * 0.5 + 0.5; gl_Position = vec4(position.xy, 0.0, 1.0); }
      `,
    // The view ray starts at the camera below the floor, crosses the floor (y = 0) and then hits the object: the
    // distance between those two points is how far the reflected object is from the floor point
    fragmentShader: `
      varying vec2 vUv;
      uniform sampler2D tColor;
      uniform highp sampler2D tDepth;
      uniform mat4 uInv;
      uniform vec3 uEye;
      void main() {
        vec4 p = uInv * vec4(vUv * 2.0 - 1.0, texture2D(tDepth, vUv).r * 2.0 - 1.0, 1.0);
        p.xyz /= p.w;
        float t = clamp(-uEye.y / max(p.y - uEye.y, 1e-3), 0.0, 1.0);
        vec3 c = texture2D(tColor, vUv).rgb;
        c = min(c, vec3(24.0));
        gl_FragColor = vec4(c, length(p.xyz - uEye) * (1.0 - t));
      }
    `,
  });
  const tm = new THREE.Mesh(tri, mat);
  tm.frustumCulled = false;
  post.add(tm);
  const drop = () => {
    rt?.depthTexture?.dispose();
    rt?.dispose();
    out?.dispose();
    rt = out = null;
  };
  // Long side: at most the quality level's resolution and half the screen size; same aspect ratio as the screen
  const fit = () => {
    gl.getDrawingBufferSize(size);
    const w = Math.max(64, Math.min(quality, Math.round(size.x * 0.5)));
    const h = Math.max(36, Math.round((w * size.y) / size.x));
    if (rt && rt.width === w && rt.height === h) return;
    drop();
    rt = new THREE.WebGLRenderTarget(w, h, {
      type: THREE.HalfFloatType,
      depthTexture: new THREE.DepthTexture(w, h, THREE.UnsignedIntType),
      minFilter: THREE.LinearFilter,
      magFilter: THREE.LinearFilter,
    });
    out = new THREE.WebGLRenderTarget(w, h, {
      type: THREE.HalfFloatType,
      depthBuffer: false,
      generateMipmaps: true,
      minFilter: THREE.LinearMipmapLinearFilter,
      magFilter: THREE.LinearFilter,
    });
    mat.uniforms.tColor.value = rt.texture;
    mat.uniforms.tDepth.value = rt.depthTexture;
    uniforms.uRefl.value = out.texture;
    uniforms.uReflP.value.y = h;
    uniforms.uReflP.value.w = Math.max(0, Math.log2(h) - 3);
  };
  return {
    camera: cam,
    get active() {
      return quality > 0;
    },
    setQuality(q) {
      quality = q;
      if (!q) {
        drop();
        uniforms.uRefl.value = null;
      }
    },
    // Called every frame before the main image, except while the player is in the car (see showroom.js). Returns false
    // if nothing was drawn
    render() {
      if (!quality) return false;
      fit();
      const c = ctx.camera;
      c.updateMatrixWorld();
      cam.near = c.near;
      cam.far = c.far;
      f.set(0, 0, -1).transformDirection(c.matrixWorld);
      v.set(0, 1, 0).transformDirection(c.matrixWorld);
      const e = c.matrixWorld.elements;
      cam.position.set(e[12], -e[13], e[14]);
      if (e[13] < 0.02) return false;
      cam.up.set(v.x, -v.y, v.z);
      cam.lookAt(cam.position.x + f.x, cam.position.y - f.y, cam.position.z + f.z);
      cam.updateMatrixWorld();
      cam.projectionMatrix.copy(c.projectionMatrix);
      cam.projectionMatrix.elements[8] *= -1;
      cam.projectionMatrix.elements[12] *= -1;
      cam.projectionMatrixInverse.copy(cam.projectionMatrix).invert();
      inv.multiplyMatrices(cam.matrixWorld, cam.projectionMatrixInverse);
      uniforms.uReflMat.value.copy(bias).multiply(cam.projectionMatrix).multiply(cam.matrixWorldInverse);
      uniforms.uReflP.value.z = c.projectionMatrix.elements[5] * 0.5;
      const list = hidden();
      const vis = list.map((o) => o.visible);
      const prev = gl.getRenderTarget();
      const auto = gl.shadowMap.autoUpdate;
      const xr = gl.xr.enabled;
      list.forEach((o) => (o.visible = false));
      gl.shadowMap.autoUpdate = false;
      gl.xr.enabled = false;
      before(cam);
      gl.setRenderTarget(rt);
      gl.clear();
      gl.render(ctx.scene, cam);
      gl.setRenderTarget(out);
      gl.render(post, flat);
      gl.setRenderTarget(prev);
      gl.shadowMap.autoUpdate = auto;
      gl.xr.enabled = xr;
      list.forEach((o, i) => (o.visible = vis[i]));
      return true;
    },
  };
}
