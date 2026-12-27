// Shader patches. They change a few sections of three's built-in physical material; lighting, shadows and tone mapping
// still go through three's own pipeline.
// There are five families, each compiled only once; all differences between materials come from uniforms:
//   paint = metallic paint   carbon = carbon fiber   solid = other opaque surfaces   glass   lamp
// Detail textures are projected in object coordinates (m): the pattern moves with a part as it rotates, the scale
// matches the GLB convention of 1 UV = 1 m, and there is no aliasing at UV seams.
// When LITE is defined (test quality level), all detail is skipped, leaving only the base color and the most basic
// lighting.
import * as THREE from 'three';

const VERT = {
  pars: /* glsl */ `
    varying vec3 vPo, vNo, vPw;
    varying vec2 vUvm;
  `,
  main: /* glsl */ `
    vPo = position * length( modelMatrix[ 0 ].xyz );
    vNo = normal;
    vUvm = uv;
    vPw = ( modelMatrix * vec4( transformed, 1.0 ) ).xyz;
  `,
};

// ---------- Shared code ----------
const COMMON = /* glsl */ `
  varying vec3 vPo, vNo, vPw;
  varying vec2 vUvm;
  uniform mat3 normalMatrix;
  uniform sampler2D tDetail, tNoise;
  uniform samplerCube tCabin;
  // x: has cabin reflections, y: coarsest mip, z: specular gain, w: diffuse gain (larger, as eyes adapt to the
  // dark cabin)
  uniform vec4 uCabin;
  uniform vec4 uGen; // x: use cabin reflections, y: use the mesh's own UVs, z and w: unused
  uniform vec4 uDet; // x: repeats per meter, y: bump, z: groove darkening, w: tone variation
  #define SLOPE( v ) ( ( v ) * 2.0078740 - 1.0078740 )
  // Which reflections this pixel uses; how much sky light it sees (0 = fully blocked); clear coat normal
  float gInside, gOpen = 1.0;
  vec3 gCoatN;

  // Triplanar projection: sample once from each of three planes and blend by the normal direction
  struct Tri { vec3 n, w, dx, dy, tu, tv; vec2 ux, uy; };
  Tri triSetup() {
    Tri q;
    q.dx = dFdx( vPo );
    q.dy = dFdy( vPo );
    q.ux = dFdx( vUvm );
    q.uy = dFdy( vUvm );
    q.n = dot( vNo, vNo ) > 0.25 ? normalize( vNo ) : normalize( cross( q.dx, q.dy ) );
  #ifdef DOUBLE_SIDED
    if ( ! gl_FrontFacing ) q.n = - q.n;
  #endif
    vec3 a = q.n * q.n;
    a *= a;
    a *= a;
    q.w = a / ( a.x + a.y + a.z );
    vec3 r = cross( q.dy, q.n ), s = cross( q.n, q.dx );
    q.tu = r * q.ux.x + s * q.uy.x;
    q.tv = r * q.ux.y + s * q.uy.y;
    q.tu /= max( length( q.tu ), 1e-12 );
    q.tv /= max( length( q.tv ), 1e-12 );
    return q;
  }
  // g = height gradient in object coordinates
  vec4 triTex( sampler2D t, Tri q, float k, out vec3 g ) {
    vec4 c = vec4( 0.0 ), s;
    g = vec3( 0.0 );
    if ( uGen.y > 0.5 ) {
      s = textureGrad( t, vUvm * k, q.ux * k, q.uy * k );
      g = q.tu * SLOPE( s.r ) + q.tv * SLOPE( s.g );
      return s;
    }
    if ( q.w.x > 0.02 ) {
      s = textureGrad( t, vPo.zy * k, q.dx.zy * k, q.dy.zy * k );
      c += q.w.x * s;
      g += q.w.x * vec3( 0.0, SLOPE( s.g ), SLOPE( s.r ) );
    }
    if ( q.w.y > 0.02 ) {
      s = textureGrad( t, vPo.xz * k, q.dx.xz * k, q.dy.xz * k );
      c += q.w.y * s;
      g += q.w.y * vec3( SLOPE( s.r ), 0.0, SLOPE( s.g ) );
    }
    if ( q.w.z > 0.02 ) {
      s = textureGrad( t, vPo.xy * k, q.dx.xy * k, q.dy.xy * k );
      c += q.w.z * s;
      g += q.w.z * vec3( SLOPE( s.r ), SLOPE( s.g ), 0.0 );
    }
    return c;
  }
  // Uses only the dominant plane (for carbon weave and flakes); returns the texture coordinates and the two axes.
  // The axis signs follow the facing direction, so the twill continues around corners.
  vec2 planar( Tri q, out vec3 U, out vec3 V, out vec2 dx, out vec2 dy ) {
    if ( uGen.y > 0.5 ) {
      U = q.tu;
      V = q.tv;
      dx = q.ux;
      dy = q.uy;
      return vUvm;
    }
    vec3 s = mix( vec3( 1.0 ), vec3( - 1.0 ), lessThan( q.n, vec3( 0.0 ) ) );
    V = vec3( 0.0, 1.0, 0.0 );
    if ( q.w.x > max( q.w.y, q.w.z ) ) U = vec3( 0.0, 0.0, - s.x );
    else if ( q.w.y > q.w.z ) { U = vec3( 1.0, 0.0, 0.0 ); V = vec3( 0.0, 0.0, - s.y ); }
    else U = vec3( s.z, 0.0, 0.0 );
    dx = vec2( dot( q.dx, U ), dot( q.dx, V ) );
    dy = vec2( dot( q.dy, U ), dot( q.dy, V ) );
    return vec2( dot( vPo, U ), dot( vPo, V ) );
  }
  // Tilts the normal downhill and returns it in camera coordinates
  vec3 bend( Tri q, vec3 g ) {
    return normalize( normalMatrix * normalize( q.n - g + q.n * dot( g, q.n ) ) );
  }
`;

