// Concrete surfaces: turns the planes from layout.js into meshes, then defines the material for the walls, pillars,
// ceiling and floor. Diffuse light comes from the offline-baked lightmap (light from the sky + bounces + soft shadows);
// dynamic light such as the direct key light and the car's lights is added in real time by three's lights.
import * as THREE from 'three';
import { DOOR, packCharts, vec as V } from './layout.js';
import { AIR_GLSL } from './air.js';

// ---------- Geometry ----------
// Each vertex carries: normal, tangent, wall coordinates (m), lightmap coordinates, kind/random seed/width
export function buildGeometry(faces) {
  const atlas = packCharts(faces);
  const out = { wall: { p: [], n: [], t: [], m: [], l: [], i: [], x: [] }, floor: null };
  out.floor = { p: [], n: [], t: [], m: [], l: [], i: [], x: [] };
  const lm = (f, p) => {
    const a = V.dot(f.eu, f.eu);
    const b = V.dot(f.eu, f.ev);
    const c = V.dot(f.ev, f.ev);
    const d = a * c - b * b;
    const r = V.sub(p, f.o);
    const u = V.dot(r, f.eu);
    const v = V.dot(r, f.ev);
    return [
      (f.chart.x + ((c * u - b * v) / d) * f.chart.w) / atlas.width,
      (f.chart.y + ((a * v - b * u) / d) * f.chart.h) / atlas.height,
    ];
  };
  const vert = (o, f, p, n = f.n) => {
    const r = V.sub(p, f.uo);
    o.p.push(...p);
    o.n.push(...n);
    o.t.push(...f.t);
    o.m.push(V.dot(r, f.t), V.dot(r, f.b));
    o.l.push(...lm(f, p));
    o.i.push(f.kind, f.seed, f.w);
    return o.p.length / 3 - 1;
  };
  const poly = (o, f, pts, ns) => {
    const k = pts.map((p, i) => vert(o, f, p, ns?.[i]));
    for (let i = 1; i < k.length - 1; i++) o.x.push(k[0], k[i], k[i + 1]);
  };
  const C = 0.022;
  const slabs = new Map();
  for (const f of faces) {
    const o = f.kind === 4 ? out.floor : out.wall;
    if (f.kind !== 1) {
      for (const pts of f.pts) poly(o, f, pts);
      continue;
    }
    if (!slabs.has(f.slab)) slabs.set(f.slab, []);
    slabs.get(f.slab).push(f);
    const [a, b, b1, a1] = f.pts[0];
    const c = V.mul(f.t, C);
    const k = V.mul(f.t, -C);
    poly(o, f, [V.add(a, c), V.add(b, k), V.add(b1, k), V.add(a1, c)]);
  }
  // Round off the four edges of each leaning pillar with a small 2 cm radius, split between the faces on either side,
  // so the edges catch realistic highlights
  for (const fs of slabs.values())
    fs.forEach((f, i) => {
      const g = fs[(i + 3) % 4];
      const [a, , , a1] = f.pts[0];
      const n = V.norm(V.add(f.n, g.n));
      const at = (p, s) =>
        [V.add(p, V.mul(g.t, -C)), V.add(p, V.mul(V.add(f.t, V.mul(g.t, -1)), C * 0.36)), V.add(p, V.mul(f.t, C))][s];
      poly(out.wall, g, [at(a, 0), at(a, 1), at(a1, 1), at(a1, 0)], [g.n, n, n, g.n]);
      poly(out.wall, f, [at(a, 1), at(a, 2), at(a1, 2), at(a1, 1)], [n, f.n, f.n, n]);
    });
  const geo = (o) => {
    const g = new THREE.BufferGeometry();
    const A = (n, a, s) => g.setAttribute(n, new THREE.Float32BufferAttribute(a, s));
    A('position', o.p, 3);
    A('normal', o.n, 3);
    A('aT', o.t, 3);
    A('aM', o.m, 2);
    A('aLm', o.l, 2);
    A('aInfo', o.i, 3);
    g.setIndex(o.x);
    return g;
  };
  return { wall: geo(out.wall), floor: geo(out.floor), atlas };
}

