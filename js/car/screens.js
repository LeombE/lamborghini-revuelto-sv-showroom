// The three screens: 12.3-inch driver display, 8.4-inch center touchscreen, 9.1-inch passenger display.
// This file covers four things: turning the real state into the data that the screens draw (model), power (off →
// standby → boot → on → shutdown), when to redraw, and touch input.
// The drawing itself is in screens/: driver.js, center.js, passenger.js; car3d.js draws the small car and kit.js holds
// the drawing tools.
import * as THREE from 'three';
import { DRIVE_MODES, EV_MODES } from '../config.js';
import { createDriver, LIGHT } from './screens/driver.js';
import { colorName, createCenter, paintOf } from './screens/center.js';
import { createPassenger } from './screens/passenger.js';

export const SCREEN_PX = { driver: [1536, 576], center: [640, 1024], passenger: [1440, 384] };
const BOOT = 2.2;
const SHUT = 1.3;
const STANDBY = 60;
const HZ = 30;
const NAMES = Object.keys(SCREEN_PX);
const now = () => {
  const d = new Date();
  return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
};

export function createScreens(ctx) {
  const { state, bus } = ctx;
  const get = (k) => state.get(k);
  const ownKey = 'screenBrightness' in state.all();
  let t = 0;
  let frame = 0;
  let wokeAt = -1e9;
  let powerAt = 0;
  let modeAt = -9;
  let evAt = -9;
  let eventAt = -9;
  let clockAt = -9;
  let blinkAt = 0;
  let lampSeen = -9;
  let lastRpm = 0;
  let first = null;
  let painted = -1;
  let prepAt = 1;

  // ---------- Screen data: all from the real state ----------
  const m = {
    t: 0,
    power: 'off',
    powerT: 0,
    menu: false,
    engineOn: false,
    rpm: 0,
    rpmText: 0,
    doorL: false,
    doorR: false,
    dl: 0,
    dr: 0,
    wing: false,
    wingK: 0,
    steer: 0,
    headlights: 'drl',
    hazard: false,
    turnL: false,
    turnR: false,
    driveMode: 'strada',
    modeT: 9,
    evMode: 'hybrid',
    paint: '',
    paintColor: '#8ea3ad',
    muted: false,
    volume: 0.7,
    bright: ownKey ? get('screenBrightness') : 0.8,
    mood: 'day',
    ambient: true,
    ambientColor: '#ffffff',
    startCover: false,
    seat: null,
    clock: now(),
    // soc: battery gauge. No real battery: estimated from hybrid mode and rpm, shown as bars without a number
    soc: 0.6,
    flow: 0,
    flash: true,
    note: '',
    event: null,
    eventT: 9,
  };
  const bright = {
    get: () => (ownKey ? get('screenBrightness') : m.bright),
    set: (v) => {
      v = Math.max(0.2, Math.min(1, v));
      ownKey ? state.set('screenBrightness', v) : put('bright', v);
    },
  };
  const [W1, H1] = SCREEN_PX.driver;
  const [W2, H2] = SCREEN_PX.center;
  const [W3, H3] = SCREEN_PX.passenger;
  const view = {
    driver: createDriver(W1, H1),
    center: createCenter(W2, H2, { state, bright }),
    passenger: createPassenger(W3, H3),
  };
  // Values that affect only some of the screens; a change in anything not listed redraws all three
  const USES = {
    rpm: ['driver', 'passenger'],
    rpmText: ['driver', 'passenger'],
    soc: ['driver'],
    flow: ['driver'],
    flash: ['driver'],
    note: ['driver'],
    steer: ['driver', 'center'],
    evMode: ['driver', 'center', 'passenger'],
    startCover: ['driver'],
    volume: ['center'],
    bright: ['center'],
    mood: ['center'],
    ambient: ['center'],
    ambientColor: ['center'],
    muted: ['driver', 'center'],
  };
  // Static backgrounds of all modes, drawn one at a time while idle so that switching does not stutter
  const prep = [...view.driver.prep, ...view.center.prep, ...view.passenger.prep];
  const dirty = (names = NAMES) => {
    for (const n of names) scr[n].dirty = true;
  };
  function put(k, v) {
    if (Object.is(m[k], v)) return;
    m[k] = v;
    if (k === 'rpm' && !view.passenger.usesRpm()) return dirty(['driver']);
    dirty(USES[k]);
  }

  // ---------- Canvases, textures, materials ----------
  const maxAniso = ctx.renderer?.three?.capabilities?.getMaxAnisotropy?.() ?? 8;
  const scr = {};
  for (const n of NAMES) {
    const [w, h] = SCREEN_PX[n];
    const cv = Object.assign(document.createElement('canvas'), { width: w, height: h });
    const g = cv.getContext('2d');
    g.fillStyle = '#020407';
    g.fillRect(0, 0, w, h);
    const tex = new THREE.CanvasTexture(cv);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = Math.min(16, maxAniso);
    tex.generateMipmaps = true;
    tex.minFilter = THREE.LinearMipmapLinearFilter;
    // The image is emissive, so lighting does not affect it; the base color is pure black, leaving only a faint
    // reflection on the glass surface
    const mat = new THREE.MeshPhysicalMaterial({
      color: 0x000000,
      emissive: 0xffffff,
      emissiveMap: tex,
      emissiveIntensity: 0,
      metalness: 0,
      roughness: 0.2,
      specularIntensity: 0.3,
      envMapIntensity: 0.7,
    });
    mat.name = 'M_screen_' + n;
    // Samples the texture half a mip level sharper, so small text is clearer from the seat
    mat.onBeforeCompile = (sh) => {
      sh.fragmentShader = sh.fragmentShader.replace(
        '#include <emissivemap_fragment>',
        THREE.ShaderChunk.emissivemap_fragment.replace('vEmissiveMapUv )', 'vEmissiveMapUv, -0.5 )'),
      );
    };
    mat.customProgramCacheKey = () => 'screen';
    const mesh = ctx.car.node('screen_' + n);
    const s = (scr[n] = {
      cv,
      g,
      tex,
      mat,
      mesh,
      w,
      h,
      dirty: true,
      next: 0,
      last: -9,
      seen: -9,
      ms: 0,
      max: 0,
      count: 0,
      hintAt: -9,
      moving: false,
    });
    if (mesh) {
      orient(mesh);
      mesh.material = mat;
      mesh.castShadow = false;
      mesh.onBeforeRender = () => paint(n);
    } else console.warn(`[screens] the model has no screen_${n}`);
    s.pos = mesh ? mesh.getWorldPosition(new THREE.Vector3()) : null;
  }
  // Checks the UVs against how the screen is actually placed in the model: u should point to the viewer's right, v
  // should point up, and they should fill 0–1. If not, they are recomputed from the geometry, so the image is never
  // upside down or mirrored.
  function orient(mesh) {
    mesh.updateWorldMatrix(true, false);
    const geo = mesh.geometry;
    const pos = geo.attributes.position;
    const uv = geo.attributes.uv;
    const P = [];
    const v = new THREE.Vector3();
    for (let i = 0; i < pos.count; i++)
      P.push(new THREE.Vector3().fromBufferAttribute(pos, i).applyMatrix4(mesh.matrixWorld));
    // All screens face the rear of the car
    const idx = geo.index ? [...geo.index.array] : P.map((_, i) => i);
    const nrm = new THREE.Vector3();
    for (let i = 0; i < idx.length; i += 3)
      nrm.add(v.crossVectors(P[idx[i + 1]].clone().sub(P[idx[i]]), P[idx[i + 2]].clone().sub(P[idx[i]])));
    nrm.normalize();
    if (nrm.z > 0) nrm.negate();
    const look = nrm.clone().negate();
    const right = new THREE.Vector3().crossVectors(look, new THREE.Vector3(0, 1, 0)).normalize();
    const up = new THREE.Vector3().crossVectors(right, look);
    const a = P.map((p) => p.dot(right));
    const b = P.map((p) => p.dot(up));
    const a0 = Math.min(...a);
    const b0 = Math.min(...b);
    const aw = Math.max(...a) - a0 || 1;
    const bh = Math.max(...b) - b0 || 1;
    const want = P.flatMap((_, i) => [(a[i] - a0) / aw, (b[i] - b0) / bh]);
    if (uv && want.every((x, i) => Math.abs(x - uv.array[i]) < 0.03)) return;
    console.info(`[screens] ${mesh.name}: UVs realigned to the geometry`);
    geo.setAttribute('uv', new THREE.Float32BufferAttribute(want, 2));
  }

  // ---------- Redraw ----------
  // Only when the screen is actually rendered; at most one screen per frame, each at most 30 times per second
  function paint(n) {
    const s = scr[n];
    s.seen = frame;
    if (!s.dirty || m.power === 'off') return;
    if (!ctx.manual && (t < s.next || painted === frame || (first && first !== n))) return;
    draw(n);
  }
  function draw(n) {
    const s = scr[n];
    const t0 = performance.now();
    s.dirty = false;
    painted = frame;
    s.last = t;
    s.next = Math.max(s.next + 1 / HZ, t + 1 / HZ - 0.002);
    view[n].draw(s.g, m);
    s.g.setTransform(1, 0, 0, 1, 0, 0);
    s.g.globalAlpha = 1;
    s.tex.needsUpdate = true;
    const ms = performance.now() - t0;
    s.ms = s.count ? s.ms * 0.9 + ms * 0.1 : ms;
    s.max = Math.max(s.max, ms);
    s.count++;
  }

  // ---------- Power ----------
  const power = (p) => {
    if (m.power === p) return;
    m.power = p;
    powerAt = t;
    m.powerT = 0;
    if (p !== 'standby' && p !== 'on') m.menu = false;
    if (p === 'boot' || p === 'shutdown') view.center.go('home');
    dirty();
  };
  const wake = () => {
    wokeAt = t;
    if (m.power === 'off') power('standby');
  };
  const engine = (v) => {
    put('engineOn', v !== 'off');
    if (v !== 'off' && m.power !== 'boot' && m.power !== 'on') power('boot');
    else if (v === 'off' && (m.power === 'on' || m.power === 'boot')) {
      wokeAt = t;
      power('shutdown');
    }
  };

  // ---------- Latest action ----------
  // Shown at the bottom of the passenger display and on the left card in Strada mode
  const say = (icon, text) => {
    m.event = { icon, text };
    eventAt = t;
    m.eventT = 0;
    dirty(['driver', 'passenger']);
  };
  const doorName = (s) => (s === 'L' ? 'Left door' : 'Right door');
  const TELL = {
    headlights: (v) => [LIGHT[v].icon, LIGHT[v].event],
    hazard: (v) => ['hazard', v ? 'Hazard lights on' : 'Hazard lights off'],
    wing: (v) => ['wing', v ? 'Wing raised' : 'Wing lowered'],
    ambient: (v) => ['ambient', v ? 'Ambient light on' : 'Ambient light off'],
    ambientColor: (v) => ['ambient', `Ambient light: ${colorName(v)}`],
    driveMode: (v) => {
      const d = DRIVE_MODES.find((x) => x.id === v);
      return ['drive', d ? `${d.label} mode` : 'Drive mode changed'];
    },
    evMode: (v) => ['bolt', `Hybrid system: ${EV_MODES.find((x) => x.id === v)?.label ?? v}`],
    paint: (v) => ['paint', `Paint: ${paintOf(v).name}`],
    mood: (v) => [v === 'night' ? 'moon' : 'sun', v === 'night' ? 'Showroom: night' : 'Showroom: day'],
    muted: (v) => [v ? 'mute' : 'sound', v ? 'Muted' : 'Sound on'],
    volume: (v) => ['sound', `Volume ${Math.round(v * 100)}%`],
  };
  const COPY = [
    'doorL',
    'doorR',
    'headlights',
    'hazard',
    'driveMode',
    'evMode',
    'wing',
    'muted',
    'volume',
    'mood',
    'ambient',
    'ambientColor',
    'startCover',
    'seat',
  ];
  const copy = (k, v) => {
    put(k, v);
    if (k === 'paint') {
      put('paint', v);
      put('paintColor', paintOf(v).color);
    }
    if (k === 'screenBrightness') put('bright', v);
  };
  bus.on('state', ({ key, value }) => {
    if (COPY.includes(key) || key === 'paint' || key === 'screenBrightness') copy(key, value);
    if (key === 'engine') engine(value);
    if (key === 'driveMode') modeAt = t;
    if (key === 'evMode') evAt = t;
    if (key === 'hazard') blinkAt = t;
    if ((key === 'doorL' || key === 'doorR') && value) wake();
    if (key === 'seat' && value) wake();
    if (m.power === 'standby' && key !== 'steer') wokeAt = t;
    if (TELL[key]) say(...TELL[key](value));
  });
  bus.on('door:moving', ({ side, open }) => say('door', `${doorName(side)} ${open ? 'opening' : 'closing'}`));
  bus.on('door:done', ({ side, open }) => say('door', `${doorName(side)} ${open ? 'open' : 'closed'}`));
  for (const k of [...COPY, 'paint']) copy(k, get(k));
  engine(get('engine'));
  if (get('doorL') || get('doorR') || get('seat')) wake();

  // ---------- Every frame ----------
  const step = (v, n) => Math.round(v * n) / n;
  const toward = (a, b, d) => (a < b ? Math.min(b, a + d) : Math.max(b, a - d));
  function sense(dt) {
    put('dl', step(ctx.car.doorAmount?.('L') ?? 0, 40));
    put('dr', step(ctx.car.doorAmount?.('R') ?? 0, 40));
    if (m.wingK !== +m.wing) put('wingK', toward(m.wingK, +m.wing, dt / 0.9));
    put('steer', step(get('steer') ?? 0, 8));
    // rpm: tracks closely while it changes fast; when steady, moves in steps of 50 rpm with some slack, so small idle
    // jitter does not trigger a redraw
    const r = ctx.car.rpm ?? 0;
    const fast = Math.abs(r - lastRpm) > 400 * dt;
    lastRpm = r;
    if (fast) put('rpm', Math.round(r / 10) * 10);
    else if (Math.abs(r - m.rpm) > 45 || (r === 0 && m.rpm)) put('rpm', Math.round(r / 50) * 50);
    put('rpmText', Math.round(m.rpm / 50) * 50);
    // Turn signals: flash together with the lamp material when it is flashing; otherwise toggle on their own every 0.37
    // s
    const turn = get('turn') ?? null;
    const active = m.hazard || turn;
    const lit = (ctx.materials?.get?.('M_light_turn')?.emissiveIntensity ?? 0) > 0.2;
    if (active && lit) lampSeen = t;
    const on = !!active && (t - lampSeen < 1 ? lit : (t - blinkAt) % 0.74 < 0.37);
    put('turnL', on && turn !== 'R');
    put('turnR', on && turn !== 'L');
    if (t - clockAt > 1) {
      clockAt = t;
      put('clock', now());
    }
    if (m.power === 'on') {
      const load = m.rpm / 9250;
      const rate =
        m.evMode === 'recharge'
          ? 0.008 + 0.03 * load
          : m.evMode === 'performance'
            ? 0.006 + 0.024 * load
            : 0.0012 + 0.006 * load;
      soc = Math.min(1, soc + rate * dt);
      if (m.driveMode === 'citta') put('soc', step(soc, 60));
      else m.soc = step(soc, 60);
      if (m.driveMode === 'citta' && (fast || get('throttle') > 0 || t - evAt < 4 || t - modeAt < 4))
        put('flow', m.flow + dt * (30 + m.rpm * 0.03));
      if (m.driveMode === 'corsa') put('flash', m.rpm < 9000 || Math.floor(t * 14) % 2 === 0);
      put(
        'note',
        t - eventAt < 5 && m.event
          ? m.event.text
          : !m.engineOn
            ? 'V12 off'
            : m.rpm < 1400
              ? 'V12 idling'
              : m.rpm >= 9000
                ? 'Redline'
                : 'V12 revving',
      );
    }
  }
  let soc = m.soc;
  // Brightness: 0.64–1.6 with the engine on (set on the center touchscreen, 1.36 by default), a bit dimmer at night;
  // faint in standby; 0 when off
  function light(dt) {
    // glass: reflections captured in the cabin, because the screen glass should mirror the car's interior
    const night = m.mood === 'night' ? 0.88 : 1;
    const full = (0.4 + 1.2 * m.bright) * night;
    const k = Math.min(1, dt * 7);
    const gloss = ctx.materials?.get?.('M_int_gloss');
    const glass = gloss?.car?.tCabin?.value ?? gloss?.envMap ?? null;
    for (const n of NAMES) {
      const s = scr[n];
      const want =
        m.power === 'on' || m.power === 'boot'
          ? full
          : m.power === 'off'
            ? 0
            : n === 'center' && m.menu
              ? full * 0.85
              : full * 0.4;
      const cur = s.mat.emissiveIntensity;
      if (cur !== want) s.mat.emissiveIntensity = Math.abs(want - cur) < 0.004 ? want : cur + (want - cur) * k;
      if (glass && s.mat.envMap !== glass) s.mat.envMap = glass;
    }
  }
  const uvpx = (n, u, v) => [u * scr[n].w, (1 - v) * scr[n].h]; // v points up, canvas y points down
  const api = {
    // Whether this screen can be tapped right now. controls.js uses it to decide whether to show a hint.
    touchable: (n) =>
      n === 'center'
        ? m.power === 'on' || m.power === 'standby' || (m.power === 'off' && !!get('seat'))
        : n === 'passenger'
          ? m.power === 'on'
          : false,
    // Hint text for the button under the crosshair; null if there is none
    hint(n, u, v) {
      if (u == null || v == null || !api.touchable(n)) return null;
      const s = scr[n];
      const [x, y] = uvpx(n, u, v);
      s.hintAt = t;
      if (n === 'center' && m.power === 'off') return 'Wake the screen';
      const r = n === 'center' ? view.center.hint(m, x, y, m.power === 'standby' && !m.menu) : view.passenger.hint(x);
      if (r.moved) s.dirty = true;
      return r.text;
    },
    // One tap. Returns the name of the button that was hit, or null if there was none.
    tap(n, u, v) {
      if (u == null || v == null || !api.touchable(n)) return null;
      const [x, y] = uvpx(n, u, v);
      let id;
      m.t = t;
      if (n === 'center' && m.power === 'off') {
        wake();
        id = 'light';
      } else if (n === 'center') {
        const idle = m.power === 'standby' && !m.menu;
        id = view.center.tap(m, x, y, idle);
        if (id && idle) m.menu = true;
      } else id = view.passenger.tap(m, x);
      if (!id) return null;
      wokeAt = t;
      scr[n].dirty = true;
      bus.emit('button', { id: 'screen_' + n });
      return id;
    },
    update(dt, time) {
      t = m.t = time;
      frame++;
      sense(dt);
      m.powerT = t - powerAt;
      m.modeT = t - modeAt;
      m.eventT = t - eventAt;
      if (m.power === 'boot' && m.powerT >= BOOT) power('on');
      else if (m.power === 'shutdown' && m.powerT >= SHUT) power('standby');
      else if (m.power === 'standby' && t - wokeAt > STANDBY) power('off');
      // Screens with a running animation keep redrawing
      const all = m.power === 'boot' || m.power === 'shutdown';
      const moving = {
        driver: all || m.modeT < 0.35,
        center: all || view.center.busy(t),
        passenger:
          all || view.passenger.busy(t) || (!!m.event && (m.eventT < 0.22 || (m.eventT > 3.6 && m.eventT < 4))),
      };
      // One more frame after it stops, so the image settles in its final state
      for (const n of NAMES) {
        const s = scr[n];
        if (moving[n] || s.moving) s.dirty = true;
        s.moving = moving[n];
      }
      // Crosshair moved away: clear the highlight
      for (const n of ['center', 'passenger']) if (t - scr[n].hintAt > 0.12 && view[n].leave()) scr[n].dirty = true;
      light(dt);
      first = null;
      let best = Infinity;
      for (const n of NAMES) {
        const s = scr[n];
        if (s.dirty && s.seen >= frame - 2 && t >= s.next && s.last < best) {
          best = s.last;
          first = n;
        }
      }
      if (prep.length && !ctx.manual && t > prepAt && !first) {
        prepAt = t + 0.15;
        prep.shift()();
      }
    },
    // For self-checks: current state, canvases, timing
    power: () => m.power,
    page: () => view.center.page,
    model: m,
    buttons: () => view.center.buttons(m.power === 'standby' && !m.menu),
    canvas: (n) => {
      draw(n);
      return scr[n].cv;
    },
    stats: () =>
      Object.fromEntries(
        NAMES.map((n) => [n, { ms: +scr[n].ms.toFixed(2), max: +scr[n].max.toFixed(2), count: scr[n].count }]),
      ),
  };
  return api;
}