// Reflection sampling: cabin materials read the cabin map, with the direction corrected for a box-shaped room so that
// nearby reflections change with position; everything else reads the scene's environment map
const ENV = /* glsl */ `
  #ifdef USE_ENVMAP
  vec3 envAt( vec3 d, float r ) {
    float k = r * ( 2.0 - r ), open = gOpen;
    if ( gInside * uCabin.x > 0.5 ) {
  #ifndef LITE
      const vec3 lo = vec3( -0.82, 0.08, -0.68 ), hi = vec3( 0.82, 1.17, 1.30 );
      vec3 p = clamp( vPw, lo + 0.03, hi - 0.03 ),
        e = mix( d, vec3( 1e-4 ), vec3( lessThan( abs( d ), vec3( 1e-4 ) ) ) ),
        t = max( ( lo - p ) / e, ( hi - p ) / e );
      d = normalize( mix( p + e * min( t.x, min( t.y, t.z ) ) - vec3( 0.0, 0.86, 0.12 ), d, 0.65 * r ) );
  #endif
      vec3 c = textureLod( tCabin, d, uCabin.y * k ).rgb;
  #ifndef LITE
      // Diffuse: light bounces around the cabin, so surfaces facing away also get light from the windshield
      if ( r > 0.9 ) c = mix( c, textureLod( tCabin, vec3( 0.0, 0.35, 0.94 ), uCabin.y ).rgb, 0.42 );
  #endif
      // Less sky light closer to the floor
      return c * open
          * mix( uCabin.z, uCabin.w * ( 0.40 + 0.60 * smoothstep( 0.12, 0.72, vPw.y ) ), smoothstep( 0.25, 1.0, r ) );
    }
  #ifdef ENVMAP_TYPE_PMREM
    return textureLod( envMap, envMapRotation * d, ENVMAP_MAX_LOD * k ).rgb * envMapIntensity * open;
  #else
    return vec3( 0.0 );
  #endif
  }
  vec3 getIBLIrradiance( const in vec3 normal ) {
    return PI * envAt( transformNormalByInverseViewMatrix( normal, viewMatrix ), 1.0 );
  }
  vec3 getIBLRadiance( const in vec3 viewDir, const in vec3 normal, const in float roughness ) {
    vec3 r = reflect( - viewDir, normal );
    r = normalize( mix( r, normal, pow4( roughness ) ) );
    return envAt( transformDirectionByInverseViewMatrix( r, viewMatrix ), roughness );
  }
  #ifdef USE_ANISOTROPY
  // A bundle of fibers does not reflect a point but an arc perpendicular to the fibers: take three samples along
  // the arc. fib = fiber direction.
  vec3 getIBLAnisotropyRadiance( const in vec3 viewDir, const in vec3 normal, const in float roughness,
      const in vec3 fib, const in float anis ) {
    vec3 n = normalize( normal - fib * dot( normal, fib ) * anis ),
      b = cross( fib, n ) * anis * 0.55,
      c = getIBLRadiance( viewDir, n, roughness );
  #ifdef LITE
    return c;
  #else
    return c * 0.36 + ( getIBLRadiance( viewDir, normalize( n + b ), roughness )
        + getIBLRadiance( viewDir, normalize( n - b ), roughness ) ) * 0.32;
  #endif
  }
  #endif
  #endif
`;

