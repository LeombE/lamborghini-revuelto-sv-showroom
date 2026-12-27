// Adaptive performance: watches the real frame interval, lowers the render resolution in small steps when frames are
// slow, and raises it again in small steps once they are stable; if it is still slow at the lowest resolution, it steps
// down one quality level.
// To prevent oscillation: stepping down takes two slow measurement windows in a row; stepping up takes 5 s of stable
// frames plus an estimate that the higher step will still meet the frame budget; after a failed step up, the next wait
// is twice as long.
// Milliseconds; 20.5 ≈ 49 fps, 17.9 ≈ 56 fps
const STEPS = [1, 0.93, 0.87, 0.81, 0.75, 0.7, 0.65];
const WINDOW = 700;
const SLOW = 20.5;
const FINE = 17.9;
const LOWER = { high: 'medium', medium: 'low' };
// Drop the slowest 10% (occasional hitches), then average; a median would miss a "one fast frame, one slow frame"
// pattern
const typical = (a) => {
  const s = a.slice().sort((x, y) => x - y);
  const n = Math.max(1, Math.floor(s.length * 0.9));
  let t = 0;
  for (let k = 0; k < n; k++) t += s[k];
  return t / n;
};

export function createGovernor({ setScale, lower, timer }) {
  let i = 0;
  let frames = [];
  let from = 0;
  let last = 0;
  let wait = 0;
  let slow = 0;
  let good = 0;
  let hold = 5000;
  let upAt = -1e9;
  let before = 0;
  let tried = 0;
  let blocked = 0;
  let name = 'high';
  let auto = true;
  const go = (n, now) => {
    i = n;
    slow = good = 0;
    frames = [];
    from = now;
    wait = now + 500;
    setScale(STEPS[i]);
  };
  const g = {
    get scale() {
      return STEPS[i];
    },
    get steps() {
      return STEPS;
    },
    stats: { ms: 0, gpu: 0 },
    // Restart the timing after a quality change; start = step to begin at; chosen = the user picked this level, so it
    // is never lowered automatically from then on
    reset(quality, { now = performance.now(), start = 0, grace = 3500, chosen = false } = {}) {
      name = quality;
      if (chosen) auto = false;
      hold = 5000;
      upAt = -1e9;
      before = tried = blocked = 0;
      last = 0;
      go(start, now);
      wait = now + grace;
    },
    // Page in the background or window minimized
    pause() {
      last = 0;
      frames = [];
    },
    frame(now, cpu = 0) {
      // Big frame gaps (tab switch, loading, debugger breakpoint) do not count as slow
      const d = last ? now - last : 0;
      last = now;
      if (d <= 0) return;
      if (d > 250) {
        frames = [];
        from = now;
        slow = 0;
        wait = Math.max(wait, now + 800);
        return;
      }
      if (now < wait) {
        from = now;
        frames.length = 0;
        return;
      }
      frames.push(d);
      if (now - from < WINDOW || frames.length < 8) return;
      const ms = typical(frames);
      const gpu = timer?.ms ?? 0;
      frames = [];
      from = now;
      g.stats.ms = ms;
      g.stats.gpu = gpu;
      if (ms > SLOW) {
        good = 0;
        if (++slow < 2) return;
        slow = 0;
        // Slow right after stepping up: go back down and try less often from now on
        if (now - upAt < 6000) {
          hold = Math.min(hold * 2, 120000);
          upAt = -1e9;
        }
        // The bottleneck is not the pixels: a lower resolution would not help, only blur the image
        const cpuBound = now < blocked || (!!gpu && gpu < ms * 0.55 && gpu < 13);
        if (!cpuBound && i < STEPS.length - 1) {
          // Two steps down and no faster: it is a 30 fps power-saving mode or a slow CPU, so restore the sharpness
          if (tried >= 2 && ms > before * 0.95) {
            blocked = now + 45000;
            tried = 0;
            go(0, now);
            return;
          }
          if (!tried) before = ms;
          tried++;
          go(Math.min(STEPS.length - 1, i + (ms > 30 ? 2 : 1)), now);
          return;
        }
        // The GPU is actually mostly idle, so give the sharpness back
        if (cpuBound && gpu && i && gpu / STEPS[i] ** 2 < 13) {
          go(0, now);
          return;
        }
        if (auto && LOWER[name] && (i === STEPS.length - 1 || cpu > 11 || ms > 38)) lower(LOWER[name]);
      } else {
        slow = 0;
        tried = 0;
        if (ms > FINE || !i) {
          good = 0;
          return;
        }
        if (!good) good = now;
        if (now - good < hold) return;
        const k = (STEPS[i - 1] / STEPS[i]) ** 2;
        if (gpu && gpu * k > Math.min(ms, 16.7) * 0.8) {
          good = now;
          return;
        }
        upAt = now;
        go(i - 1, now);
      }
    },
  };
  return g;
}

// Actual GPU time (usually supported in desktop Chrome). Measured every 6 frames; the result arrives a few frames
// later, so it never blocks.
export function createGpuTimer(gl) {
  const g = gl.getContext();
  const ext = g.getExtension('EXT_disjoint_timer_query_webgl2');
  if (!ext) return null;
  let n = 0;
  let open = false;
  let wait = null;
  let hist = [];
  return {
    ms: 0,
    begin() {
      if (wait) {
        if (g.getQueryParameter(wait, g.QUERY_RESULT_AVAILABLE)) {
          if (!g.getParameter(ext.GPU_DISJOINT_EXT)) {
            hist.push(g.getQueryParameter(wait, g.QUERY_RESULT) / 1e6);
            if (hist.length > 7) hist.shift();
            this.ms = typical(hist);
          }
          g.deleteQuery(wait);
          wait = null;
        }
        return;
      }
      if (++n % 6) return;
      wait = g.createQuery();
      g.beginQuery(ext.TIME_ELAPSED_EXT, wait);
      open = true;
    },
    end() {
      if (open) {
        g.endQuery(ext.TIME_ELAPSED_EXT);
        open = false;
      }
    },
    reset() {
      hist = [];
      this.ms = 0;
    },
    lost() {
      wait = null;
      open = false;
      this.reset();
    },
  };
}
