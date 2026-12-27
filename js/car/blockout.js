// Blockout car made of boxes; the node names match CONTRACT. It stands in when a GLB is missing or fails to load, so
// the gameplay can always be tested.
import * as THREE from 'three';
import { CAR } from '../config.js';
export function buildBlockout(part) {
  const root = new THREE.Group();
  root.name = 'blockout_' + part;
  const M = (n) => {
    const m = new THREE.MeshStandardMaterial();
    m.name = n;
    return m;
  };
  const box = (p, name, mat, [w, h, d], [x, y, z], rx = 0, rz = 0) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), M(mat));
    m.name = name;
    m.position.set(x, y, z);
    m.rotation.set(rx, 0, rz);
    p.add(m);
    return m;
  };
  const bar = (p, name, mat, a, b, t) => {
    const A = new THREE.Vector3(...a);
    const B = new THREE.Vector3(...b);
    const m = new THREE.Mesh(new THREE.BoxGeometry(t, t, A.distanceTo(B)), M(mat));
    m.name = name;
    m.position.copy(A).lerp(B, 0.5);
    m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), B.sub(A).normalize());
    p.add(m);
    return m;
  };
  const grp = (p, name, [x, y, z]) => {
    const g = new THREE.Group();
    g.name = name;
    g.position.set(x, y, z);
    p.add(g);
    return g;
  };
  const LR = [
    ['L', 1],
    ['R', -1],
  ];
  if (part === 'exterior') {
    box(root, 'nose', 'M_paint', [1.9, 0.44, 1.05], [0, 0.44, 2.05]);
    box(root, 'tail', 'M_paint', [1.9, 0.62, 1.6], [0, 0.6, -1.5]);
    box(root, 'floor', 'M_black', [1.7, 0.03, 3.9], [0, 0.125, 0]);
    box(root, 'roof', 'M_gloss', [1.16, 0.03, 1.0], [0, 1.145, -0.22]);
    box(root, 'windshield', 'M_glass', [1.3, 0.012, 1.21], [0, 0.957, 0.885], 0.253);
    box(root, 'bulkhead', 'M_black', [1.5, 0.86, 0.05], [0, 0.6, -0.66]);
    for (const [, s] of LR) {
      box(root, 'sill', 'M_carbon', [0.28, 0.14, 1.5], [0.83 * s, 0.2, 0.32]);
      bar(root, 'pillarA', 'M_black', [0.784 * s, 0.82, 1.26], [0.6 * s, 1.1, 0.35], 0.05);
      bar(root, 'rail', 'M_black', [0.6 * s, 1.1, 0.35], [0.6 * s, 1.1, -0.65], 0.05);
      box(root, 'quarter', 'M_paint', [0.3, 0.5, 0.45], [0.86 * s, 0.6, -0.5]);
    }
    for (const [, s] of LR) {
      box(root, 'light_drl', 'M_light_drl', [0.3, 0.02, 0.04], [0.68 * s, 0.45, 2.58]);
      box(root, 'light_low', 'M_light_low', [0.1, 0.05, 0.03], [0.78 * s, 0.52, 2.58]);
      box(root, 'light_tail', 'M_light_tail', [0.5, 0.025, 0.03], [0.62 * s, 0.8, -2.31]);
    }
    for (const [side, s] of LR) {
      const d = grp(root, 'door_' + side, CAR.door.pivot[side]);
      box(d, 'skin', 'M_paint', [0.06, 0.5, 1.2], [0.06 * s, -0.13, -0.68]);
      box(d, 'glass', 'M_glass', [0.012, 0.3, 0.8], [-0.17 * s, 0.26, -0.82], 0, 0.62 * s);
      box(d, 'handle_' + side, 'M_gloss', [0.02, 0.03, 0.16], [0.1 * s, 0.1, -1.18]);
    }
  }
  if (part === 'details') {
    for (const [side, s] of LR) box(root, 'mirror_' + side, 'M_carbon', [0.2, 0.12, 0.1], [1.05 * s, 0.84, 0.8]);
    const wing = grp(root, 'wing', [0, 0.95, -2.1]);
    box(wing, 'wing_blade', 'M_carbon', [1.72, 0.03, 0.3], [0, 0.14, 0]);
    const ex = grp(root, 'exhaust', [0, 0.78, -2.4]);
    for (const [, s] of LR) box(ex, 'pipe', 'M_exhaust', [0.26, 0.1, 0.06], [0.16 * s, 0, 0]);
    box(grp(root, 'engine', [0, 0.95, -1.2]), 'block', 'M_engine', [0.5, 0.06, 0.6], [0, 0, 0]);
  }
  if (part === 'wheels') {
    for (const [k, w] of Object.entries(CAR.wheels)) {
      const hub = grp(root, 'hub_' + k, [w.x, w.r, w.z]);
      const wh = grp(hub, 'wheel_' + k, [0, 0, 0]);
      const cyl = (n, mat, r, l) => {
        const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, l, 40), M(mat));
        m.name = n;
        m.rotation.z = Math.PI / 2;
        wh.add(m);
      };
      cyl('tyre', 'M_rubber', w.r, w.w);
      cyl('rim', 'M_rim', w.r * 0.74, w.w + 0.004);
      for (let i = 0; i < 5; i++) {
        const a = (i / 5) * Math.PI * 2;
        const sp = box(
          wh,
          'spoke',
          'M_metal',
          [0.01, 0.05, 0.2],
          [Math.sign(w.x) * (w.w / 2 + 0.006), Math.sin(a) * 0.13, Math.cos(a) * 0.13],
        );
        sp.rotation.x = -a;
      }
      box(hub, 'caliper_' + k, 'M_caliper', [0.06, 0.12, 0.08], [0, 0.02, -0.17]);
    }
  }
  if (part === 'dash') {
    box(root, 'dash', 'M_int_black', [1.4, 0.22, 0.4], [0, 0.64, 0.97]);
    box(root, 'tunnel', 'M_int_carbon', [0.26, 0.26, 0.95], [0, 0.3, 0.15]);
    box(root, 'console_slope', 'M_int_gloss', [0.17, 0.03, 0.34], [0, 0.61, 0.62], -0.95);
    // The screens are planes facing the rear of the car, with the top edge tipped forward (leaning back as seen from
    // the seat). UVs: u points to the viewer's right, v points up.
    const screen = (n, w, h, [x, y, z], rx) => {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), M('M_' + n));
      m.name = n;
      m.position.set(x, y, z);
      m.rotation.set(rx, Math.PI, 0, 'YXZ');
      root.add(m);
    };
    screen('screen_driver', 0.292, 0.11, [0.37, 0.765, 0.72], -0.2);
    screen('screen_center', 0.112, 0.18, [0, 0.635, 0.58], -0.6);
    screen('screen_passenger', 0.225, 0.06, [-0.4, 0.735, 0.76], -0.15);
    // Steering wheel: the node's local Y axis = steering column axis, pointing at the driver
    const sw = grp(root, 'steering_wheel', CAR.steering.center);
    sw.rotation.x = -Math.PI / 2 + (CAR.steering.tiltDeg * Math.PI) / 180;
    const rim = new THREE.Mesh(new THREE.TorusGeometry(CAR.steering.radius, 0.016, 14, 48), M('M_alcantara'));
    rim.name = 'rim';
    rim.rotation.x = Math.PI / 2;
    sw.add(rim);
    box(sw, 'spokes', 'M_int_carbon', [0.32, 0.02, 0.05], [0, 0, 0]);
    for (const [n, x] of [
      ['knob_drive', 0.078],
      ['knob_ev', -0.078],
    ]) {
      const k = grp(sw, n, [x, 0.018, 0.01]);
      const c = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 0.014, 20), M('M_start_red'));
      c.name = n + '_cap';
      k.add(c);
    }
    for (const [side, s] of LR)
      box(sw, 'paddle_' + side, 'M_int_carbon', [0.05, 0.006, 0.11], [0.12 * s, -0.045, -0.02]);
    const btn = (n, mat, p, size = [0.026, 0.012, 0.022]) => box(grp(root, n, p), n + '_cap', mat, size, [0, 0, 0]);
    btn('btn_start', 'M_btn_lit', [0, 0.45, 0.31], [0.034, 0.014, 0.034]);
    btn('btn_lights', 'M_btn', [0.6, 0.6, 0.74]);
    btn('btn_hazard', 'M_btn', [0.05, 0.445, 0.4]);
    btn('btn_ambient', 'M_btn', [-0.05, 0.445, 0.4]);
    btn('btn_wing', 'M_btn', [0.0, 0.445, 0.4]);
    btn('btn_R', 'M_btn', [0, 0.445, 0.235]);
    btn('btn_P', 'M_btn', [0.02, 0.445, 0.2]);
    btn('btn_M', 'M_btn', [-0.02, 0.445, 0.2]);
    // Hinge on the front edge, cover on the local +Z side
    const cv = grp(root, 'cover_start', [0, 0.47, 0.34]);
    cv.rotation.y = Math.PI;
    box(cv, 'cover_cap', 'M_start_red', [0.046, 0.008, 0.055], [0, 0, 0.03]);
    // The gas pedal is on the driver's right, so its x is smaller
    box(root, 'pedal_brake', 'M_int_metal', [0.07, 0.09, 0.01], [0.405, 0.27, 1.08], -0.5);
    box(root, 'pedal_gas', 'M_int_metal', [0.05, 0.13, 0.01], [0.255, 0.25, 1.08], -0.5);
  }
  if (part === 'cabin') {
    box(root, 'carpet', 'M_carpet', [1.3, 0.01, 1.8], [0, 0.155, 0.4]);
    box(root, 'headliner', 'M_headliner', [1.0, 0.01, 0.86], [0, 1.115, -0.2]);
    box(root, 'mirror_int', 'M_int_gloss', [0.2, 0.05, 0.02], [0, 1.035, 0.32]);
    for (const [side, s] of LR) {
      const st = grp(root, 'seat_' + side, [0.37 * s, 0, 0]);
      box(st, 'cushion', 'M_alcantara', [0.46, 0.12, 0.5], [0, 0.25, 0.15], -0.12);
      box(st, 'back', 'M_alcantara', [0.46, 0.66, 0.1], [0, 0.6, -0.2], -0.22);
      box(st, 'headrest', 'M_alcantara', [0.22, 0.2, 0.06], [0, 0.965, -0.22], -0.15);
      const dc = grp(root, 'doorcard_' + side, CAR.door.pivot[side]);
      box(dc, 'card', 'M_int_black', [0.05, 0.42, 1.1], [-0.11 * s, -0.12, -0.72]);
      box(dc, 'handle_in_' + side, 'M_int_metal', [0.02, 0.025, 0.1], [-0.15 * s, 0.02, -0.6]);
    }
  }
  // Hard points, version 2: the whole group moves up and forward
  if (part === 'dash')
    for (const c of root.children)
      if (c.name !== 'steering_wheel') {
        c.position.y += 0.035;
        c.position.z += 0.07;
      }
  return root;
}