// ---------- Shaders ----------
const VERT_PARS = /* glsl */ `
  attribute vec3 aT;
  attribute vec2 aM, aLm;
  attribute vec3 aInfo;
  varying vec2 vM, vLm;
  varying vec3 vInfo, vT, vB, vWp;
  varying vec4 vClip;
  void main() {
`;
const VERT_MAIN = /* glsl */ `
  #include <begin_vertex>
  vM = aM;
  vLm = aLm;
  vInfo = aInfo;
  vT = normalize(normalMatrix * aT);
  vB = normalize(normalMatrix * cross(normal, aT));
  vWp = (modelMatrix * vec4(position, 1.0)).xyz;
`;

const PARS = /* glsl */ `
  varying vec2 vM, vLm;
  varying vec3 vInfo, vT, vB, vWp;
  uniform sampler2D uConc, uLmDir;
  uniform sampler2DArray uLm;
  uniform vec4 uMood; // x daytime ambient light, y sun, z night lights, w time
  uniform float uSunGain; // The key light is toned down for the car body; this restores it when lighting the building
  const float TILE = 2.6;
  float sat(float x) { return clamp(x, 0.0, 1.0); }
  vec2 h22(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.xx + q.yz) * q.zy);
  }
  // Anti-aliased thin line
  float line(float d, float w, float fw) {
    return sat((w - d) / max(fw, 1e-4) + 0.5) * min(1.0, 2.0 * w / max(fw, 1e-4));
  }
  vec4 conc(vec2 p, vec2 dx, vec2 dy) { return textureGrad(uConc, p / TILE, dx / TILE, dy / TILE); }
  struct Surf {
    vec3 alb;
    float rough;
    vec2 dn;
    float ao;
    float gloss;
  };
`;

