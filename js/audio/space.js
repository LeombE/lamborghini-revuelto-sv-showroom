// Spatial audio: the listener follows the camera. Fixed sources (spots) are placed by distance, direction and the
// difference in arrival time between the two ears; on top of that come the reverbs of two "rooms" and the occlusion
// between the inside and outside of the car.
// The left and right ears are computed here instead of using PannerNode: every parameter can glide smoothly while the
// head turns, without zipper noise, and each exhaust bank travels its own distance, so the tone audibly changes as you
// walk around the car.
import { clamp, lerp, smooth } from './dsp.js';

const SOUND = 343;
const LN = Math.log;
// Change a parameter smoothly: if the value has hardly changed, leave the audio thread alone. Filter parameters are
// switched to one update per 128 samples, which avoids recomputing the coefficients for every sample.
export function dial(ac, param, value, tc = 0.03, filter = false) {
  param.value = value;
  let last = value;
  if (filter)
    try {
      if (param.automationRate) param.automationRate = 'k-rate';
    } catch {
      /* Some browsers do not allow this, which is fine */
    }
  return (v, t = tc) => {
    if (Math.abs(v - last) <= Math.abs(last) * 0.0015 + 1e-6) return;
    last = v;
    param.setTargetAtTime(v, ac.currentTime, t);
  };
}
export const node = {
  gain: (ac, v = 1, ch = 0) => {
    const g = ac.createGain();
    g.gain.value = v;
    if (ch) {
      g.channelCount = ch;
      g.channelCountMode = 'explicit';
      g.channelInterpretation = ch > 2 ? 'discrete' : 'speakers';
    }
    return g;
  },
  biquad: (ac, type, f, q = 0.707, gain = 0) => {
    const b = ac.createBiquadFilter();
    b.type = type;
    b.frequency.value = f;
    b.Q.value = type === 'lowpass' || type === 'highpass' ? 20 * Math.log10(q) : q;
    b.gain.value = gain;
    return b;
  },
};

