// Post-processing pipeline. Order of work in a frame:
//   1 opaque objects (half-float HDR + MSAA) → 2 light source mask
//   → 3 N8AO, multiplied directly onto the opaque objects → 4 glass and other transparent objects
//   → 5 bloom (light sources only) → 6 composite: bloom + vignette + tone mapping + grain
//   → 7 SMAA → 8 upscale (when the resolution is reduced) → debanding dither → screen
// SMAA runs even with MSAA on: MSAA averages in HDR, so the edge of a light strip (brightness 9) is still overexposed
// after averaging and stays jagged; only another smoothing pass after tone mapping makes it clean.
// Step 3 sits in the middle of a single scene render: an invisible triangle is placed at the very front of the
// transparent queue; when its turn comes, the occlusion is computed first and rendering then continues.
// Benefits: reflections on the glass stay clean, the cabin seen through the glass still has correct dark areas, and the
// scene does not have to be drawn an extra time.
import * as THREE from 'three';
import { EffectPass, SMAAEffect, SMAAPreset, EdgeDetectionMode } from 'postprocessing';
import { quad, NOISE, FULLSCREEN } from './quad.js';
import { createAO } from './ao.js';
import { createBloom } from './bloom.js';
import { createEmitters } from './emitters.js';
import './tonemap.js';

const HOOK = 31; // Layer reserved for the invisible triangle, enabled only while the main view renders
export const BLOOM = 0.1;
export const VIGNETTE = 0.16;
export const GRAIN = 0.011;
// Light sources and bright areas lit directly by lamps are not darkened
const KEEP = /* glsl */ `
  float keep( vec4 s ) {
    return clamp( max( 1.0 - s.a, smoothstep( 1.2, 4.0, dot( s.rgb, vec3( 0.2126, 0.7152, 0.0722 ) ) ) * 0.85 ), 0.0,
        1.0 );
  }
`;
const COMPOSITE = /* glsl */ `
  #include <common>
  #include <tonemapping_pars_fragment>
  ${NOISE}
  uniform sampler2D tScene, tBloom;
  uniform vec2 uSize;
  uniform float uBloom, uVignette, uGrain, uSeed, uStep;
  varying vec2 vUv;
  void main() {
    vec4 s = texture2D( tScene, vUv );
    vec3 c = min( max( s.rgb, 0.0 ), 200.0 );
  #ifdef BLOOM
    c += texture2D( tBloom, vUv ).rgb * uBloom;
  #endif
    // r = 1 in the corners of the image, whatever the aspect ratio
    vec2 p = ( vUv - 0.5 ) * uSize / length( uSize ) * 2.0;
    float r = dot( p, p );
    c *= 1.0 - uVignette * r * r * ( 1.5 - 0.5 * r );
    float peak = max( c.r, max( c.g, c.b ) ), glow = clamp( 1.0 - s.a, 0.0, 1.0 );
    vec3 hue = c / max( peak, 1e-4 );
    c = CustomToneMapping( c );
    // Colored light sources (taillights, ambient lighting, screen icons) keep their hue, or a lit red lamp would
    // turn orange-pink; white lights are not affected
    if ( glow > 0.0 ) {
      vec3 e = mix( hue, vec3( 1.0 ), 0.35 * smoothstep( 2.0, 12.0, peak * toneMappingExposure ) )
          * CustomToneMapping( vec3( peak ) ).g;
      c = mix( c, e, glow * smoothstep( 0.35, 0.9, 1.0 - min( hue.r, min( hue.g, hue.b ) ) ) );
    }
    c = sRGBTransferOETF( vec4( c, 1.0 ) ).rgb;
    float l = dot( c, vec3( 0.2126, 0.7152, 0.0722 ) );
    // Grain is strongest in the midtones and held back in highlights and shadows
    c += ( hash12( gl_FragCoord.xy + uSeed ) + hash12( gl_FragCoord.yx * 1.13 + uSeed + 71.7 ) - 1.0 ) * uGrain
        * ( 0.25 + 3.0 * l * ( 1.0 - l ) );
    // Debanding
    c += vec3( triNoise( gl_FragCoord.xy + uSeed + 11.3 ), triNoise( gl_FragCoord.xy + uSeed + 53.9 ),
        triNoise( gl_FragCoord.xy + uSeed + 97.1 ) ) * uStep;
    gl_FragColor = vec4( clamp( c, 0.0, 1.0 ), 1.0 );
  }
`;
const UPSCALE = /* glsl */ `
  ${NOISE}
  uniform sampler2D tMap;
  uniform vec2 uSize;
  uniform float uSeed;
  varying vec2 vUv;
  // Catmull-Rom upscale, sharper than bilinear; clamped to the range of the four surrounding texels, so bright
  // edges get no white halo
  void main() {
    vec2 pos = vUv * uSize,
      b = floor( pos - 0.5 ) + 0.5,
      f = pos - b,
      w0 = f * ( -0.5 + f * ( 1.0 - 0.5 * f ) ),
      w1 = 1.0 + f * f * ( -2.5 + 1.5 * f ),
      w2 = f * ( 0.5 + f * ( 2.0 - 1.5 * f ) ),
      w3 = f * f * ( -0.5 + 0.5 * f ),
      w12 = w1 + w2,
      i = 1.0 / uSize;
    vec2 a = ( b - 1.0 ) * i, m = ( b + w2 / w12 ) * i, d = ( b + 2.0 ) * i;
    vec4 s = vec4( texture2D( tMap, vec2( m.x, a.y ) ).rgb, 1.0 ) * w12.x * w0.y
        + vec4( texture2D( tMap, vec2( a.x, m.y ) ).rgb, 1.0 ) * w0.x * w12.y + vec4( texture2D( tMap, m ).rgb, 1.0 )
        * w12.x * w12.y + vec4( texture2D( tMap, vec2( d.x, m.y ) ).rgb, 1.0 ) * w3.x * w12.y
        + vec4( texture2D( tMap, vec2( m.x, d.y ) ).rgb, 1.0 ) * w12.x * w3.y;
    vec3 n0 = texture2D( tMap, b * i ).rgb,
      n1 = texture2D( tMap, ( b + vec2( 1.0, 0.0 ) ) * i ).rgb,
      n2 = texture2D( tMap, ( b + vec2( 0.0, 1.0 ) ) * i ).rgb,
      n3 = texture2D( tMap, ( b + 1.0 ) * i ).rgb;
    vec3 c = clamp( s.rgb / s.w, min( min( n0, n1 ), min( n2, n3 ) ), max( max( n0, n1 ), max( n2, n3 ) ) );
    gl_FragColor = vec4( c + vec3( triNoise( gl_FragCoord.xy + uSeed ), triNoise( gl_FragCoord.xy + uSeed + 31.7 ),
        triNoise( gl_FragCoord.xy + uSeed + 67.3 ) ) / 255.0, 1.0 );
  }
`;
// Created only once: its lookup textures decode asynchronously, so it is set up with the first pipeline and ready at
// once when the quality changes
let smaa = null;

