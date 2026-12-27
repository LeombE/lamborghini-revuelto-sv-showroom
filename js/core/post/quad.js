// Small helper that runs one full-screen shader pass. All post-processing steps share the same triangle.
import * as THREE from 'three';
const tri = new THREE.BufferGeometry();
tri.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, -1, 0, 3, -1, 0, -1, 3, 0]), 3));
tri.boundingSphere = new THREE.Sphere(new THREE.Vector3(), Infinity);
const flat = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
export const FULLSCREEN = tri;
export const VERT = `
    varying vec2 vUv;
    void main() { vUv = position.xy * 0.5 + 0.5; gl_Position = vec4( position.xy, 0.0, 1.0 ); }
  `;

// Noise: the same pixel and the same seed always give the same number, so still screenshots come out identical every
// time
export const NOISE = /* glsl */ `
  float hash12( vec2 p ) {
    vec3 q = fract( vec3( p.xyx ) * 0.1031 );
    q += dot( q, q.yzx + 33.33 );
    return fract( ( q.x + q.y ) * q.z );
  }
  // -1..1, triangular distribution
  float triNoise( vec2 p ) { return hash12( p ) - hash12( p + 117.31 ); }
`;

export function quad(gl, name, uniforms, fragmentShader, opt = {}) {
  const u = Object.fromEntries(Object.entries(uniforms).map(([k, value]) => [k, { value }]));
  const material = new THREE.ShaderMaterial({
    name,
    uniforms: u,
    vertexShader: VERT,
    fragmentShader,
    depthTest: false,
    depthWrite: false,
    toneMapped: false,
    blending: THREE.NoBlending,
    ...opt,
  });
  const mesh = new THREE.Mesh(tri, material);
  mesh.frustumCulled = false;
  mesh.matrixAutoUpdate = false;
  return {
    u,
    material,
    render(target) {
      gl.setRenderTarget(target);
      gl.render(mesh, flat);
    },
    dispose() {
      material.dispose();
    },
  };
}