const WALL_SURF = /* glsl */ `
  // Entrance door: four vertically ribbed steel panels in a steel frame, with a kick plate along the bottom, a
  // flat rail at waist height and handles on both sides of the center gap. All the relief is drawn in the shader
  // and adds no polygons
  Surf door(vec2 p, vec2 dx, vec2 dy, float fw) {
    // Frame width, kick plate height, bottom and top of the rail, rib spacing
    const float FR = 0.11, KICK = 0.30, LO = 0.98, HI = 1.18, PITCH = 0.2;
    Surf s;
    vec2 size = vec2(DOOR_W, DOOR_H);
    float leaf = (size.x - 2.0 * FR) / 4.0,
      qx = p.x - FR,
      i = clamp(floor(qx / leaf), 0.0, 3.0),
      fx = qx - i * leaf,
      d = min(fx, leaf - fx),
      top = size.y - FR;
    vec2 r = h22(vec2(i, 3.0));
    vec4 a = conc(p * vec2(0.6, 0.22) + r * 9.0, dx * vec2(0.6, 0.22), dy * vec2(0.6, 0.22)),
      b = conc(p * 2.7 + r, dx * 2.7, dy * 2.7);
    float tone = (a.r - 0.5) * 0.42 + (b.r - 0.5) * 0.20, edge = min(min(p.x, size.x - p.x), size.y - p.y);
    vec3 alb = vec3(0.118, 0.122, 0.134);
    s.dn = (b.ba * 2.0 - 1.0) * 0.08;
    s.ao = 1.0;
    s.rough = 0.44 + (a.g - 0.45) * 0.35;
    s.gloss = 0.0;
    if (edge < FR) { // Frame: angle steel slightly brighter than the panels, outer edge lit, inner edge in shade
      alb = vec3(0.215, 0.217, 0.224);
      vec2 o = size.y - p.y < min(p.x, size.x - p.x) ? vec2(0.0, 1.0) : vec2(p.x < size.x * 0.5 ? -1.0 : 1.0, 0.0);
      s.dn += o * 0.6 * (line(edge, 0.010, fw) - line(FR - edge, 0.010, fw));
      s.ao *= 1.0 - 0.75 * line(abs(edge - FR), 0.007, fw);
    } else {
      tone += (r.x - 0.5) * 0.09;
      s.dn += (r - 0.5) * 0.02;
      float vis = smoothstep(0.42, 0.16, fw / PITCH),
        rib = step(0.075, d)
          * max(step(KICK + 0.05, p.y) * step(p.y, LO - 0.05), step(HI + 0.05, p.y) * step(p.y, top - 0.10)) * vis;
      float n = floor((leaf - 0.15) / PITCH),
        k = fract((fx - 0.075) / (leaf - 0.15) * n) - 0.5,
        m = abs(k),
        soft = max(fw / PITCH, 0.012),
        slope = smoothstep(0.17 - soft, 0.17 + soft, m) * (1.0 - smoothstep(0.27 - soft, 0.27 + soft, m)),
        low = 1.0 - smoothstep(0.17, 0.27, m);
      // Ribs: dark in the valleys, slopes facing left and right
      s.dn.x -= sign(k) * slope * rib * 0.75;
      s.ao *= 1.0 - rib * (0.34 * low + 0.16 * slope);
      tone += rib * (1.0 - low) * 0.05;
      // Kick plate and rail: flat, worn slightly brighter
      float plate = max(step(p.y, KICK), step(LO, p.y) * step(p.y, HI));
      alb *= 1.0 + 0.22 * plate;
      s.rough -= 0.06 * plate;
      // Upper edges catch the light; a shadow under the rail
      s.dn.y += 0.7 * (line(abs(p.y - KICK + 0.005), 0.006, fw) + line(abs(p.y - HI + 0.005), 0.006, fw)
          - line(abs(p.y - LO - 0.005), 0.006, fw));
      s.ao *= 1.0 - 0.45 * smoothstep(0.07, 0.0, LO - p.y) * step(p.y, LO);
      // Gaps between the panels; shadow the frame casts on them
      s.ao *= (1.0 - 0.94 * line(d, 0.005, fw)) * (1.0 - 0.45 * smoothstep(0.16, 0.0, top - p.y))
          * (1.0 - 0.35 * smoothstep(0.07, 0.0, edge - FR));
      s.dn.x += sign(fx - leaf * 0.5) * line(abs(d - 0.012), 0.006, fw) * 0.5;
      // Handles: two vertical tubes
      vec2 h = vec2(abs(qx - 2.0 * leaf) - 0.115, max(abs(p.y - 1.08) - 0.24, 0.0));
      float g = length(h), bar = sat((0.016 - g) / fw + 0.5) * min(1.0, 0.032 / fw);
      s.ao *= 1.0 - 0.5 * smoothstep(0.075, 0.016, length(h + vec2(0.0, 0.02))) * (1.0 - bar);
      alb = mix(alb, vec3(0.42, 0.42, 0.43), bar);
      s.dn.x = mix(s.dn.x, h.x / 0.016 * 0.8 * sign(qx - 2.0 * leaf), bar);
      s.rough = mix(s.rough, 0.3, bar);
      tone *= 1.0 - bar;
    }
    s.ao *= 0.5 + 0.5 * smoothstep(0.0, 0.045, p.y);
    tone += 0.10 * smoothstep(0.22, 0.0, p.y) * b.r;
    s.alb = alb * max(0.2, 1.0 + tone);
    return s;
  }
  Surf surface() {
    Surf s;
    float kind = floor(vInfo.x + 0.5), seed = vInfo.y;
    vec2 dx = dFdx(vM), dy = dFdy(vM);
    float fw = max(length(dx), length(dy));
    if (kind == 5.0) return door(vM, dx, dy, fw);
    bool slab = kind == 1.0, roof = kind == 2.0;
    vec2 cell = slab ? vec2(9.0, 2.62) : roof ? vec2(1.253, 2.4) : kind == 3.0 ? vec2(2.4, 9.0) : vec2(1.2, 1.4);
    vec2 g = (vM + (slab ? vec2(1.0, seed * 2.4) : vec2(0.0))) / cell, id = floor(g), f = (g - id) * cell;
    vec2 rnd = h22(id + floor(seed * 91.0) * 7.0), dd = min(f, cell - f);
    // Four layers: the form panel's own texture, large-scale water stains, vertical run marks, and board grain
    // along the slope of the leaning pillars
    vec2 as = slab ? vec2(1.15, 0.36) : vec2(1.0, 0.8);
    vec4 a = conc(vM * as + rnd * 19.0, dx * as, dy * as),
      m = conc(vM * 0.21 + seed * 5.3, dx * 0.21, dy * 0.21),
      st = conc(vec2(vM.x * 1.35 + seed, vM.y * 0.085), dx * vec2(1.35, 0.085), dy * vec2(1.35, 0.085));
    // Fine grain stretched along the casting direction
    vec2 fs = slab ? vec2(4.6, 0.26) : roof ? vec2(3.7) : vec2(3.9, 0.62);
    vec4 fine = conc(vM * fs + rnd * 3.0, dx * fs, dy * fs);
    float tone = (a.r - 0.5) * (slab ? 0.17 : 0.19) + (m.r - 0.5) * 0.30 + (st.r - 0.5) * (slab ? 0.44 : 0.36)
        + (rnd.x - 0.5) * (slab ? 0.05 : 0.12) + (fine.r - 0.5) * (slab ? 0.34 : 0.24);
    s.dn = (a.ba * 2.0 - 1.0) * (slab ? vec2(0.55, 0.25) : vec2(0.75, 0.65)) + (fine.ba * 2.0 - 1.0)
        * vec2(0.40, 0.15);
    if (!slab) s.dn += (rnd - 0.5) * 0.018;
    // Formwork boards: each differs slightly in tone and angle
    if (slab) {
      float bx = vM.x / 0.2 + seed * 3.0, bi = floor(bx), bd = min(fract(bx), 1.0 - fract(bx)) * 0.2;
      vec2 br = h22(vec2(bi, floor(seed * 57.0) + id.y));
      tone += (br.x - 0.5) * 0.11 - line(bd, 0.0016, fw) * 0.16 * (0.4 + br.y);
      s.dn.x += (br.y - 0.5) * 0.022;
    }
    s.rough = 0.78 + (a.g - 0.45) * 0.4;
    s.ao = 1.0;
    s.gloss = 0.0;
    // Formwork joints: a thin black line + a dark halo from leaked slurry, uneven in width
    float wob = 0.0022 + 0.0034 * sat(m.g * 1.6 - 0.35 + (a.r - 0.5)),
      d = slab ? dd.y : min(dd.x, dd.y),
      seam = line(d, wob, fw);
    // A joint near the edge of the leaning pillars
    if (slab) seam = max(seam, line(abs(vM.x - 0.155 - 0.012 * (seed - 0.5)), wob * 1.25, fw));
    float halo = exp(-d / 0.024) * (0.35 + 0.9 * a.g);
    tone -= halo * 0.17 * smoothstep(0.02, 0.0, fw - 0.004);
    s.ao *= 1.0 - 0.78 * seam;
    s.dn += (slab ? vec2(0.0, 1.0) : (dd.x < dd.y ? vec2(1.0, 0.0) : vec2(0.0, 1.0))) * sign(f - cell * 0.5)
        * line(abs(d - 0.004), 0.0035, fw) * 0.35;
    // Tie holes: four per form panel, a little over 0.2 m from the corners, about 30% patched flush with mortar
    if (!slab && kind != 3.0 && fw < 0.05) {
      vec2 hp = (dd - vec2(0.235, 0.215)) * sign(cell * 0.5 - f),
        hr = h22(id * 3.1 + step(cell.x * 0.5, f.x) * 17.0 + step(cell.y * 0.5, f.y) * 5.0);
      float r = length(hp), R = 0.0145, open = step(0.3, hr.x), cov = min(1.0, R / fw);
      float hole = sat((R - r) / fw + 0.5) * cov, rim = smoothstep(R * 2.1, R, r) * (1.0 - hole) * cov;
      s.ao *= 1.0 - hole * mix(0.18, 0.86, open);
      s.dn -= hp / max(r, 1e-4) * (rim * 0.5 * open + hole * 0.5 * open);
      tone -= rim * 0.06;
      float run = smoothstep(0.016, 0.003, abs(hp.x + (a.r - 0.5) * 0.012)) * smoothstep(-0.55 * hr.y, -0.01, hp.y)
          * step(hp.y, 0.0);
      tone -= run * 0.12 * hr.y * open * sat(0.03 / fw);
    }
    // Worn edges, damp marks at the foot of the walls
    if (slab) {
      float e = min(vM.x, vInfo.z - vM.x), chip = smoothstep(0.004 + 0.045 * max(0.0, m.r + a.g - 1.02), 0.0, e);
      tone += chip * 0.16;
      s.rough += chip * 0.1;
      s.ao *= 1.0 - 0.25 * chip * step(0.62, a.r);
    }
    float damp
        = smoothstep(0.60, 0.72, m.r * 0.52 + st.r * 0.22 + a.r * 0.30 + clamp(0.75 - vWp.y, -1.5, 0.75) * 0.16)
        * step(kind, 1.5);
    tone -= damp * 0.20;
    s.gloss = damp;
    s.ao *= 0.55 + 0.45 * smoothstep(0.0, 0.035, vWp.y);
    s.alb = vec3(0.402, 0.406, 0.425) * max(0.12, 1.0 + tone * 1.12);
    s.alb = mix(s.alb, s.alb * vec3(0.95, 0.96, 1.04), damp * 0.8);
    s.alb *= mix(vec3(1.02, 1.0, 0.965), vec3(0.985, 1.0, 1.02), m.g);
    return s;
  }
`;

