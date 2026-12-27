// Engine runtime: all loops run at the same time, and one shared "rpm" signal drives their playback rate, so their
// crank phases always stay locked together. They are then crossfaded by engine speed and load.
import { clamp, lerp, db, smooth } from './dsp.js';
import { STOP_FROM, STOP_SEC } from './sfx-synth.js';
import { dial, node } from './space.js';

// Engine speed → volume (dB). The loops themselves all have the same loudness; these curves alone decide the level,
// which keeps rpm sweeps smooth.
const VOL = {
  on: [
    [600, -3],
    [2000, 1],
    [3500, 4],
    [5000, 6],
    [7000, 8.5],
    [9400, 10],
  ],
  off: [
    [300, -12],
    [620, -7],
    [960, -5],
    [2200, -4.5],
    [4000, -3],
    [7000, 0],
    [9500, 1.5],
  ],
  intake: [
    [600, -8],
    [2500, -2],
    [5000, 3],
    [7500, 6],
    [9500, 7],
  ],
  mech: [
    [300, -20],
    [960, -14],
    [3000, -11],
    [6000, -7],
    [9500, -4],
  ],
};
const along = (t, x) => {
  let i = 1;
  while (i < t.length - 1 && x > t[i][0]) i++;
  const [a, b] = [t[i - 1], t[i]];
  return lerp(a[1], b[1], clamp((x - a[0]) / (b[0] - a[0]), 0, 1));
};
// Drive mode = how far the exhaust valve opens: [volume dB, low-pass Hz, treble dB, amount of backfire]
const VALVE = {
  citta: [-4, 2600, -3, 0],
  strada: [0, 9000, 0, 0.75],
  sport: [1, 14000, 1.5, 1.15],
  corsa: [2, 18000, 2.5, 1.7],
};

