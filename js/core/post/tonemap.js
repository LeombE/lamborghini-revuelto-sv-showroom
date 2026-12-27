// Tone mapping: AgX as the base, plus a little contrast and saturation (called the "final" curve below). This is the
// only definition in the project; the test level, which draws straight to the screen, uses the same curve, so colors
// match across all four quality levels.
//
// Measured comparison (final image colors, 0–255; ×n = the same paint lit n times as brightly; ° = hue shift); the
// curve was then chosen by eye on the blockout car:
//                        ×1            ×2                ×4                 ×8
//   Lava red      ACES   (175,0,11)    (231,0,28)        (255,76,55) 3°     (255,139,97) 13°
//                 AgX    (171,47,39)   (206,80,68)       (235,116,101)      (255,152,136)     too gray, like chalk
//                 final  (208,0,0)     (255,38,30)       (255,101,74) 5°    (255,153,125) 8°
//   Pearl orange  ACES   (234,102,23)  (255,158,56) 20°  (255,203,106) 40°
//                        turns into a yellow car as soon as it is lit: the main reason not to use ACES
//                 final  (247,105,17)  (255,152,75) 13°  (255,191,129) 23°
//   Silver paint highlights, white walls
//                 ACES   1.0→226, 2→242, 4→250, squeezed into one patch of white
//                 final  1.0→215, 2→235, 4→246, bright areas still show gradation
// Conclusion: reds are as saturated as with ACES, and highlights roll off over a longer range without drifting into
// another color. Middle gray 0.18 comes out at 130 (51%), within the 45–55% set by docs/CONTRACT.md; a black of 0.02
// comes out at 28, so detail stays visible in the black interior.
import * as THREE from 'three';
// Contrast below and above middle gray, saturation, pivot (middle gray on the log curve)
export const LOOK = { shadow: 1.2, light: 1.3, saturation: 1.35, pivot: 0.4587 };
const f = (v) => v.toFixed(4);
const P = f(LOOK.pivot);
const Q = f(1 - LOOK.pivot);
const STUB = /vec3 CustomToneMapping\( vec3 color \) \{ return color; \}/;
const CODE = /* glsl */ `
  vec3 CustomToneMapping( vec3 color ) {
    const mat3 IN = mat3( 0.856627153315983, 0.137318972929847, 0.11189821299995, 0.0951212405381588,
        0.761241990602591, 0.0767994186031903, 0.0482516061458583, 0.101439036467562, 0.811302368396859 );
    const mat3 OUT = mat3( 1.1271005818144368, -0.1413297634984383, -0.14132976349843826, -0.11060664309660323,
        1.157823702216272, -0.11060664309660294, -0.016493938717834573, -0.016493938717834257, 1.2519364065950405 );
    color = IN * ( LINEAR_SRGB_TO_LINEAR_REC2020 * ( color * toneMappingExposure ) );
    color = clamp( ( log2( max( color, 1e-10 ) ) + 12.47393 ) / 16.5, 0.0, 1.0 );
    color = clamp( agxDefaultContrastApprox( color ), 0.0, 1.0 );
    // Add contrast with middle gray as the pivot; both ends level off smoothly, so shadows are not crushed and
    // highlights do not clip
    color = mix( ${P} * pow( color / ${P}, vec3( ${f(LOOK.shadow)} ) ), 1.0 - ${Q}
        * pow( ( 1.0 - color ) / ${Q}, vec3( ${f(LOOK.light)} ) ), step( ${P}, color ) );
    color = mix( vec3( dot( color, vec3( 0.2126, 0.7152, 0.0722 ) ) ), color, ${f(LOOK.saturation)} );
    color = LINEAR_REC2020_TO_LINEAR_SRGB * pow( max( OUT * color, 0.0 ), vec3( 2.2 ) );
    return clamp( color, 0.0, 1.0 );
  }
`;
if (!STUB.test(THREE.ShaderChunk.tonemapping_pars_fragment))
  console.warn('[render] the custom tone mapping hook in three has changed, check tonemap.js');
THREE.ShaderChunk.tonemapping_pars_fragment = THREE.ShaderChunk.tonemapping_pars_fragment.replace(STUB, CODE);
export const TONEMAPPING = THREE.CustomToneMapping;
