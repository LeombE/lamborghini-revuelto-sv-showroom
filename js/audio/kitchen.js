// Kitchen: renders all clips in tiny steps during idle time, taking at most a few milliseconds per frame so the frame
// rate does not suffer. It starts as soon as the page loads and needs no AudioContext.
import { RECIPES, cook } from './sfx-synth.js';
import { LOOPS, cookLoop } from './engine-synth.js';

export function createKitchen(onReady, { budget = 6, now = () => performance.now() } = {}) {
  const fx = (n, f) => ({ name: n, kind: 'clip', make: () => cook(f) });
  const todo = [];
  const cut = RECIPES.findIndex(([n]) => n === 'cover_open');
  const early = RECIPES.slice(0, cut).map(([n, f]) => fx(n, f));
  const late = RECIPES.slice(cut).map(([n, f]) => fx(n, f));
  const loops = LOOPS.map((l) => ({ name: l.name, kind: 'loop', set: l.set, make: () => cookLoop(l) }));
  // Footsteps and doors → sparse set of engine loops → other sound effects → remaining engine loops
  todo.push(...early, ...loops.slice(0, 5), ...late, ...loops.slice(5));
  const stats = {
    total: todo.length,
    done: 0,
    busy: 0,
    longest: 0,
    step: 0,
    where: '',
    slices: 0,
    started: now(),
    finished: 0,
  };
  let cur = null;
  let it = null;
  let dead = false;
  function slice(deadline) {
    if (dead) return;
    const t0 = now();
    const limit =
      deadline && !deadline.didTimeout ? Math.max(1.5, Math.min(budget, deadline.timeRemaining() - 1)) : budget;
    let step = 0;
    do {
      // solo = a job whose single step takes several ms; it gets a time slice of its own
      if (!it) {
        cur = todo.shift();
        if (!cur) {
          stats.finished = now();
          return;
        }
        it = cur.make();
      }
      if (cur.solo && step) break;
      const a = now();
      const who = cur.name;
      const r = it.next();
      if (r.done) {
        it = null;
        stats.done++;
        onReady(cur, r.value);
      }
      {
        const ms = now() - a;
        step = Math.max(step * 0.7, ms);
        if (ms > stats.step) {
          stats.step = ms;
          stats.where = who;
        }
      }
      // Reserve the time of the most recent step so that the last one does not overrun
    } while (now() - t0 + step < limit);
    const used = now() - t0;
    stats.busy += used;
    stats.slices++;
    if (used > stats.longest) stats.longest = used;
    again();
  }
  const again = () => {
    if (typeof requestIdleCallback === 'function') requestIdleCallback(slice, { timeout: 24 });
    else setTimeout(slice, 12);
  };
  again();
  return {
    stats,
    get ready() {
      return stats.done === stats.total;
    },
    add(job) {
      todo.unshift(job);
      stats.total++;
      if (stats.finished) {
        stats.finished = 0;
        again();
      }
    },
    rush(name) {
      const i = todo.findIndex((j) => j.name === name);
      if (i > 0) todo.unshift(...todo.splice(i, 1));
    },
    finishNow() {
      while (stats.done < stats.total) {
        cur = todo.shift();
        it = cur.make();
        let r;
        while (!(r = it.next()).done);
        it = null;
        stats.done++;
        onReady(cur, r.value);
      }
      dead = true;
      stats.finished = now();
    },
    stop() {
      dead = true;
    },
  };
}