// ---------- Paint: dark pigment + metallic flakes + clear coat ----------
const PAINT = {
  pars: /* glsl */ `
    // x: flake size (m), y: sparkle strength, z: orange peel, w: light-dark contrast
    uniform vec3 uPigment, uFlake;
    uniform vec4 uPaint;
    vec3 hash3( ivec3 c ) {
      uvec3 v = uvec3( c ) * 1664525u + 1013904223u;
      v.x += v.y * v.z;
      v.y += v.z * v.x;
      v.z += v.x * v.y;
      v ^= v >> 16u;
      v.x += v.y * v.z;
      v.y += v.z * v.x;
      v.z += v.x * v.y;
      return vec3( v ) * 2.3283064e-10;
    }
    // One layer of flakes: one flake per cell, with random size, position and tilt. xy = tilt, z = brightness
    // difference, w = whether there is a flake.
    vec4 flakes( vec2 p, float lv, float px ) {
      float s = uPaint.x * exp2( lv ), a = lv * 2.4 + 0.5, c = cos( a ), d = sin( a ), e = px / s * 0.6 + 0.02;
      vec2 q = mat2( c, d, - d, c ) * p / s;
      ivec2 i = ivec2( floor( q ) );
      vec3 r = hash3( ivec3( i, int( lv ) + 5 ) ), t = hash3( ivec3( i.yx, int( lv ) + 91 ) );
      float rad = mix( 0.30, 0.56, r.z );
      float m = 1.0 - smoothstep( rad - e, rad + e, length( fract( q ) - 0.5 - ( r.xy - 0.5 ) * 0.35 ) ),
        h = sqrt( - 2.0 * log( max( t.x, 2e-3 ) ) ),
        o = t.y * 6.2832;
      return vec4( h * cos( o ), h * sin( o ), t.z * 2.0 - 1.0, 1.0 ) * m;
    }
  `,
  normal: /* glsl */ `
    gCoatN = nonPerturbedNormal;
    float pNear = 0.0, pView = saturate( dot( nonPerturbedNormal, normalize( vViewPosition ) ) );
    #ifndef LITE
    {
      Tri q = triSetup();
      vec3 U, V, g;
      vec2 dx, dy, p = planar( q, U, V, dx, dy );
      // The displayed flake size grows with distance so that every sparkle covers about two pixels. Each step up in
      // size is a step down in strength, so from afar the paint is naturally smooth and does not flicker like
      // static.
      float px = max( length( q.dx ), length( q.dy ) ),
        lv = max( 0.0, log2( px * 2.2 / uPaint.x ) ),
        l0 = floor( lv );
      if ( l0 < 5.0 ) {
        vec4 f = mix( flakes( p, l0, px ) * exp2( - 0.95 * l0 ), flakes( p, l0 + 1.0, px )
            * exp2( - 0.95 * l0 - 0.95 ), smoothstep( 0.25, 0.9, lv - l0 ) ) * uPaint.y;
        g = U * f.x + V * f.y;
        normal = normalize( normalMatrix * normalize( q.n + ( g - q.n * dot( g, q.n ) ) * 0.13 ) );
        diffuseColor.rgb = max( mix( diffuseColor.rgb, uFlake, saturate( f.w * 0.22 ) ) * ( 1.0 + f.z * 0.30 ), 0.0 );
        pNear = saturate( exp2( - 0.95 * lv ) * uPaint.y );
      }
      // Orange peel: undulations of about 8 mm
      if ( px < 0.004 ) { triTex( tNoise, q, 9.0, g ); gCoatN = bend( q, g * uPaint.z ); }
    }
    #endif
    roughnessFactor = mix( roughnessFactor, roughnessFactor * 0.62, pNear );
    diffuseColor.rgb *= mix( 1.0 - uPaint.w, 1.0, smoothstep( 0.05, 0.85, pView ) );
  `,
  material: /* glsl */ `
    material.diffuseContribution = uPigment;
    material.specularColor = vec3( 0.0 );
    material.specularColorBlended = diffuseColor.rgb;
    material.specularF90 = max3( diffuseColor.rgb );
    material.clearcoatF0 = vec3( 0.045 );
  `,
  // Real flakes tilt in all directions, so the sun highlight is lower and wider than on ideal metal; otherwise silver
  // paint blows out
  after: 'reflectedLight.directSpecular *= 0.72;',
};