const FLOOR_SURF = /* glsl */ `
  Surf surface() {
    Surf s;
    vec2 dx = dFdx(vM), dy = dFdy(vM);
    float fw = max(length(dx), length(dy));
    // Large 2.75 × 4 m slabs, every other column offset by half a slab; each has its own texture position and
    // orientation
    vec2 q = vM;
    float col = floor(q.x / 2.75);
    q.y += mod(col, 2.0) * 2.0;
    vec2 cell = vec2(2.75, 4.0), id = floor(q / cell), f = q - id * cell, dd = min(f, cell - f), rnd = h22(id + 3.0);
    float turn = step(0.5, rnd.y);
  #define ROT(v) (turn > 0.5 ? (v).yx * vec2(1.0, -1.0) : (v))
    vec4 a = conc(ROT(vM) * 0.93 + rnd * 23.0, ROT(dx) * 0.93, ROT(dy) * 0.93),
      fine = conc(vM.yx * 3.1 + rnd, dx.yx * 3.1, dy.yx * 3.1),
      m = conc(vM * 0.17 + 0.31, dx * 0.17, dy * 0.17),
      m2 = conc(vM.yx * 0.43 + 0.7, dx.yx * 0.43, dy.yx * 0.43);
    // Trowel marks: long arc-shaped streaks
    vec2 c = vM - (id + rnd) * cell;
    vec4 arc = conc(vec2(length(vM + vec2(3.0, -5.0) * (rnd.x + 0.4)) * 1.7, atan(vM.y + 9.0, vM.x + 21.0) * 2.2), dx
        * 1.7, dy * 1.7);
    float tone = (a.r - 0.5) * 0.44 + (m.r - 0.5) * 0.52 + (m2.r - 0.5) * 0.36 + (arc.r - 0.5) * 0.22 + (fine.r - 0.5)
        * 0.30 + (rnd.x - 0.5) * 0.08;
    s.dn = ((a.ba * 2.0 - 1.0) * 0.30 + (fine.ba * 2.0 - 1.0) * 0.10);
    s.dn = turn > 0.5 ? vec2(-s.dn.y, s.dn.x) : s.dn;
    float wear = smoothstep(0.38, 0.70, m2.r * 0.55 + m.g * 0.35 + a.r * 0.2),
      stain = smoothstep(0.585, 0.74, m.r * 0.62 + (1.0 - m2.r) * 0.24 + a.r * 0.24);
    s.rough = 0.16 + 0.13 * wear + (a.g - 0.45) * 0.15 + (fine.r - 0.5) * 0.04 - 0.02 * stain;
    tone -= stain * 0.12;
    tone += wear * 0.05;
    // Saw cuts: dark inside, with slightly rounded and dusty edges
    float d = min(dd.x, dd.y),
      w = 0.0026 + 0.0012 * step(0.72, a.r),
      seam = line(d, w, fw),
      lip = line(abs(d - 0.006), 0.004, fw);
    s.ao = 1.0 - 0.82 * seam;
    tone -= exp(-d / 0.03) * 0.10 * (0.4 + a.g);
    s.rough = mix(s.rough, 0.75, max(seam, lip * 0.35));
    s.dn += (dd.x < dd.y ? vec2(1.0, 0.0) : vec2(0.0, 1.0)) * sign(f - cell * 0.5) * lip * 0.10;
    s.gloss = 1.0 - seam;
    s.rough = clamp(s.rough, 0.10, 0.9);
    s.alb = vec3(0.252, 0.254, 0.258) * max(0.15, 1.0 + tone * 1.05);
    s.alb *= mix(vec3(1.02, 1.0, 0.97), vec3(0.985, 1.0, 1.02), m2.g);
    return s;
  }
`;

