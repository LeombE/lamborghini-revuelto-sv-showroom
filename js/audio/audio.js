// Entry point for all sound. Everything is synthesized in code; there are no audio files.
// Division of work: dsp (helpers) → engine-synth / sfx-synth (render clips offline; kitchen schedules that into idle
// time) → space (spatial audio and voices) → engine (engine runtime) → this file (connects events and sets the master
// volume).
import { SR, clamp } from './dsp.js';
import { createKitchen } from './kitchen.js';
import { createSpace, createVoices, dial, node } from './space.js';
import { createEngine } from './engine.js';
import { LAND_AT } from './sfx-synth.js';

const CEILING = 0.86; // Absolute ceiling of the master output (about -1.3 dBFS)
// The browser's compressor adds about +4 dB of makeup gain (measured); trimmed a little so even the loudest input stays
// near -2.6 dBFS
const LIMITER_TRIM = 0.89;
// When a state changes without a button event, this table supplies the sound of the matching part
const STATE_KEY = {
  hazard: 'btn_hazard',
  ambient: 'btn_ambient',
  ambientColor: 'strip',
  wing: 'btn_wing',
  headlights: 'btn_lights',
  driveMode: 'knob_drive',
  evMode: 'knob_ev',
};
const PLACE = {
  btn_lights: [0.56, 0.62, 0.58],
  paddle_L: [0.5, 0.72, 0.42],
  paddle_R: [0.24, 0.72, 0.42],
  knob_drive: [0.28, 0.66, 0.36],
  knob_ev: [0.46, 0.76, 0.38],
  strip: [0.2, 0.62, 0.5],
  reading: [0, 1.02, 0.1],
  cover_start: [0, 0.55, 0.4],
  dash: [0, 0.6, 0.55],
  wing: [0, 0.98, -2.15],
  lamps: [0, 4.3, -3],
};