export function createEngine(ac, space, voices, bank, rand = Math.random) {
  // Two buses: exhaust (two channels = left and right banks) and engine bay (three channels = left intake, right
  // intake, mechanical)
  const ex = node.gain(ac, 1, 2);
  const lp = node.biquad(ac, 'lowpass', 9000, 0.6);
  const hs = node.biquad(ac, 'highshelf', 2600, 0.7, 0);
  const sp = ac.createChannelSplitter(2);
  const bay = node.gain(ac, 1, 3);
  const sb = ac.createChannelSplitter(3);
  const L = { on: node.gain(ac, 0, 2), off: node.gain(ac, 0, 2) };
  const inL = node.gain(ac, 0);
  const inR = node.gain(ac, 0);
  const mech = node.gain(ac, 0);
  const bodyEx = node.gain(ac, 1.2, 1);
  const bodyIn = node.gain(ac, 0.5, 1);
  L.on.connect(ex);
  L.off.connect(ex);
  ex.connect(lp).connect(hs).connect(sp);
  hs.connect(bodyEx).connect(space.body);
  bodyIn.connect(space.body);
  bay.connect(sb);
  sb.connect(inL, 0);
  sb.connect(inR, 1);
  sb.connect(mech, 2);
  const TAIL = { ref: 1.3, hall: 0.3, cab: 0.16, shutHz: 1500, shutGain: 0.55, aim: [0, 0.2, -0.98] };
  const BAY = { ref: 1.0, hall: 0.22, cab: 0.3, shutHz: 4200, shutGain: 0.9 };
  const tailL = space.spot([0.06, 0.78, -2.42], TAIL);
  const tailR = space.spot([-0.06, 0.78, -2.42], TAIL);
  const bayL = space.spot([0.17, 0.8, -1.2], BAY);
  const bayR = space.spot([-0.17, 0.8, -1.2], BAY);
  sp.connect(tailL.input, 0);
  sp.connect(tailR.input, 1);
  for (const [g, s] of [
    [inL, bayL],
    [inR, bayR],
  ]) {
    g.connect(s.input);
    mech.connect(s.input);
    g.connect(bodyIn);
  }
  const set = {
    on: dial(ac, L.on.gain, 0, 0.025),
    off: dial(ac, L.off.gain, 0, 0.025),
    inL: dial(ac, inL.gain, 0, 0.03),
    inR: dial(ac, inR.gain, 0, 0.03),
    mech: dial(ac, mech.gain, 0, 0.03),
    hz: dial(ac, lp.frequency, 9000, 0.05, true),
    hi: dial(ac, hs.gain, 0, 0.05, true),
  };
  let rig = null;
  let phase = 'off';
  let rpm = 0;
  let load = 0;
  let prevCar = 0;
  let fired = -9;
  let crank = null;
  let hot = 0;
  let pops = [];
  let cut = 0;
  let coolAt = 0;
  let coolN = 0;
  let clock = 0;
  let spun = 0;

  // Start spinning: all loops start from crank angle 0° at the same moment, playback rate = current rpm / loop rpm
  function spin(at) {
    const start = ac.currentTime + 0.012;
    const rev = ac.createConstantSource();
    const out = node.gain(ac, 0);
    const parts = [];
    const sets = { on: [], off: [], bay: [] };
    rev.offset.value = at;
    rev.start(start);
    spun = bank.count();
    for (const name of ['on', 'off', 'bay'])
      for (const { rpm: base, buffer } of bank.loops(name)) {
        const s = ac.createBufferSource();
        const k = node.gain(ac, 1 / base);
        const g = node.gain(ac, 0, buffer.numberOfChannels);
        s.buffer = buffer;
        s.loop = true;
        s.playbackRate.value = 0;
        rev.connect(k).connect(s.playbackRate);
        s.connect(g).connect(name === 'bay' ? bay : L[name]);
        s.start(start);
        sets[name].push({ base, set: dial(ac, g.gain, 0, 0.018) });
        parts.push(s, k, g);
      }
    // Loops not rendered yet: an oscillator fills in at 1.5x engine speed, so its 4th harmonic is the firing frequency
    if (!sets.on.length && !sets.off.length) {
      const re = new Float32Array(33);
      const im = new Float32Array(33);
      for (const [k, a] of [
        [1, 0.1],
        [2, 0.35],
        [3, 0.2],
        [4, 1],
        [5, 0.15],
        [6, 0.35],
        [8, 0.6],
        [12, 0.35],
        [16, 0.2],
        [24, 0.1],
      ])
        im[k] = a;
      const osc = ac.createOscillator();
      osc.setPeriodicWave(ac.createPeriodicWave(re, im));
      osc.frequency.value = 0;
      const k = node.gain(ac, 1 / 40);
      const g = node.gain(ac, 0.12);
      rev.connect(k).connect(osc.frequency);
      osc.connect(g).connect(L.on);
      g.connect(L.off);
      osc.start(start);
      parts.push(osc, k, g);
    }
    const turn = dial(ac, rev.offset, at, 0.022);
    return {
      sets,
      turn,
      stop() {
        for (const p of [...parts, rev]) {
          try {
            p.stop?.(ac.currentTime + 0.25);
          } catch {
            /* Never started */
          }
        }
        const last = rev;
        last.onended = () => {
          for (const p of [...parts, rev, out]) p.disconnect();
        };
        for (const l of Object.values(sets)) for (const x of l) x.set(0, 0.03);
      },
    };
  }
  const halt = () => {
    rig?.stop();
    rig = null;
  };
  // Crossfade between two neighboring engine speeds. The two loops are half coherent and half incoherent; the weights
  // are normalized for that, so the level neither sags nor swells in the middle.
  function blend(list, r) {
    let i = 0;
    while (i < list.length - 1 && r >= list[i + 1].base) i++;
    const a = list[i];
    const b = list[i + 1];
    const x = b && r > a.base ? Math.log(r / a.base) / Math.log(b.base / a.base) : 0;
    const k = x * x * (3 - 2 * x);
    const n = 1 / Math.sqrt((1 - k) ** 2 + k * k + 2 * 0.55 * k * (1 - k));
    list.forEach((l, j) => l.set(j === i ? (1 - k) * n : j === i + 1 ? k * n : 0));
  }
  const shot = (name, gain, o = {}) => voices.play(name, { gain, to: ex, keep: true, ...o });
  function fire() {
    phase = 'run';
    fired = clock;
    crank?.stop(0.03);
    crank = null;
    shot('ignite', db(2.5));
    halt();
    rig = spin(rpm);
  }

  return {
    get rpm() {
      return rpm;
    },
    get phase() {
      return phase;
    },
    get load() {
      return load;
    },
    // State changes: off → starting → on → off. Engine speed always comes from the car module (car.rpm), so the sound
    // and the tachometer always agree.
    change(value) {
      if (value === 'starting') {
        phase = 'crank';
        rpm = load = 0;
        crank?.stop();
        crank = null;
        coolN = 0;
        halt();
      } else if (value === 'on') {
        if (phase === 'crank') fire();
        else if (phase !== 'run') {
          phase = 'run';
          rpm = 950;
          halt();
          rig = spin(rpm);
        }
      } else if (value === 'off' && phase !== 'off') {
        crank?.stop(0.04);
        crank = null;
        phase = rig ? 'coast' : 'off';
      }
    },
    update(dt, { car = 0, throttle = 0, mode = 'strada' }) {
      clock += dt;
      const v = VALVE[mode] ?? VALVE.strada;
      const since = clock - fired;
      let want = 0;
      // Driver display self-test done, rpm leaves 0: the starter cranks; once rpm shoots up (or the state becomes on),
      // the engine has fired
      if (phase === 'crank') {
        rpm = car;
        if (!crank && car > 20) crank = shot('crank', db(-7), { to: bayR.input });
        if (car > 700) fire();
      }
      if (phase === 'run') {
        rpm = car > 60 ? car : lerp(rpm, 950, Math.min(1, dt * 6));
        want = Math.max(0.62 * (1 - smooth(0.22, 0.7, since)), throttle > 0.02 ? lerp(0.45, 1, throttle) : 0);
      }
      // Shutdown: follow the car's rpm down, below 640 rpm switch to the pre-rendered shutdown tail, then the whole car
      // shudders once
      if (phase === 'coast') {
        rpm = car > 0 ? Math.min(rpm, car) : rpm * (1 - Math.min(0.2, dt * 3));
        if (rpm < STOP_FROM) {
          phase = 'tail';
          shot('stop_tail', db(-5.5));
          for (const o of [
            { gain: 0.3, spot: bayL },
            { gain: 0.16, to: space.body },
          ])
            voices.play('shudder', { ...o, when: STOP_SEC - 0.05 });
          halt();
          coolAt = clock + 5;
          coolN = 16;
        }
      } else if (phase === 'tail') rpm = car;
      load += (want - load) * Math.min(1, dt / (want > load ? 0.06 : 0.09));
      // Throttle released: unburned fuel crackles in the exhaust. A whole string of pops is scheduled at once: dense at
      // first, then sparse, some loud, some soft, now and then two in quick succession. Pressing the throttle again
      // cancels them.
      if (throttle > 0.5 && rpm > 3000) hot = Math.min(1, hot + dt * 2.5);
      else if (throttle < 0.1 && hot > 0.15) {
        const n = Math.round(v[3] * (5 + rand() * 5) * hot);
        pops = [];
        for (let i = 0; i < n; i++) {
          const at = 0.05 + 1.35 * rand() ** 1.7;
          const p = (0.32 + rand() ** 1.7) * Math.exp(-at / 1.3);
          pops.push([clock + at, p]);
          if (rand() < 0.35) pops.push([clock + at + 0.03 + rand() * 0.035, p * 0.7]);
        }
        pops.sort((x, y) => x[0] - y[0]);
        hot = 0;
      }
      if (throttle > 0.3) pops.length = 0;
      while (pops.length && clock >= pops[0][0]) {
        const p = pops.shift()[1];
        if (phase === 'run' && rpm > 1500)
          shot('pop' + ((rand() * 6) | 0), 1.75 * (0.6 + 0.35 * v[3]) * p, { rate: 0.8 + rand() * 0.45, keep: false });
      }
      // Ticking of the exhaust as it cools down
      if (coolN > 0 && phase === 'tail' && clock >= coolAt) {
        coolN--;
        coolAt = clock + 1.2 + rand() * (9 - coolN * 0.3);
        voices.play('cool' + ((rand() * 3) | 0), {
          gain: 0.05 + rand() * 0.06,
          rate: 0.85 + rand() * 0.35,
          spot: tailL,
        });
      }
      // All loops are ready: switch to the complete set
      if (rig && bank.count() !== spun && bank.complete()) {
        rig.stop();
        rig = spin(rpm);
      }
      if (!rig) {
        prevCar = car;
        if (phase === 'crank') {
          set.hz(v[1]);
          set.hi(v[2]);
        }
        return;
      }
      // At the redline the car module cuts the fuel and the rpm dips: the sound stutters along with it, now and then
      // with a pop
      const chop = phase === 'run' && throttle > 0.5 && car > 8600 && car < prevCar - 8;
      if (chop && cut < 0.2 && rand() < 0.4 * v[3])
        shot('pop' + ((rand() * 6) | 0), 0.55, { rate: 0.9 + rand() * 0.4, keep: false });
      cut += ((chop ? 1 : 0) - cut) * Math.min(1, dt / 0.016);
      // The idle wanders very slightly so that it does not sound dead; at high rpm there is almost no wander
      const c = clock;
      const idle = 1 - smooth(1100, 2600, rpm);
      const wander =
        1 +
        (0.0032 * Math.sin(c * 2.63) + 0.0024 * Math.sin(c * 7.1 + 1) + 0.0016 * Math.sin(c * 15.7 + 2)) *
          lerp(0.25, 1, idle);
      const r = clamp(rpm * wander, 60, 10500);
      rig.turn(r);
      blend(rig.sets.on, r);
      blend(rig.sets.off, r);
      blend(rig.sets.bay, r);
      prevCar = car;
      const fuel = phase === 'coast' ? db(-4) : 1;
      const breath = 1 + 0.05 * idle * Math.sin(c * 3.9 + 0.5);
      const over = smooth(0.12, 0.55, since);
      const a = Math.min(1, load * 1.15) * (1 - 0.6 * cut);
      set.on(db(along(VOL.on, r) + v[0]) * a * over);
      set.off(db(along(VOL.off, r) + v[0]) * (1 - a) ** 0.8 * fuel * breath * over);
      const inn = db(along(VOL.intake, r)) * lerp(0.16, 1, a) * over;
      set.inL(inn);
      set.inR(inn);
      set.mech(db(along(VOL.mech, r)) * over);
      set.hz(v[1] * lerp(0.55, 1, Math.max(a, smooth(2500, 6000, r))));
      set.hi(v[2] * a);
    },
    stop() {
      crank?.stop();
      crank = null;
      halt();
      phase = 'off';
    },
  };
}