// ---------- Carbon fiber ----------
// Two perpendicular sets of fibers, each reflecting an arc, so light and dark alternate with the viewing angle
const CARBON = {
  pars: /* glsl */ `
    uniform vec4 uCarbon; // x: anisotropy, y: slight waviness of the clear coat
    vec3 cFibre;
    float cAnis;
  `,
  normal: /* glsl */ `
    gCoatN = nonPerturbedNormal;
    cFibre = vec3( 1.0, 0.0, 0.0 );
    cAnis = 0.0;
    #ifndef LITE
    {
      Tri q = triSetup();
      vec3 U, V, g;
      vec2 dx, dy, p = planar( q, U, V, dx, dy );
      // +1 vertical tow, -1 horizontal tow; far away the mips blend to 0, which falls back to an even dark gray
      vec4 w = textureGrad( tDetail, p * uDet.x, dx * uDet.x * 1.25, dy * uDet.x * 1.25 );
      float f = w.r * 2.0 - 1.0;
      normal = bend( q, ( U * ( w.g * 1.00394 - 0.50394 ) + V * ( w.b * 1.00394 - 0.50394 ) ) * uDet.y );
      vec3 t = normalMatrix * ( f > 0.0 ? V : U );
      cFibre = normalize( t - normal * dot( t, normal ) );
      cAnis = uCarbon.x * smoothstep( 0.05, 0.7, abs( f ) );
      diffuseColor.rgb *= mix( 1.0, w.a * 1.34, uDet.z );
      if ( uCarbon.y > 0.0 && max( length( q.dx ), length( q.dy ) ) < 0.004 ) {
        triTex( tNoise, q, 7.0, g );
        gCoatN = bend( q, g * uCarbon.y );
      }
    }
    #endif
  `,
  material: /* glsl */ `
    material.anisotropy = cAnis;
    material.anisotropyB = cFibre;
    material.anisotropyT = normalize( cross( cFibre, normal ) + vec3( 1e-6 ) );
    material.alphaT = mix( pow2( material.roughness ), 1.0, pow2( cAnis ) );
    material.clearcoatF0 = vec3( 0.045 );
  `,
};