export function createSpace(ac) {
  const out = node.gain(ac);
  const me = { pos: [0, 1.7, 6], right: [1, 0, 0], front: [0, 0, -1], inside: 0, open: 0, shut: 0 };
  const spots = [];
  // All "airborne" sound in the hall (ambience and hall reverb) goes through one occlusion stage: it turns muffled when
  // the player is in the car with the doors closed
  const air = node.gain(ac, 1, 2);
  const airLp = node.biquad(ac, 'lowpass', 20000, 0.6);
  const airOut = node.gain(ac);
  const halls = [ac.createConvolver(), ac.createConvolver()];
  const late = ac.createDelay(1);
  const cabin = ac.createConvolver();
  const hallIn = node.gain(ac, 1, 1);
  const cabIn = node.gain(ac, 1, 1);
  const cabOut = node.gain(ac, 0.9);
  for (const c of [...halls, cabin]) c.normalize = false;
  late.delayTime.value = 0;
  air.connect(airLp).connect(airOut).connect(out);
  for (const c of halls) c.connect(air);
  late.connect(halls[1]);
  cabin.connect(cabOut).connect(out);
  const airHz = dial(ac, airLp.frequency, 20000, 0.05, true);
  const airGain = dial(ac, airOut.gain, 1, 0.05);
  // Structure-borne sound: the engine is right behind you, and its low frequencies come in through the body. Audible
  // only inside the car, full and solid.
  const body = node.gain(ac, 1, 1);
  const bodyLp = node.biquad(ac, 'lowpass', 330, 0.75);
  const bodyPk = node.biquad(ac, 'peaking', 72, 0.9, 3);
  const bodyG = node.gain(ac, 0);
  body.connect(bodyLp).connect(bodyPk).connect(bodyG);
  bodyG.connect(out);
  const bodyCab = node.gain(ac, 0.25);
  bodyG.connect(bodyCab).connect(cabIn);
  const bodyAmt = dial(ac, bodyG.gain, 0, 0.06);

  // Occlusion: the listener is inside and the source outside (or the other way around), with closed doors in between
  const blocked = (kind) =>
    kind === 'in' ? (1 - me.inside) * (1 - me.open * 0.8) : kind === 'door' ? me.shut * 0.25 : me.shut;
  // How a sound at a given position reaches the ears: returns direction, volume and low-pass frequency
  function hear(p, { ref = 1.2, kind = 'out', shutHz = 1100, shutGain = 0.5, aim = null } = {}) {
    const x = p[0] - me.pos[0];
    const y = p[1] - me.pos[1];
    const z = p[2] - me.pos[2];
    const d = Math.hypot(x, y, z) || 1e-3;
    const near = clamp(d / 0.45, 0, 1);
    const side = ((x * me.right[0] + y * me.right[1] + z * me.right[2]) / d) * near;
    const ahead = ((x * me.front[0] + y * me.front[1] + z * me.front[2]) / d) * near;
    const b = blocked(kind);
    // The outer ear blocks some of the high frequencies from behind
    let gain = ref / Math.max(ref, d);
    let hz = 19000 / (1 + Math.max(0, d - 2) * 0.09);
    hz *= 1 - 0.42 * Math.max(0, -ahead);
    // The exhaust tips point backward: from the front of the car they sound quiet and muffled
    if (aim) {
      const c = 0.5 - 0.5 * ((x * aim[0] + y * aim[1] + z * aim[2]) / d);
      gain *= lerp(0.55, 1, c);
      hz *= lerp(0.26, 1, c);
    }
    return {
      d,
      side,
      gain: gain * lerp(1, kind === 'in' ? 0.2 : shutGain, b),
      hz: Math.exp(lerp(LN(hz), LN(Math.min(hz, kind === 'in' ? 620 : shutHz)), b)),
    };
  }

  const api = {
    out,
    me,
    hallIn,
    cabIn,
    air,
    body,
    hear,
    spots,
    // Load the reverb impulse responses. The hall's is cut into a first and a second half, each with its own convolver:
    // loading it in one go would stall for more than 10 ms, but spread over two frames it goes unnoticed.
    *setHall(ch) {
      const n = ch[0].length >> 1;
      for (const i of [0, 1]) {
        const b = ac.createBuffer(2, n, ac.sampleRate);
        ch.forEach((c, k) => b.copyToChannel(c.subarray(i * n, (i + 1) * n), k));
        yield;
        halls[i].buffer = b;
        yield;
      }
      late.delayTime.value = n / ac.sampleRate;
      hallIn.connect(halls[0]);
      hallIn.connect(late);
    },
    setCabin(ch) {
      const b = ac.createBuffer(2, ch[0].length, ac.sampleRate);
      ch.forEach((c, k) => b.copyToChannel(c, k));
      cabin.buffer = b;
      cabIn.connect(cabin);
    },
    // Fixed source. opt is the same as for hear(), plus hall / cab = how much is sent to the hall and cabin reverbs.
    spot(pos, opt = {}) {
      const input = node.gain(ac, 1, 1);
      const lp = node.biquad(ac, 'lowpass', 16000, 0.55);
      const join = ac.createChannelMerger(2);
      const h = node.gain(ac, opt.hall ?? 0.28);
      const c = node.gain(ac, 0);
      input.connect(lp);
      input.connect(h).connect(hallIn);
      input.connect(c).connect(cabIn);
      const ears = [0, 1].map((e) => {
        const dl = ac.createDelay(0.25);
        const sh = node.biquad(ac, 'highshelf', 2300);
        const g = node.gain(ac, 0);
        lp.connect(dl).connect(sh).connect(g).connect(join, 0, e);
        return {
          delay: dial(ac, dl.delayTime, 0.005, 0.045),
          shade: dial(ac, sh.gain, 0, 0.04, true),
          gain: dial(ac, g.gain, 0, 0.025),
        };
      });
      join.connect(out);
      const s = {
        pos: [...pos],
        opt,
        input,
        hz: dial(ac, lp.frequency, 16000, 0.05, true),
        cab: dial(ac, c.gain, 0, 0.06),
        hall: dial(ac, h.gain, opt.hall ?? 0.28, 0.06),
        level: 1,
        update() {
          const r = hear(s.pos, s.opt);
          const base = Math.min(0.2, r.d / SOUND);
          s.hz(r.hz);
          const inCar = s.opt.kind === 'in' || s.opt.kind === 'door';
          s.cab((s.opt.cab ?? 0.2) * me.inside * (inCar ? 1 : 0.6 * r.gain));
          s.hall((s.opt.hall ?? 0.28) * (s.opt.kind === 'in' ? lerp(me.open, 1, 1 - me.inside) * 0.5 : 1));
          for (const [i, sgn] of [
            [0, -1],
            [1, 1],
          ]) {
            const k = r.side * sgn;
            ears[i].gain(r.gain * s.level * Math.cos(((1 - k * 0.72) * Math.PI) / 4) * 1.4142);
            ears[i].shade(-9 * Math.max(0, -k));
            ears[i].delay(base + 0.0004 - k * 0.00031);
          }
        },
      };
      spots.push(s);
      return s;
    },
    // Every frame: read the camera matrix, work out whether the listener is inside the car, update all sources. doors =
    // how far the two doors are open.
    update(camera, doors) {
      const m = camera.matrixWorld.elements;
      me.pos = [m[12], m[13], m[14]];
      me.right = [m[0], m[1], m[2]];
      me.front = [-m[8], -m[9], -m[10]];
      const [x, y, z] = me.pos;
      const box = (v, a, b, w) => smooth(a - w, a, v) * (1 - smooth(b, b + w, v));
      me.inside = box(x, -0.66, 0.66, 0.3) * box(y, 0.3, 1.0, 0.3) * box(z, -0.6, 0.9, 0.35);
      // A door that is only slightly open already lets in much of the outside sound
      const near = x >= 0 ? doors[0] : doors[1];
      const far = x >= 0 ? doors[1] : doors[0];
      me.open = 1 - (1 - near) ** 2.4 * (1 - 0.6 * far) ** 1.6;
      me.shut = me.inside * (1 - 0.9 * me.open);
      airHz(Math.exp(lerp(LN(20000), LN(720), me.shut)));
      airGain(lerp(1, 0.34, me.shut));
      bodyAmt(me.inside * 0.62);
      for (const s of spots) s.update();
    },
  };
  return api;
}

