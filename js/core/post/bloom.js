// Bloom: takes only the light source pixels (where the image's alpha channel = 0), shrinks them level by level, then
// enlarges them level by level and adds them back up. The result is the glow seen through a camera lens: bright in the
// middle, with a long tail.
import * as THREE from 'three';
import { quad } from './quad.js';
const PRE = /* glsl */ `
  uniform sampler2D tScene;
  uniform vec2 uTexel;
  varying vec2 vUv;
  // Multiply by the mask before averaging, so nothing leaks in from white walls; bright samples get less weight
  // in the average, so tiny bright spots do not flicker
  vec4 tap( vec2 o ) {
    vec4 t = texture2D( tScene, vUv + o * uTexel );
    vec3 c = min( max( t.rgb, 0.0 ), 60.0 ) * clamp( 1.0 - t.a, 0.0, 1.0 );
    return vec4( c, 1.0 ) / ( 1.0 + max( c.r, max( c.g, c.b ) ) * 0.25 );
  }
  void main() {
    vec4 s = tap( vec2( -0.5, -0.5 ) ) + tap( vec2( 0.5, -0.5 ) ) + tap( vec2( -0.5, 0.5 ) )
        + tap( vec2( 0.5, 0.5 ) );
    gl_FragColor = vec4( s.rgb / s.w, 1.0 );
  }
`;
const DOWN = /* glsl */ `
  uniform sampler2D tMap;
  uniform vec2 uTexel;
  varying vec2 vUv;
  vec3 t( float x, float y ) { return texture2D( tMap, vUv + vec2( x, y ) * uTexel ).rgb; }
  void main() { // 13-tap downsample (Jimenez 2014), no flicker in motion
    vec3 c = t( 0.0, 0.0 ) * 0.125 + ( t( -2.0, -2.0 ) + t( 2.0, -2.0 ) + t( -2.0, 2.0 ) + t( 2.0, 2.0 ) ) * 0.03125
        + ( t( 0.0, -2.0 ) + t( -2.0, 0.0 ) + t( 2.0, 0.0 ) + t( 0.0, 2.0 ) ) * 0.0625
        + ( t( -1.0, -1.0 ) + t( 1.0, -1.0 ) + t( -1.0, 1.0 ) + t( 1.0, 1.0 ) ) * 0.125;
    gl_FragColor = vec4( c, 1.0 );
  }
`;
const UP = /* glsl */ `
  uniform sampler2D tMap;
  uniform vec2 uTexel;
  uniform float uMix;
  varying vec2 vUv;
  vec3 t( float x, float y ) { return texture2D( tMap, vUv + vec2( x, y ) * uTexel ).rgb; }
  void main() {
    gl_FragColor = vec4( ( t( 0.0, 0.0 ) * 4.0 + ( t( -1.0, 0.0 ) + t( 1.0, 0.0 ) + t( 0.0, -1.0 ) + t( 0.0, 1.0 ) )
        * 2.0 + t( -1.0, -1.0 ) + t( 1.0, -1.0 ) + t( -1.0, 1.0 ) + t( 1.0, 1.0 ) ) / 16.0, uMix );
  }
`;

export function createBloom(gl) {
  const texel = () => new THREE.Vector2();
  const pre = quad(gl, 'bloom-pre', { tScene: null, uTexel: texel() }, PRE);
  const down = quad(gl, 'bloom-down', { tMap: null, uTexel: texel() }, DOWN);
  // Each larger level contributes 72%, so the glow falls off roughly with the square of the distance
  const up = quad(gl, 'bloom-up', { tMap: null, uTexel: texel(), uMix: 0.72 }, UP, {
    transparent: true,
    blending: THREE.CustomBlending,
    blendSrc: THREE.SrcAlphaFactor,
    blendDst: THREE.OneMinusSrcAlphaFactor,
  });
  let mips = [];
  let w0 = 0;
  let h0 = 0;
  return {
    get texture() {
      return mips[0].texture;
    },
    setSize(w, h) {
      if (w === w0 && h === h0) return;
      w0 = w;
      h0 = h;
      // The number of levels follows the image height, so the glow keeps the same share of the image
      const n = Math.max(4, Math.min(8, Math.round(Math.log2(h)) - 3));
      const rt = () => new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, depthBuffer: false });
      while (mips.length > n) mips.pop().dispose();
      while (mips.length < n) mips.push(rt());
      mips.forEach((m, i) =>
        m.setSize(Math.max(2, Math.round(w / 2 ** (i + 1))), Math.max(2, Math.round(h / 2 ** (i + 1)))),
      );
    },
    render(source) {
      pre.u.tScene.value = source.texture;
      pre.u.uTexel.value.set(1 / source.width, 1 / source.height);
      pre.render(mips[0]);
      for (let i = 1; i < mips.length; i++) {
        down.u.tMap.value = mips[i - 1].texture;
        down.u.uTexel.value.set(1 / mips[i - 1].width, 1 / mips[i - 1].height);
        down.render(mips[i]);
      }
      for (let i = mips.length - 1; i > 0; i--) {
        up.u.tMap.value = mips[i].texture;
        up.u.uTexel.value.set(1 / mips[i].width, 1 / mips[i].height);
        up.render(mips[i - 1]);
      }
    },
    dispose() {
      mips.forEach((m) => m.dispose());
      mips = [];
      w0 = h0 = 0;
      pre.dispose();
      down.dispose();
      up.dispose();
    },
  };
}
