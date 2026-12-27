// Ambient occlusion (N8AO). Takes only the depth texture and outputs only an "occlusion map"; pipeline.js decides how
// to apply it to the image.
import * as THREE from 'three';
import { N8AOPostPass } from 'n8ao';
// Outside the car it is about wheel arches, the underbody and shut lines; inside, about seat gaps and button edges: a
// 4x difference in scale. Units are meters:
// radius = sampling radius; reach = maximum thickness assumed for an occluder (too large: dark halos trail along object
// edges; too small: the underbody never gets dark); keep = height difference beyond which the denoiser does not smear
// samples into each other (preserves gaps)
export const AO_SCALE = {
  out: { radius: 0.55, reach: 0.26, keep: 0.03, intensity: 1.7 },
  in: { radius: 0.14, reach: 0.06, keep: 0.008, intensity: 1.5 },
};
const swap = (m, from, to) => {
  if (!m.fragmentShader.includes(from)) console.warn('[render] the n8ao shader has changed, check ao.js');
  m.fragmentShader = m.fragmentShader.replace(from, to);
};

export function createAO(ctx, { samples = 24, half = false } = {}) {
  // Give it an empty scene: every frame it checks the scene for transparent objects and, if there are any, draws the
  // whole scene two more times. This pipeline already keeps transparent objects out of its way, so that is not needed.
  const ao = new N8AOPostPass(new THREE.Scene(), ctx.camera, 4, 4);
  const c = ao.configuration;
  const L = (k, key) => AO_SCALE.out[key] * Math.pow(AO_SCALE.in[key] / AO_SCALE.out[key], k);
  let keep = 0.03;
  // Change the sample distances to a squared distribution: half the samples fall within 1/4 of the radius, so contact
  // areas turn solidly dark while the wide range still fades gently; one sampling pass covers two scales
  const aoPass = ao.configureAOPass;
  ao.configureAOPass = function (...a) {
    aoPass.apply(this, a);
    swap(
      this.effectShaderQuad.material,
      'float moveAmt = fract(offsetMove);',
      'float moveAmt = fract(offsetMove); moveAmt *= moveAmt;',
    );
  };
  // The original treats "fully black" as a bad pixel and turns it white, which makes white dots pop up in deep gaps
  const blurPass = ao.configureDenoisePass;
  ao.configureDenoisePass = function (...a) {
    blurPass.apply(this, a);
    swap(this.standardDenoiseMaterial, 'occlusion = 1.0;', 'occlusion = 0.0;');
  };
  Object.assign(c, {
    gammaCorrection: false,
    renderMode: 1,
    accumulate: false,
    depthMips: true,
    denoiseSamples: 8,
    denoiseIterations: 2,
    denoiseRadius: half ? 10 : 8,
    halfRes: half,
    aoSamples: samples,
    intensity: 1,
  });
  ao.configureSampleDependentPasses();
  const blur = ao.poissonBlurQuad;
  const up = ao.effectCompositerQuad;
  const draw = blur.render;
  blur.render = function (gl) {
    this.material.uniforms.distanceFalloff.value = keep / (c.aoRadius * 0.2);
    draw.call(this, gl);
  };
  // At full resolution, use the denoised result directly and save two full-screen copies
  up.render = half
    ? function (gl) {
        this.material.uniforms.distanceFalloff.value = keep;
        draw.call(this, gl);
      }
    : () => {};
  ao.copyQuad.render = () => {};
  ao.autosetGamma = false;
  // Placeholder: only its format is checked, its color is never read
  const input = { texture: new THREE.Texture() };
  input.texture.type = THREE.UnsignedByteType;
  return {
    pass: ao,
    half,
    get texture() {
      return half ? ao.outputTargetInternal.texture : ao.writeTargetInternal.texture;
    },
    setSize(w, h) {
      ao.setSize(w, h);
      if (!half) ao.outputTargetInternal.setSize(1, 1);
    },
    // inside: 0 outside the car ... 1 inside, interpolated by ratio in between
    render(gl, depth, inside) {
      c.aoRadius = L(inside, 'radius');
      c.distanceFalloff = L(inside, 'reach') / (c.aoRadius * 0.2);
      keep = L(inside, 'keep');
      ao.setDepthTexture(depth);
      ao.render(gl, input, null);
      return L(inside, 'intensity');
    },
    dispose() {
      for (const q of ['effectShaderQuad', 'copyQuad', 'accumulationQuad', 'depthDownsampleQuad'])
        ao[q]?.material.dispose();
      for (const m of [
        'standardDenoiseMaterial',
        'neuralDenoiseMaterial',
        'standardCompositerMaterial',
        'neuralCompositerMaterial',
      ])
        ao[m]?.dispose();
      for (const t of [
        'writeTargetInternal',
        'readTargetInternal',
        'outputTargetInternal',
        'accumulationRenderTarget',
        'depthDownsampleTarget',
      ])
        ao[t]?.dispose();
      ao.depthMipAtlas.releaseTarget();
      ao.depthMipAtlas.quad.material.dispose();
      ao.bluenoise.dispose();
      input.texture.dispose();
    },
  };
}