// opt is for tests only: context = use an existing (offline) AudioContext, random = a repeatable random number source
export function createAudio(ctx, opt = {}) {
  if (ctx.manual && !opt.context) return { unlock() {}, play() {}, update() {} }; // Automated tests: no sound
  const { state, bus } = ctx;
  const rand = opt.random ?? Math.random;
  const raw = new Map();
  const clips = new Map();
  const sets = { on: [], off: [], bay: [] };
  let ac = null;
  let dead = false;
  let S = null;
  let stepSide = 0;
  let lastStep = -1;
  // A clip is ready: with an AudioContext, queue it for loading into an AudioBuffer; without one, keep it until the
  // user clicks
  const store = ({ name, kind, set }, v) => {
    if (kind !== 'pack') {
      raw.set(name, { kind, set, v });
      if (ac) pack(name);
    }
  };
  const kitchen = createKitchen(store, opt.kitchen);
  const pack = (name) =>
    kitchen.add({
      name,
      kind: 'pack',
      solo: name === 'hall',
      *make() {
        if (!raw.has(name)) return;
        const { kind, set, v } = raw.get(name);
        raw.delete(name);
        if (kind === 'loop') {
          sets[set].push({ rpm: v.rpm, buffer: box(v.chans) });
          sets[set].sort((p, q) => p.rpm - q.rpm);
        } else if (name === 'hall') yield* S.space.setHall(refit(v));
        else if (name === 'cabin') S.space.setCabin(refit(v));
        else {
          clips.set(name, box(v));
          if (name === 'air') ambience();
        }
      },
    });
  const box = (ch) => {
    const x = ac.createBuffer(ch.length, ch[0].length, SR);
    ch.forEach((c, i) => x.copyToChannel(c, i));
    return x;
  };
  // The requested clip is not in an AudioBuffer yet: if it is already rendered, load it right away; if not, move it to
  // the front of the queue and play a simplified "thud" or "tick" this time
  const urgent = (name) => {
    if (raw.has(name)) {
      clips.set(name, box(raw.get(name).v));
      raw.delete(name);
      return clips.get(name);
    }
    kitchen.rush(name);
    return /^(step|run|sit_land|door_|ignite|shudder|pop)/.test(name)
      ? spare.thud
      : /^(btn|knob|cover|paddle|screen|blink|handle|power|contactor|ui)/.test(name)
        ? spare.tick
        : null;
  };
  const spare = {};
  const plain = (sec, f) => box([Float32Array.from({ length: Math.round(sec * SR) }, (_, i) => f(i / SR))]);
  // Reverb impulse responses must match the sound card's sample rate
  const refit = (ch) => {
    const k = SR / ac.sampleRate;
    return k === 1
      ? ch
      : ch.map((c) => {
          const o = new Float32Array(Math.floor(c.length / k));
          for (let j = 0; j < o.length; j++) {
            const p = j * k;
            const a = p | 0;
            o[j] = c[a] + (p - a) * ((c[a + 1] ?? 0) - c[a]);
          }
          return o;
        });
  };

  // ---------- Startup: only after a user click ----------
  function open() {
    const AC = globalThis.AudioContext ?? globalThis.webkitAudioContext;
    if (opt.context) ac = opt.context;
    else {
      try {
        ac = new AC({ latencyHint: 'interactive', sampleRate: SR });
      } catch {
        ac = new AC();
      }
    }
    const space = createSpace(ac);
    const voices = createVoices(ac, space, (n) => clips.get(n) ?? urgent(n));
    const bank = {
      loops: (s) => sets[s],
      count: () => sets.on.length + sets.off.length + sets.bay.length,
      complete: () => kitchen.ready,
    };
    spare.thud = plain(
      0.16,
      (t) =>
        0.42 *
        Math.min(1, t * 900) *
        Math.exp(-t * 42) *
        (Math.sin(t * 560) + 0.5 * Math.sin(t * 1130)) *
        (1 - t / 0.16),
    );
    spare.tick = plain(
      0.03,
      (t) => 0.3 * Math.exp(-t * 330) * (Math.sin(t * 9400) + 0.7 * Math.sin(t * 17300)) * (1 - t / 0.03),
    );
    // Master output: limiter → safety clipper (idle in normal use, guarantees the level never exceeds -1 dBFS) → volume
    // → fade-out when the page goes to the background
    const lim = ac.createDynamicsCompressor();
    const trim = node.gain(ac, 1);
    const clip = ac.createWaveShaper();
    const vol = node.gain(ac, 0);
    const fade = node.gain(ac, 1);
    lim.threshold.value = -10;
    lim.knee.value = 8;
    lim.ratio.value = 16;
    lim.attack.value = 0.002;
    lim.release.value = 0.16;
    trim.gain.value = LIMITER_TRIM;
    const curve = new Float32Array(2049);
    for (let i = 0; i < 2049; i++) {
      const x = (i / 1024 - 1) * 2;
      const a = Math.abs(x);
      const k = 0.66;
      curve[i] = Math.sign(x) * (a < k ? a : k + (CEILING - k) * Math.tanh((a - k) / (CEILING - k)));
    }
    clip.curve = curve;
    space.out.connect(lim).connect(trim).connect(node.gain(ac, 0.5)).connect(clip);
    clip.connect(vol).connect(fade).connect(ac.destination);
    S = {
      space,
      voices,
      vol: dial(ac, vol.gain, 0, 0.018),
      fade: fade.gain,
      doors: {},
      hz: null,
      blink: null,
      flash: false,
      pend: [],
      clock: 0,
    };
    S.engine = createEngine(ac, space, voices, bank, rand);
    S.core = space.spot([0, 0.42, -0.2], { ref: 0.6, kind: 'in', hall: 0.04, cab: 0.2 });
    for (const [side, x] of [
      ['L', 0.97],
      ['R', -0.97],
    ])
      S.doors[side] = {
        x,
        spot: space.spot([x, 0.58, 0.45], { ref: 0.9, kind: 'door', hall: 0.24, cab: 0.3 }),
        last: ctx.car?.doorAmount?.(side) ?? 0,
        v: 0,
        strut: null,
        sealed: true,
        opening: false,
      };
    for (const name of [...raw.keys()].reverse()) pack(name);
    if (state.get('engine') !== 'off') {
      S.engine.change(state.get('engine'));
      power(true);
    }
    if (state.get('hazard')) blinker(true);
    level();
    if (!opt.context) {
      ac.resume?.().catch?.(() => {});
      watchPage();
    }
  }
  const level = () => S?.vol(state.get('muted') ? 0 : clamp(state.get('volume'), 0, 1) ** 1.6);
  function watchPage() {
    // Page hidden: fade out, then suspend; page visible again: resume, then fade in
    let timer = 0;
    const go = (v, tc) => {
      const t = ac.currentTime;
      S.fade.cancelScheduledValues(t);
      S.fade.setTargetAtTime(v, t, tc);
    };
    const sync = () => {
      clearTimeout(timer);
      if (document.hidden) {
        go(0, 0.05);
        timer = setTimeout(() => {
          if (document.hidden) ac.suspend().catch(() => {});
        }, 260);
      } else
        ac.resume()
          .then(() => go(1, 0.12))
          .catch(() => {});
    };
    document.addEventListener('visibilitychange', sync);
    for (const e of ['pointerdown', 'keydown'])
      addEventListener(
        e,
        () => {
          if (ac.state !== 'running' && !document.hidden) ac.resume().catch(() => {});
        },
        { passive: true },
      );
  }

  // ---------- Individual sounds ----------
  const where = (id) => {
    const o = ctx.car?.node?.(id);
    if (!o?.matrixWorld) return PLACE[id] ?? null;
    o.updateWorldMatrix?.(true, false);
    const m = o.matrixWorld.elements;
    return [m[12], m[13], m[14]];
  };
  const cue = (name, o) => (opt.context || ac.state === 'running' ? S.voices.play(name, o) : null);
  const vary = (k) => 1 + (rand() * 2 - 1) * k;
  function press(id) {
    // A physical control was pressed or turned
    // The cover's sound follows state:startCover, so opening and closing never get mixed up
    if (id === 'cover_start') return;
    const o = { at: where(id) ?? PLACE.dash, hall: 0.06, cab: 0.32 };
    if (id === 'btn_start') cue('btn_start', { ...o, gain: 0.62 });
    else if (/^knob/.test(id)) cue('knob' + ((rand() * 3) | 0), { ...o, gain: 0.55, rate: vary(0.04) });
    else if (/^paddle/.test(id)) cue('paddle', { ...o, gain: 0.45, rate: vary(0.03) });
    else if (/^screen/.test(id)) cue('screen', { ...o, gain: 0.42, rate: vary(0.02) });
    else if (id === 'strip') cue('ui_soft', { ...o, gain: 0.3, rate: vary(0.04) });
    else if (/^btn_(P|R|M|hazard)$/.test(id)) cue('btn_soft', { ...o, gain: 0.55, rate: vary(0.03) });
    else cue('btn' + ((rand() * 3) | 0), { ...o, gain: 0.45, rate: vary(0.03) });
  }
  function power(on) {
    // High-voltage system: the faint high-frequency sound of the contactors and inverter
    if (on && !S.hz) {
      const g = node.gain(ac, 0);
      const a = ac.createOscillator();
      const b = ac.createOscillator();
      const gb = node.gain(ac, 0.45);
      a.frequency.value = 5100;
      b.frequency.value = 7686;
      a.connect(g);
      b.connect(gb).connect(g);
      g.connect(S.core.input);
      const t = ac.currentTime;
      g.gain.setValueAtTime(0, t);
      g.gain.setTargetAtTime(0.0042, t + 0.55, 0.22);
      a.start(t);
      b.start(t);
      S.hz = { g, a, b, gb };
    } else if (!on && S.hz) {
      const { g, a, b, gb } = S.hz;
      const t = ac.currentTime;
      g.gain.cancelScheduledValues(t);
      g.gain.setTargetAtTime(0, t, 0.03);
      a.onended = () => {
        for (const n of [g, a, b, gb]) n.disconnect();
      };
      a.stop(t + 0.3);
      b.stop(t + 0.3);
      S.hz = null;
    }
  }
  const lit = () => {
    const b = typeof ctx.car?.blink === 'function' ? ctx.car.blink() : ctx.car?.blink;
    return b === undefined || b === null ? null : typeof b === 'object' ? null : +b > 0.5;
  };
  const blinker = (on) => {
    S.blink = on ? { t: S.clock, was: false } : null;
  };
  // Hall background: a very low rumble + air conditioning + a touch of high-frequency air, all filtered from one pink
  // noise
  function ambience() {
    const src = (rate) => {
      const s = ac.createBufferSource();
      s.buffer = clips.get('air');
      s.loop = true;
      s.playbackRate.value = rate;
      s.start(ac.currentTime, rand() * 3);
      return s;
    };
    const a = src(0.71);
    const b = src(1);
    const lay = (s, type, f, q) => {
      const k = node.biquad(ac, type, f, q);
      const g = node.gain(ac, 0);
      s.connect(k).connect(g).connect(S.space.air);
      return dial(ac, g.gain, 0, 0.9);
    };
    S.amb = [
      lay(a, 'lowpass', 74, 0.8),
      lay(b, 'bandpass', 380, 0.4),
      lay(b, 'highpass', 3600, 0.6),
      lay(a, 'bandpass', 118, 6),
    ];
  }
  function door(side, open) {
    const d = S.doors[side];
    const o = { spot: d.spot };
    const inside = S.space.me.inside > 0.5;
    d.opening = open;
    d.sealed = open;
    if (open) {
      cue(inside ? 'handle_in' : 'handle_out', { ...o, gain: 0.5, rate: vary(0.02) });
      cue('unseal', { ...o, gain: 0.55, when: 0.11, rate: vary(0.05) });
    } else cue('handle_in', { ...o, gain: 0.12, rate: vary(0.04) });
    if (!d.strut && clips.has('air')) {
      const s = ac.createBufferSource();
      const k = node.biquad(ac, 'bandpass', 900, 0.8);
      const h = node.biquad(ac, 'highpass', 340, 0.7);
      const g = node.gain(ac, 0);
      s.buffer = clips.get('air');
      s.loop = true;
      s.connect(k).connect(h).connect(g).connect(d.spot.input);
      s.start(ac.currentTime, rand() * 3);
      s.onended = () => {
        for (const n of [s, k, h, g]) n.disconnect();
      };
      d.strut = { s, hz: dial(ac, k.frequency, 900, 0.03, true), gain: dial(ac, g.gain, 0, 0.03), idle: 0 };
    }
  }
  // From inside the car you also feel the air being compressed
  function shut(side) {
    const d = S.doors[side];
    if (d.sealed) return;
    d.sealed = true;
    const o = { spot: d.spot };
    cue('door_seal', { ...o, gain: 0.62, rate: vary(0.02), keep: true });
    cue('door_latch', { ...o, gain: 0.5, when: 0.085, rate: vary(0.02), keep: true });
    cue('door_seal', { to: S.space.body, gain: 0.5, rate: 0.86 });
  }
  // Footsteps: each foot has several samples, and the same one is never used twice in a row; steps while crouching and
  // the final step when stopping are softer
  function step({ run = false, foot, crouch = false, soft = false, when = 0, k = 1 } = {}) {
    stepSide = foot === 0 || foot === 1 ? foot : stepSide ^ 1;
    let i;
    do i = ((rand() * (run ? 3 : 4)) | 0) * 2 + stepSide;
    while (i === lastStep);
    lastStep = i;
    cue((run ? 'run' : 'step') + i, {
      gain: k * (run ? 0.34 : 0.24) * (crouch ? 0.5 : 1) * (soft ? 0.5 : 1) * vary(0.22),
      rate: vary(0.055),
      when,
      pan: stepSide ? 0.14 : -0.14,
      hall: 0.34,
    });
  }
  // Getting in, getting out, switching seats. Reacts only to player:pose, which fires at the moment the player actually
  // starts to sit down; state:mode already changes on the key press, when the player may still be walking over.
  // All timing comes from the event: duration = length of the whole move, seatAt = seconds until the player lands on
  // the seat cushion (absent when getting out).
  function pose({ kind, duration, seatAt }) {
    if (!/^(enter|exit|switch)$/.test(kind)) return;
    const len = duration > 0 ? duration : { enter: 2.2, exit: 1.65, switch: 1.3 }[kind];
    const land = seatAt > 0 ? seatAt : len * 0.7;
    const room = { hall: 0.1, cab: 0.3 };
    const any = (n, k) => n + ((rand() * k) | 0);
    const rustle = (from, to, g) => {
      for (let t = from, last = -1; t < to; t += 0.17 + rand() * 0.16) {
        let i;
        do i = (rand() * 5) | 0;
        while (i === last);
        last = i;
        cue('cloth' + i, { ...room, gain: g * vary(0.35), rate: vary(0.12), when: t, pan: (rand() - 0.5) * 0.5 });
      }
    };
    // After climbing out, the feet touch down one after the other
    if (kind === 'exit') {
      cue('sit_rise', { ...room, gain: 0.5, rate: vary(0.04), when: 0.02 });
      rustle(0.08, len * 0.7, 0.17);
      step({ when: len * 0.757, k: 0.9 });
      step({ when: len * 0.97, k: 0.8 });
      return;
    }
    if (kind === 'switch') cue(any('leather', 3), { ...room, gain: 0.34, when: 0.03 });
    rustle(0.05, land - 0.12, 0.18);
    cue('sit_land', { ...room, gain: kind === 'enter' ? 0.62 : 0.46, when: Math.max(0, land - LAND_AT), keep: true });
    rustle(land + 0.22, Math.max(land + 0.3, len), 0.1);
    cue(any('leather', 3), { ...room, gain: 0.15 * vary(0.3), rate: vary(0.08), when: land + 0.62 + rand() * 0.25 });
  }

  // ---------- Wiring ----------
  const on = (type, fn) =>
    bus.on(type, (e) => {
      if (S) fn(e ?? {});
    });
  on('door:moving', ({ side, open }) => door(side, open));
  on('door:done', ({ side, open }) => {
    if (open) cue('door_top', { spot: S.doors[side].spot, gain: 0.42, rate: vary(0.03) });
    else shut(side);
  });
  on('player:step', step);
  on('player:pose', pose);
  on('button', ({ id }) => {
    S.told = S.clock;
    press(String(id));
  });
  for (const [k, id] of Object.entries(STATE_KEY)) on('state:' + k, () => S.pend.push({ id }));
  on('state:startCover', ({ value }) =>
    cue(value ? 'cover_open' : 'cover_close', {
      at: where('cover_start'),
      hall: 0.06,
      cab: 0.32,
      gain: 0.5,
      rate: vary(0.02),
    }),
  );
  on('state:engine', ({ value, old }) => {
    S.engine.change(value);
    const live = value !== 'off';
    if (live === (old !== 'off')) return;
    power(live);
    cue(live ? 'power_on' : 'power_off', { spot: S.core, gain: live ? 0.5 : 0.4 });
    if (live) cue('chime', { at: PLACE.dash, gain: 0.34, when: 0.07, hall: 0.03, cab: 0.4 });
  });
  for (const [k, r] of [
    ['driveMode', { citta: 0.84, strada: 1, sport: 1.19, corsa: 1.335 }],
    ['evMode', { recharge: 0.75, hybrid: 0.89, performance: 1 }],
  ])
    on('state:' + k, ({ value }) => {
      if (state.get('engine') !== 'off')
        cue('mode', { at: PLACE.dash, gain: 0.2, rate: r[value] ?? 1, when: 0.06, hall: 0.02, cab: 0.35 });
    });
  on('state:wing', ({ value }) =>
    cue('wing', { at: PLACE.wing, kind: 'out', gain: 0.32, rate: value ? 1 : 0.93, when: 0.04 }),
  );
  on('state:mood', () => cue('contactor', { at: PLACE.lamps, kind: 'out', gain: 0.8, hall: 0.9 }));
  on('state:hazard', ({ value }) => blinker(value));
  on('state:volume', level);
  on('state:muted', level);

  function frame(dt) {
    S.clock += dt;
    const { car } = ctx;
    const amt = (s) => car?.doorAmount?.(s) ?? 0;
    S.space.update(ctx.camera, [amt('L'), amt('R')]);
    S.engine.update(dt, { car: car?.rpm ?? 0, throttle: state.get('throttle') ?? 0, mode: state.get('driveMode') });
    // No second sound if a button event already arrived at about the same time
    if (S.pend.length) {
      for (const p of S.pend) if (S.told === undefined || S.clock - S.told > 0.12) press(p.id);
      S.pend.length = 0;
    }
    // Gas strut: loudness follows the door's speed, tone follows how far the door is open
    for (const side of ['L', 'R']) {
      const d = S.doors[side];
      const a = amt(side);
      const v = dt > 0 ? (a - d.last) / dt : 0;
      d.v += (v - d.v) * Math.min(1, dt * 18);
      d.last = a;
      d.spot.pos = [d.x + Math.sign(d.x) * 0.1 * a, 0.58 + 0.62 * a, 0.45 + 0.3 * a];
      if (!d.sealed && a < 0.012) shut(side);
      if (d.strut) {
        const s = Math.min(1.6, Math.abs(d.v));
        d.strut.gain(0.34 * s ** 1.15 * (d.opening ? 1 : 0.8));
        d.strut.hz((d.opening ? 620 : 820) + 1100 * a + 420 * s);
        d.strut.idle = s < 0.01 ? d.strut.idle + dt : 0;
        if (d.strut.idle > 0.4) {
          d.strut.gain(0, 0.03);
          d.strut.s.stop(ac.currentTime + 0.25);
          d.strut = null;
        }
      }
    }
    // The player walks up and the lights flash a welcome: both door locks give a soft "click"
    const flash = lit();
    if (flash && !S.flash && !state.get('hazard'))
      for (const d of Object.values(S.doors))
        cue('handle_in', { spot: d.spot, gain: 0.15, rate: 1.22, when: d.x > 0 ? 0 : 0.012 });
    S.flash = flash;
    if (S.blink) {
      const k = flash;
      const now = k ?? (S.clock - S.blink.t) % 0.7 < 0.35;
      if (now !== S.blink.was) {
        S.blink.was = now;
        cue(now ? 'blink_on' : 'blink_off', { at: [0.37, 0.74, 0.62], gain: 0.34, hall: 0.03, cab: 0.25 });
      }
    }
    if (S.amb) {
      const t = S.clock;
      const night = state.get('mood') === 'night';
      const gust = 1 + 0.16 * Math.sin(t * 0.21) + 0.09 * Math.sin(t * 0.57 + 1.3);
      S.amb[0](night ? 0.105 : 0.085);
      S.amb[1]((night ? 0.0115 : 0.0205) * gust);
      S.amb[2](night ? 0.0035 : 0.0075);
      S.amb[3](night ? 0.018 : 0.009);
    }
    S.voices.sweep();
  }

  return {
    // Call this after the user clicks. Calling it again is harmless: from the second call on, it only wakes up audio
    // that the browser has suspended.
    unlock() {
      if (dead) return;
      if (ac) {
        if (!opt.context && ac.state !== 'running') ac.resume?.().catch?.(() => {});
        return;
      }
      try {
        open();
      } catch (e) {
        dead = true;
        S = null;
        kitchen.stop();
        console.warn('[audio] could not start sound, carrying on muted', e?.message ?? e);
      }
    },
    // Play a sound manually. For names, see RECIPES in sfx-synth.js; step / run / btn / knob / pop / cool pick a
    // variant automatically. For options, see play() in space.js.
    play(name, o = {}) {
      if (!S) return null;
      const n = { btn: 3, knob: 3, pop: 6, cool: 3 }[name];
      if (name === 'step' || name === 'run') return step({ ...o, run: name === 'run' });
      return cue(n ? name + ((rand() * n) | 0) : name, { gain: 0.4, ...o });
    },
    update(dt) {
      if (S && (opt.context || ac.state === 'running')) frame(dt);
    },
    // Read-only info for tests and debugging
    get info() {
      return {
        ready: kitchen.ready,
        kitchen: kitchen.stats,
        state: ac?.state ?? (dead ? 'dead' : 'locked'),
        voices: S?.voices.live.size ?? 0,
        played: S?.voices.stats,
        engine: S && { phase: S.engine.phase, rpm: S.engine.rpm, load: S.engine.load },
        inside: S?.space.me.inside,
        shut: S?.space.me.shut,
      };
    },
    kitchen: opt.context ? kitchen : undefined,
  };
}