// ---------- Other opaque surfaces: leather, suede, plastic, rubber, metal... ----------
const SOLID = {
  pars: /* glsl */ `
    // Large-scale mottling; x: repeats per meter, y: tone, z: normal tilt (nap/orange peel), w: roughness
    uniform vec4 uMac;
    uniform vec4 uFuzz; // Fuzz rim; rgb: color added at grazing angles, w: how narrow the rim is
    uniform vec4 uDir; // Brushing direction; the exhaust tip borrows it to store its center, half width and half height
    uniform vec3 uTrim; // Color of the exhaust tip surround, follows the paint
    // x: type (1 brake disc, 2 exhaust, 3 honeycomb, 4 brushed, 5 tire, 6 stitching, 7 rim); y z w: parameters
    uniform vec4 uKind;
    // Interference color of the oxide film on metal, d = film thickness (nm)
    vec3 oxide( float d ) { return 0.56 + 0.44 * cos( 4.0 * PI * 2.35 * d / vec3( 640.0, 540.0, 455.0 ) ); }
  `,
  normal: /* glsl */ `
    #ifndef LITE
    {
      Tri q = triSetup();
      vec3 g, tilt = vec3( 0.0 );
      float cav = 1.0, tone = 0.0, r = roughnessFactor;
      if ( uDet.x > 0.0 ) {
        vec4 d = triTex( tDetail, q, uDet.x, g );
        tilt += g * uDet.y;
        cav = 1.0 - uDet.z * ( 1.0 - d.b );
        tone = ( d.a - 0.5 ) * uDet.w;
        r += ( 1.0 - cav ) * 0.25;
      }
      if ( uMac.x > 0.0 ) {
        vec4 m = triTex( tNoise, q, uMac.x, g );
        tilt += g * uMac.z;
        tone += ( m.b - 0.5 ) * uMac.y;
        r += ( m.b - 0.5 ) * uMac.w;
      }
      if ( uKind.x > 0.5 ) {
        if ( uKind.x < 1.5 ) {
          // Carbon-ceramic brake disc: fine concentric lines, chopped-fiber speckles, hairline cracks
          float R = length( vPo.yz ), f = smoothstep( 0.6, 0.9, abs( q.n.x ) );
          vec3 e = vec3( 0.0, vPo.yz / max( R, 1e-4 ) );
          vec4 a = texture2D( tNoise, vec2( R * 34.0, e.y * 0.02 ) ), b = triTex( tNoise, q, 26.0, g );
          tilt += e * SLOPE( a.r ) * uKind.y * f;
          tone += ( b.a - 0.5 ) * 0.9 + ( b.b - 0.5 ) * 0.35 + ( a.b - 0.5 ) * 0.3 * f;
          r += ( b.b - 0.5 ) * 0.12;
        } else if ( uKind.x < 2.5 ) {
          // Exhaust: dark metal, heat-tinted a faint blue-violet at the outlet; the hexagonal surround is uTrim
          float d = 1.0 - saturate( ( vPw.z - uKind.y ) / uKind.z );
          vec4 b = triTex( tNoise, q, 5.0, g );
          vec2 e = abs( vec2( abs( vPw.x ) - uDir.x, vPw.y - uDir.y ) ) / max( uDir.zw, vec2( 1e-3 ) );
          diffuseColor.rgb *= mix( vec3( 1.0 ), oxide( 58.0 * pow2( d ) * ( 0.75 + b.b * 0.5 ) ) * 1.6, uKind.w * 0.22
              * smoothstep( 0.1, 0.6, d ) );
          diffuseColor.rgb = mix( diffuseColor.rgb, uTrim * ( 0.75 + b.b * 0.5 ), uKind.w
              * smoothstep( 0.60, 0.78, max( e.y, e.x + 0.4 * e.y ) )
              * ( 0.16 + 0.84 * smoothstep( 0.90, 0.97, d ) ) );
          // Honeycomb grille: dark inside the holes, a bright ridge around each one
        } else if ( uKind.x < 3.5 ) {
          vec3 U, V;
          vec2 dx, dy, p = planar( q, U, V, dx, dy ) / uKind.y;
          vec2 s = vec2( 1.0, 1.7320508 ),
            h = s * 0.5,
            a = mod( p, s ) - h,
            b = mod( p - h, s ) - h,
            c = dot( a, a ) < dot( b, b ) ? a : b,
            t = abs( c );
          float e = 0.5 - max( t.x, dot( t, h ) ),
            w = ( length( dx ) + length( dy ) ) / uKind.y,
            hole = smoothstep( uKind.z - w, uKind.z + w, e ),
            rim = hole * ( 1.0 - smoothstep( uKind.z, uKind.z + 0.12 + w, e ) );
          diffuseColor.rgb *= 1.0 - 0.94 * hole;
          tilt += ( U * c.x + V * c.y ) * rim * 1.6;
          r = mix( r, 1.0, hole * ( 1.0 - rim ) );
          // Brushed metal: fine scratches in one direction
        } else if ( uKind.x < 4.5 ) {
          vec3 c = cross( q.n, uDir.xyz ), k = normalize( c + vec3( 1e-5 ) );
          vec4 a = texture2D( tNoise, vec2( dot( vPo, k ) * uKind.z, dot( vPo, uDir.xyz ) * uKind.z * 0.012 ) );
          float f = smoothstep( 0.1, 0.5, length( c ) );
          tilt += k * SLOPE( a.r ) * uKind.y * f;
          tone += ( a.b - 0.5 ) * 0.28 * f;
          // Tire: fine concentric mold lines on the sidewall, and a more matte tread
        } else if ( uKind.x < 5.5 ) {
          float R = length( vPo.yz ), f = smoothstep( 0.55, 0.85, abs( q.n.x ) );
          vec3 e = vec3( 0.0, vPo.yz / max( R, 1e-4 ) );
          vec4 a = texture2D( tNoise, vec2( R * 11.0, 0.4 + e.y * 0.05 ) );
          tilt += e * SLOPE( a.r ) * uKind.y * f;
          tone += ( a.b - 0.5 ) * 0.3 * f;
          r += 0.10 * ( 1.0 - f );
          // Stitching: strands twisted together
        } else if ( uKind.x < 6.5 ) {
          float s = dot( vPo, vec3( 0.66, 0.52, 0.55 ) ) * 6.2832 / uKind.y, w = saturate( 1.4 - fwidth( s ) * 0.35 );
          tilt += q.n.yzx * cos( s ) * 0.35 * w;
          cav *= 1.0 - 0.45 * w * saturate( 0.5 - 0.5 * sin( s ) );
        } else {
          // Rim: the barrel's inner wall faces the axle and gets no light, so it darkens with depth. y: x of the
          // outer edge, z: barrel radius
          float R = length( vPo.yz ), a = - dot( q.n.yz, vPo.yz ) / max( R, 1e-4 );
          gOpen = 1.0 - 0.92 * smoothstep( 0.15, 0.6, a ) * smoothstep( 0.012, 0.07, abs( vPo.x - uKind.y ) )
              * smoothstep( 0.70, 0.82, R / uKind.z );
        }
      }
      normal = bend( q, tilt );
      float v = 1.0 - saturate( dot( normal, normalize( vViewPosition ) ) );
      diffuseColor.rgb = max( ( diffuseColor.rgb + uFuzz.rgb * pow( v, uFuzz.w ) ) * cav * ( 1.0 + tone ), 0.0 );
      roughnessFactor = clamp( r, 0.0, 1.0 );
    }
    #endif
  `,
  material: '',
};