const FRAG = (floor) => {
  let f = THREE.ShaderLib.standard.fragmentShader;
  const surface = floor
    ? FLOOR_SURF + FLOOR_PARS
    : WALL_SURF.replace('DOOR_W', (DOOR.x1 - DOOR.x0).toFixed(2)).replace('DOOR_H', DOOR.h.toFixed(2));
  const rep = (a, b) => {
    if (!f.includes(a)) throw new Error('the shader in three has changed, cannot find ' + a);
    f = f.replace(a, b);
  };
  rep('void main() {', `${PARS}${AIR_GLSL}\n${surface}\nvoid main() {`);
  rep(
    'vec4 diffuseColor = vec4( diffuse, opacity );',
    `
    Surf sf = surface();
    vec4 diffuseColor = vec4( sf.alb, 1.0 );
  `,
  );
  rep('#include <roughnessmap_fragment>', 'float roughnessFactor = sf.rough;');
  rep(
    '#include <normal_fragment_maps>',
    'normal = normalize( normal + normalize( vT ) * sf.dn.x + normalize( vB ) * sf.dn.y );',
  );
  // There is only one directional light (the key light): light blocked by the building comes from the baked mask, light
  // blocked by the car comes from the soft-shadow texture for the floor, and the shadow map is not read
  const begin = THREE.ShaderChunk.lights_fragment_begin;
  const call =
    /directLight\.color \*= \( directLight\.visible && receiveShadow \) \? getShadow\( directionalShadowMap\[ i \][^;]*;/;
  if (!call.test(begin)) throw new Error('the light shader in three has changed');
  rep(
    '#include <lights_fragment_begin>',
    `
      ${
        floor
          ? `material.specularColor = material.specularColorBlended = vec3( 0.075 );
             material.multiScatteringCompensation = vec3( 1.0 );`
          : ''
      }
      vec4 lmDay = texture( uLm, vec3( vLm, 0.0 ) ),
        lmNight = texture( uLm, vec3( vLm, 1.0 ) ),
        lmDir = texture2D( uLmDir, vLm ) * 4.0 - 2.0;
      vec3 carVis = ${floor ? 'carShadow( vWp )' : 'vec3( 1.0 )'};
    ` +
      begin.replace(call, '').replace(
        'getDirectionalLightInfo( directionalLight, directLight );',
        `getDirectionalLightInfo( directionalLight, directLight );
           directLight.color *= lmDay.a * carVis.x * uSunGain;`,
      ),
  );
  rep(
    '#include <lights_fragment_maps>',
    /* glsl */ `
    irradiance += PI * sf.ao * (
      lmDay.rgb * ( uMood.x * carVis.y * max( 0.0, 1.0 + dot( lmDir.xy, sf.dn ) ) )
      + lmNight.rgb * ( uMood.z * carVis.z * max( 0.0, 1.0 + dot( lmDir.zw, sf.dn ) ) )
    );
    radiance += ${
      floor ? 'floorReflection( normal, geometryViewDir, material.roughness, sf )' : 'irradiance * RECIPROCAL_PI * 0.6'
    };`,
  );
  rep('#include <aomap_fragment>', 'reflectedLight.directDiffuse *= sf.ao; reflectedLight.directSpecular *= sf.ao;');
  rep(
    '#include <opaque_fragment>',
    `
    gl_FragColor = vec4( addAir( outgoingLight, vWp ), 1.0 );`,
  );
  return f;
};
const FLOOR_PARS = /* glsl */ `
  // Soft shadow and contact shadow of the car: r key light, g daytime ambient light, b night lights
  uniform sampler2D uCarShadow;
  uniform vec4 uCarRect;
  // x strength, y texture height (px), z share of the texture height covered by 1 m at unit distance, w max LOD
  uniform sampler2D uRefl;
  uniform mat4 uReflMat;
  uniform vec4 uReflP;
  uniform samplerCube uEnv;
  uniform vec2 uEnvP;
  uniform vec3 uReflDay, uReflNight;
  vec3 carShadow(vec3 p) {
    vec2 uv = (p.xz - uCarRect.xy) / uCarRect.zw;
    vec2 e = min(uv, 1.0 - uv);
    float k = smoothstep(0.0, 0.05, min(e.x, e.y));
    return mix(vec3(1.0), texture2D(uCarShadow, clamp(uv, 0.0, 1.0)).rgb, k);
  }
  vec3 floorReflection(vec3 n, vec3 v, float rough, Surf s) {
    vec3 R = reflect(-v, n), wr = normalize((vec4(R, 0.0) * viewMatrix).xyz);
    wr.y = max(wr.y, 0.02);
    vec3 col = vec3(0.0), live = vec3(0.0);
    float k = 0.0;
  #ifdef USE_REFLECTION
    k = uReflP.x;
    if (k > 0.0) {
      // The reflection texture has mipmaps: first read how far the reflected object is from the floor, then
      // decide how much to blur; extra samples along the view direction give the vertical smear typical of
      // polished floors
      vec3 vn = (vec4(n, 0.0) * viewMatrix).xyz;
      vec4 pc = uReflMat * vec4(vWp, 1.0);
      vec2 uv = pc.xy / pc.w;
      float dist = pc.w;
      uv += vec2(vn.x, vn.z) * 0.022;
      // Rough highlights spread wide in the plane of incidence and narrower across it (by cosθ), so blur sideways
      // with mips and vertically with extra samples
      float hit = textureLod(uRefl, uv, 4.0).a;
      hit = min(hit, textureLod(uRefl, uv, 2.0).a * 1.5 + 0.05);
      float al = max(rough * rough, 0.004),
        px = hit * al * 1.5 / (dist + hit) * uReflP.z * uReflP.y,
        side = px * clamp(dot(n, v) * 1.4, 0.3, 1.0),
        lod = clamp(log2(max(side * 1.5, 1.0)), 0.0, uReflP.w),
        stepv = max(px, side) * 1.1 / uReflP.y;
      vec4 acc = vec4(0.0);
      for (int i = -REFL_TAPS; i <= REFL_TAPS; i++) {
        float t = float(i) / float(REFL_TAPS), w = exp(-2.2 * t * t);
        acc += vec4(textureLod(uRefl, uv + vec2(0.0, t * stepv), lod).rgb, 1.0) * w;
      }
      live = acc.rgb / acc.a;
    }
  #endif
    // Without a real-time reflection: use the environment reflection, with parallax correction for the room size
    if (k < 1.0) {
      vec3 o = vWp, w = (vec3(sign(wr.x) * 11.0, 6.3, sign(wr.z) * 12.0) - o) / wr;
      float t = min(min(w.x, w.y), w.z);
      vec3 d = o + wr * t - vec3(0.0, 0.8, 0.0);
      float r = clamp(rough + 0.06, 0.0, 1.0);
      if (uEnvP.x > 0.0) col = textureLod(uEnv, d, uEnvP.x * r * (2.0 - r)).rgb * uEnvP.y;
      col = mix(col, uReflDay * uMood.x + uReflNight * uMood.z, uEnvP.x > 0.0 ? 0.0 : 1.0);
      col *= mix(0.25, 1.0, carShadow(vWp).y);
    }
    return mix(col, live, k);
  }
`;

export function createSurfaceMaterial(shared, { floor = false, defines = {} } = {}) {
  const m = new THREE.ShaderMaterial({
    name: floor ? 'showroom_floor' : 'showroom_concrete',
    lights: true,
    defines: { STANDARD: '', REFL_TAPS: 4, ...defines },
    uniforms: THREE.UniformsUtils.merge([THREE.UniformsLib.lights, { dfgLUT: { value: null } }]),
    fragmentShader: FRAG(floor),
    vertexShader: THREE.ShaderLib.standard.vertexShader
      .replace('void main() {', VERT_PARS)
      .replace('#include <begin_vertex>', VERT_MAIN)
      .replace('#include <project_vertex>', '#include <project_vertex>\n  vClip = gl_Position;'),
  });
  Object.assign(m.uniforms, shared);
  return m;
}