export function createPipeline(ctx, gl, q) {
  const { scene, camera } = ctx;
  const maxMSAA = (() => {
    const g = gl.getContext();
    const s = g.getInternalformatParameter(g.RENDERBUFFER, g.RGBA16F, g.SAMPLES);
    return s?.length ? s[0] : 0;
  })();
  // fx: for debugging; change a strength, or set it to 0 to turn the effect off
  const samples = Math.min(q.msaa, maxMSAA) > 1 ? Math.min(q.msaa, maxMSAA) : 0;
  const fine = samples >= 4;
  const fx = { ao: true, bloom: BLOOM, vignette: VIGNETTE, grain: GRAIN, smaa: true };
  const rt = new THREE.WebGLRenderTarget(1, 1, {
    type: THREE.HalfFloatType,
    samples,
    resolveStencilBuffer: false,
    depthTexture: new THREE.DepthTexture(1, 1, THREE.UnsignedIntType),
  });
  rt.texture.name = 'scene';
  // 10-bit intermediate target: as cheap as 8-bit, without introducing banding along the way
  const ldr = () => {
    const t = new THREE.WebGLRenderTarget(1, 1, { depthBuffer: false, type: 'UNSIGNED_INT_2_10_10_10_REV' });
    t.texture.internalFormat = 'RGB10_A2';
    return t;
  };
  const ao = q.ao ? createAO(ctx, { samples: fine ? 24 : 16, half: !fine }) : null;
  const bloom = q.bloom ? createBloom(gl) : null;
  const emitters = createEmitters(ctx);
  const comp = quad(
    gl,
    'composite',
    {
      toneMappingExposure: 1,
      tScene: rt.texture,
      tBloom: null,
      uSize: new THREE.Vector2(),
      uBloom: BLOOM,
      uVignette: VIGNETTE,
      uGrain: GRAIN,
      uSeed: 0,
      uStep: 0,
    },
    COMPOSITE,
    { defines: bloom ? { BLOOM: 1 } : {} },
  );
  const scale = quad(gl, 'upscale', { tMap: null, uSize: new THREE.Vector2(), uSeed: 0 }, UPSCALE);
  smaa ??= new SMAAEffect({ preset: SMAAPreset.HIGH, edgeDetectionMode: EdgeDetectionMode.COLOR });
  let a = null;
  let b = null;
  let aa = null;
  let W = 0;
  let H = 0;
  let w = 0;
  let h = 0;
  let seed = 0;
  let clock = 0;
  let busy = false;
  let on = false;
  let inside = 0;
  let mask = null;

  // ---- Invisible triangle ----
  const hook = new THREE.Mesh(
    FULLSCREEN,
    new THREE.ShaderMaterial({
      name: 'ao-overlay',
      uniforms: { tAO: { value: null }, tKeep: { value: null }, uPower: { value: 1 }, uOn: { value: 0 } },
      vertexShader: `
          uniform float uOn;
          varying vec2 vUv;
          void main() {
            vUv = position.xy * 0.5 + 0.5;
            gl_Position = uOn > 0.5 ? vec4( position.xy, 0.0, 1.0 ) : vec4( 2.0, 2.0, 2.0, 1.0 );
          }
        `,
      fragmentShader: `
        uniform sampler2D tAO, tKeep;
        uniform float uPower;
        varying vec2 vUv;
        ${samples ? KEEP : 'float keep( vec4 s ) { return s.r; }'}
        void main() {
          float ao = pow( clamp( texture2D( tAO, vUv ).r, 0.0, 1.0 ), uPower );
          gl_FragColor = vec4( vec3( mix( ao, 1.0, keep( texture2D( tKeep, vUv ) ) ) ), 1.0 );
        }
      `,
      transparent: true,
      depthTest: false,
      depthWrite: false,
      toneMapped: false,
      blending: THREE.CustomBlending,
      blendSrc: THREE.ZeroFactor,
      blendDst: THREE.SrcColorFactor,
      blendSrcAlpha: THREE.ZeroFactor,
      blendDstAlpha: THREE.OneFactor,
    }),
  );
  const first = new THREE.Group();
  first.renderOrder = -1e9;
  first.add(hook);
  first.matrixAutoUpdate =
    first.matrixWorldAutoUpdate =
    hook.matrixAutoUpdate =
    hook.matrixWorldAutoUpdate =
    hook.frustumCulled =
      false;
  first.layers.set(HOOK);
  hook.layers.set(HOOK);
  // Without MSAA the target cannot be read while it is being written, so make a copy first
  if (ao && !samples)
    mask = {
      rt: new THREE.WebGLRenderTarget(1, 1, { depthBuffer: false }),
      pass: quad(
        gl,
        'ao-keep',
        { tMap: rt.texture },
        `
          uniform sampler2D tMap;
          varying vec2 vUv;
          ${KEEP}
          void main() { gl_FragColor = vec4( keep( texture2D( tMap, vUv ) ) ); }
        `,
      ),
    };
  hook.onBeforeRender = (r, s, cam) => {
    const u = hook.material.uniforms;
    u.uOn.value = 0;
    if (!on || busy || cam !== camera) return;
    busy = true;
    const clear = gl.autoClear;
    gl.autoClear = false;
    // Write the light source mask; when this render ends, three.js resolves the MSAA color and depth, so they can be
    // read below
    gl.render(emitters.early, camera);
    u.uPower.value = ao.render(gl, rt.depthTexture, inside);
    u.tAO.value = ao.texture;
    if (mask) {
      mask.pass.render(mask.rt);
      u.tKeep.value = mask.rt.texture;
    } else u.tKeep.value = rt.texture;
    rt.resolveDepthBuffer = false;
    gl.setRenderTarget(rt);
    gl.autoClear = clear;
    u.uOn.value = 1;
    busy = false;
  };

  function setSize(width, height, ratio) {
    W = width;
    H = height;
    w = ratio < 1 ? Math.max(2, Math.round((W * ratio) / 2) * 2) : W;
    h = ratio < 1 ? Math.max(2, Math.round((H * ratio) / 2) * 2) : H;
    rt.setSize(w, h);
    ao?.setSize(w, h);
    mask?.rt.setSize(w, h);
    bloom?.setSize(w, h);
    comp.u.uSize.value.set(w, h);
    scale.u.uSize.value.set(w, h);
    const scaled = w !== W || h !== H;
    (a ??= ldr()).setSize(w, h);
    if (scaled) (b ??= ldr()).setSize(w, h);
    else {
      b?.dispose();
      b = null;
    }
    if (!aa) {
      aa = new EffectPass(camera, smaa);
      aa.initialize(gl, false, THREE.HalfFloatType);
      aa.fullscreenMaterial.encodeOutput = false;
      aa.dithering = true;
    }
    aa.setSize(w, h);
  }
  return {
    fx,
    rt,
    ao,
    emitters,
    samples,
    get smaa() {
      return aa ? smaa : null;
    },
    get size() {
      return { w, h, W, H };
    },
    setSize,
    render(dt, still, insideCar) {
      // The grain changes 24 times per second, like film; it stays fixed in manual mode
      inside = insideCar;
      on = !!ao && fx.ao;
      clock += dt;
      if (still) seed = 0;
      else if (clock > 1 / 24) {
        clock %= 1 / 24;
        seed = (seed + 17.17) % 289;
      }
      if (ao || bloom) emitters.update(still);
      gl.autoClear = true;
      rt.resolveDepthBuffer = on;
      gl.setRenderTarget(rt);
      const list = scene.children;
      if (on) {
        camera.layers.enable(HOOK);
        list.push(first);
      }
      try {
        gl.render(scene, camera);
      } finally {
        if (on) {
          camera.layers.disable(HOOK);
          const i = list.indexOf(first);
          if (i >= 0) list.splice(i, 1);
        }
      }
      gl.autoClear = false;
      const glow = bloom && fx.bloom;
      if (glow) {
        if (!on) gl.render(emitters.early, camera);
        if (emitters.hasLate) gl.render(emitters.late, camera);
        bloom.render(rt);
      }
      const u = comp.u;
      const need = w !== W || h !== H;
      const smooth = !!aa && fx.smaa;
      u.toneMappingExposure.value = gl.toneMappingExposure;
      u.tBloom.value = glow ? bloom.texture : null;
      u.uBloom.value = +fx.bloom;
      u.uVignette.value = +fx.vignette;
      u.uGrain.value = +fx.grain;
      u.uSeed.value = scale.u.uSeed.value = seed;
      u.uStep.value = smooth || need ? 1 / 1023 : 1 / 255;
      let src = a;
      comp.render(smooth || need ? a : null);
      if (smooth) {
        aa.renderToScreen = !need;
        aa.render(gl, a, need ? b : null, 0);
        if (need) src = b;
      }
      if (need) {
        scale.u.tMap.value = src.texture;
        scale.render(null);
      }
      gl.setRenderTarget(null);
      gl.autoClear = true;
    },
    compile() {
      gl.setRenderTarget(rt);
      gl.compile(scene, camera);
      gl.setRenderTarget(null);
    },
    dispose() {
      // Do not call aa.dispose(): it would destroy the shared SMAA as well
      if (aa) {
        aa.setEffects([]);
        aa.fullscreenMaterial.dispose();
        smaa.setSize(1, 1);
        aa = null;
      }
      ao?.dispose();
      bloom?.dispose();
      emitters.dispose();
      comp.dispose();
      scale.dispose();
      hook.material.dispose();
      mask?.rt.dispose();
      mask?.pass.dispose();
      a?.dispose();
      b?.dispose();
      rt.depthTexture?.dispose();
      rt.dispose();
    },
  };
}