// ---------- Glass ----------
// Only the reflection is drawn; blending multiplies what shows through by the glass color (see materials.js)
const GLASS = {
  pars: /* glsl */ `
// x = 1: car window (inner and outer faces differ), y: inner reflection strength, z: overall reflection
// strength
uniform vec4 uGlass;`,
  normal: /* glsl */ `
    float gFade = 1.0;
    // Camera and cabin on the same side of the glass = inner face: it mirrors the dim cabin, not the showroom, or
    // the view out would look hazy
    {
      vec3 n = transformNormalByInverseViewMatrix( normal, viewMatrix );
      float s = dot( n, normalize( cameraPosition - vPw ) ) * dot( n, normalize( vec3( 0.0, 0.70, 0.15 ) - vPw ) ),
        k = uGlass.x * smoothstep( - 0.02, 0.02, s );
      gInside = step( 0.5, k );
      gFade = mix( 1.0, uCabin.x > 0.5 ? uGlass.y : uGlass.y * 0.2, k );
    }
  `,
  material: /* glsl */ `
material.diffuseContribution = vec3( 0.0 );`,
  output: /* glsl */ `
outgoingLight *= gFade * uGlass.z; diffuseColor.a = 1.0;`,
};

// ---------- Lamps ----------
// Rows of small prisms inside, offset slightly inward to give a sense of depth
const LAMP = {
  pars: /* glsl */ `
uniform vec4 uLamp; // x: prism size (m), y: prism contrast, z: depth (m), w: edge darkening`,
  normal: /* glsl */ `
    float lGlow = 1.0;
    #ifndef LITE
    {
      Tri q = triSetup();
      vec3 e = normalize( vViewPosition ) * normalMatrix, U, V;
      vec2 dx, dy;
      e = normalize( e );
      float c = max( dot( e, q.n ), 0.0 );
      vec2 p = planar( q, U, V, dx, dy );
      p -= vec2( dot( e, U ), dot( e, V ) ) * uLamp.z / ( 0.6 + c );
      p /= uLamp.x;
      float w = ( length( dx ) + length( dy ) ) / uLamp.x, k = uLamp.y * ( 1.0 - smoothstep( 0.35, 1.1, w ) );
      vec2 s = vec2( 1.0, 1.7320508 ),
        h = s * 0.5,
        a = mod( p, s ) - h,
        b = mod( p - h, s ) - h,
        o = dot( a, a ) < dot( b, b ) ? a : b,
        t = abs( o );
      float d = max( t.x, dot( t, h ) ) * 2.0;
      lGlow = ( 1.0 + k * ( 0.5 - d * d ) ) * mix( 1.0 - uLamp.w, 1.0, sqrt( c ) );
      diffuseColor.rgb *= 1.0 + k * 0.8 * ( 0.4 - d * d );
      normal = normalize( normalMatrix * normalize( q.n + ( U * o.x + V * o.y ) * k * 0.6 ) );
      // The brightest core of a red lamp shifts toward orange-white; only its edges are true red (photos 48, 53)
      totalEmissiveRadiance.gb += totalEmissiveRadiance.r * vec2( 0.21, 0.12 ) * pow( c, 4.0 )
          * step( emissive.g * 4.0, emissive.r );
    }
    #endif
    totalEmissiveRadiance *= lGlow;
  `,
  material: '',
};