// Voice pool for one-shot sounds: the number is capped and nodes are disconnected when a sound ends, so nothing piles
// up over a long session
export function createVoices(ac, space, buffer, { max = 26 } = {}) {
  const live = new Set();
  const stats = { played: 0, stolen: 0, peak: 0 };
  const drop = (v) => {
    if (!live.delete(v)) return;
    v.src.onended = null;
    for (const n of v.nodes) n.disconnect();
  };
  const stop = (v, fade = 0.012) => {
    if (!v || v.dying || !live.has(v)) return;
    v.dying = true;
    const t = ac.currentTime;
    v.gain.gain.cancelScheduledValues(t);
    v.gain.gain.setTargetAtTime(0, t, fade);
    try {
      v.src.stop(t + fade * 6);
    } catch {
      drop(v);
    }
  };
  // Options: gain = volume, rate = playback rate, when = delay (s), to = connect straight to a node, spot = connect to
  // a fixed source, at = [x,y,z] of a temporary source (kind as in hear), pan = left/right, hall/cab = reverb amounts,
  // keep = this voice must not be stolen
  function play(
    name,
    {
      gain = 1,
      rate = 1,
      when = 0,
      to = null,
      spot = null,
      at = null,
      kind = 'in',
      pan = 0,
      hall = 0.25,
      cab = 0.25,
      keep = false,
    } = {},
  ) {
    const buf = typeof name === 'string' ? buffer(name) : name;
    if (!buf || !(gain > 0)) return null;
    if (live.size >= max) {
      let old = null;
      for (const v of live) if (!v.keep && !v.dying && (!old || v.end < old.end)) old = v;
      if (!old) return null;
      stop(old, 0.004);
      stats.stolen++;
      if (live.size >= max + 6) drop(old);
    }
    const t = ac.currentTime + when;
    const src = ac.createBufferSource();
    const g = node.gain(ac, gain);
    const nodes = [src, g];
    src.buffer = buf;
    src.playbackRate.value = rate;
    src.connect(g);
    if (to || spot) g.connect(to ?? spot.input);
    else {
      const p = ac.createStereoPanner();
      const r = at ? space.hear(at, { kind, ref: 0.6 }) : null;
      let head = g;
      p.pan.value = clamp(r ? r.side * 0.75 : pan, -1, 1);
      nodes.push(p);
      if (r) {
        g.gain.value = gain * r.gain;
        if (r.hz < 12000) {
          const lp = node.biquad(ac, 'lowpass', r.hz, 0.6);
          g.connect(lp);
          head = lp;
          nodes.push(lp);
        }
      }
      head.connect(p).connect(space.out);
      const i = space.me.inside;
      const h = node.gain(ac, hall * (1 - i * (1 - space.me.open * 0.5)));
      const c = node.gain(ac, cab * i);
      head.connect(h).connect(space.hallIn);
      head.connect(c).connect(space.cabIn);
      nodes.push(h, c);
    }
    const v = { name, src, gain: g, nodes, keep, end: t + buf.duration / rate, stop: (f) => stop(v, f) };
    src.onended = () => drop(v);
    src.start(t);
    live.add(v);
    stats.played++;
    stats.peak = Math.max(stats.peak, live.size);
    return v;
  }
  // sweep: cleans up a voice even if its onended never fires
  return {
    play,
    live,
    stats,
    sweep() {
      const t = ac.currentTime;
      for (const v of live) if (t > v.end + 0.6) drop(v);
    },
    clear() {
      for (const v of [...live]) stop(v, 0.01);
    },
  };
}