const FAMILY = { paint: PAINT, carbon: CARBON, solid: SOLID, glass: GLASS, lamp: LAMP };

// Installs the patch on a material. The objects in uniforms are referenced directly, so changing value later takes
// effect without a recompile.
export function patch(material, family, uniforms) {
  const f = FAMILY[family];
  material.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, uniforms);
    const swap = (src, find, to) => {
      if (!src.includes(find)) console.warn('[materials] not found in the shader:', find);
      return src.replace(find, () => to);
    };
    const after = (src, name, add) => swap(src, `#include <${name}>`, `#include <${name}>\n${add}`);
    s.vertexShader = after(after(s.vertexShader, 'common', VERT.pars), 'begin_vertex', VERT.main);
    let c = after(s.fragmentShader, 'common', COMMON + f.pars);
    c = swap(c, '#include <envmap_physical_pars_fragment>', ENV);
    c = swap(c, '#include <clipping_planes_fragment>', 'gInside = uGen.x;\n#include <clipping_planes_fragment>');
    c = after(c, 'normal_fragment_maps', f.normal);
    if (material.clearcoat > 0) c = after(c, 'clearcoat_normal_fragment_maps', 'clearcoatNormal = gCoatN;');
    c = after(c, 'lights_physical_fragment', f.material);
    // The metallic flake layer of the paint has two highlights, one narrow and one wide; a single one would look like
    // plastic
    if (family === 'paint')
      c = swap(
        c,
        '#include <lights_fragment_maps>',
        THREE.ShaderChunk.lights_fragment_maps.replace(
          'radiance += iblRadiance;',
          `#ifndef LITE
  iblRadiance = mix( iblRadiance, getIBLRadiance( geometryViewDir, nonPerturbedNormal, 0.72 ), 0.30 );
#endif
  radiance += iblRadiance;`,
        ),
      );
    if (f.after) c = after(c, 'lights_fragment_end', f.after);
    if (f.output) c = swap(c, '#include <opaque_fragment>', f.output + '\n#include <opaque_fragment>');
    s.fragmentShader = c;
  };
  material.customProgramCacheKey = () => 'car-' + family;
  return material;
}
