// What is on screen during play: the crosshair, the prompt for whatever is being pointed at, the key bar at the bottom,
// and toasts.
import { barKeys, caps } from './keys.js';
// The prompt already says "hold the left button and drag", so strip the same opening from the label
const DRAG = /^Drag to /;

export function createPlayHud(ctx, settings) {
  const { bus, state } = ctx;
  const $ = (id) => document.getElementById(id);
  const play = $('play');
  const bar = $('bar');
  const toastEl = $('toast');
  const lead = play.querySelector('.lead');
  let dragLook = false;
  let left = 0;
  let dimTo = 'dim';
  let hover = null;
  let plate = 0;
  let toastTimer = 0;
  let hitTimer = 0;

  // ---- Crosshair and prompt
  bus.on('interact:hover', (h) => {
    hover = h;
    document.body.classList.toggle('aimed', !!h);
    play.classList.toggle('hot', !!h);
    play.classList.toggle('pull', !!h?.drag);
    play.classList.remove('read');
    if (!h) return;
    const glass = !!h.id?.startsWith('screen');
    play.classList.toggle('far', glass);
    lead.setAttribute('d', glass ? 'M8.400 6.300 112 84' : 'M8.400 6.300 48 36');
    // The steering wheel and screens are often dead center: once read, the prompt hides and only the crosshair stays,
    // for a clear view
    plate = h.drag || glass ? 3.5 : 0;
    $('promptKey').innerHTML = caps(h.drag ? 'left' : 'E');
    $('promptHow').textContent = h.drag ? 'Drag to' : '';
    $('promptText').textContent = h.drag ? h.label.replace(DRAG, '') : h.label;
  });
  const hit = () => {
    if (!hover) return;
    play.classList.add('hit');
    clearTimeout(hitTimer);
    hitTimer = setTimeout(() => play.classList.remove('hit'), 110);
  };
  bus.on('input:press', hit);
  bus.on('input:down', ({ code, repeat }) => {
    if (code === 'KeyE' && !repeat) hit();
  });

  // ---- Key bar
  // The first three times each state appears it shows in full for 9 s and then dims; after that it appears only dimmed,
  // for 6 s, and hides
  const drawBar = () => {
    bar.innerHTML = barKeys(state, dragLook)
      .map(([k, t]) => `<span>${caps(k)}<em>${t}</em></span>`)
      .join('');
  };
  const wakeBar = (always, m = state.get('mode')) => {
    drawBar();
    if (!bar.childElementCount) {
      left = 0;
      bar.className = '';
      return;
    }
    const n = settings.values.seen[m] ?? 0;
    const fresh = always || n < 3;
    if (!always) {
      settings.values.seen[m] = n + 1;
      settings.save();
    }
    bar.className = fresh ? 'on' : 'on dim';
    left = fresh ? 9 : 6;
    dimTo = fresh ? 'dim' : 'off';
  };
  const setMode = (m) => {
    const c = document.body.classList;
    c.toggle('moving', m === 'entering' || m === 'exiting' || m === 'switching');
    c.toggle('orbit', m === 'orbit');
    if (m === 'walk' || m === 'seated' || m === 'orbit') wakeBar();
  };
  state.on('mode', ({ value }) => setMode(value));
  setMode(state.get('mode'));

  // The Space throttle hint only exists once the engine is running, so light the bar up again
  state.on('engine', ({ value }) => {
    if (value === 'on' && state.get('mode') === 'seated') wakeBar(false, 'engine');
    else drawBar();
  });

  // ---- Toasts
  const toast = (text, sec) => {
    if (!text) return;
    toastEl.textContent = text;
    toastEl.classList.add('on');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove('on'), (sec ?? 1.6 + text.length * 0.045) * 1000);
  };
  bus.on('ui:toast', (d) => toast(typeof d === 'string' ? d : d?.text));

  // Wait until any other toast (e.g. "the GPU is not being used") has finished
  const later = (text, sec, still) => {
    if (!still()) return;
    if (toastEl.classList.contains('on')) setTimeout(later, 300, text, sec, still);
    else toast(text, sec);
  };

  return {
    toast,
    // When the pointer cannot be locked, switch to hold-and-drag: say so once, and list it in the key bar too
    // once: the lock has worked before, and this time the browser only wants a click first (this is what happens after
    // closing the menu with Esc)
    setDragLook(on, once = false) {
      if (on === dragLook) return;
      dragLook = on;
      if (state.get('mode') !== 'intro') wakeBar(true);
      const text = document.body.classList.contains('touch')
        ? 'Drag to look around'
        : once
          ? 'Click the view to look around with the mouse again'
          : 'Hold the left mouse button and drag to look around';
      if (on) later(text, once ? 6 : 4, () => dragLook && document.body.dataset.ui === 'play');
      else if (toastEl.textContent.startsWith('Click the view')) toastEl.classList.remove('on');
    },
    update(dt) {
      if (plate > 0 && (plate -= dt) <= 0) play.classList.add('read');
      if (left > 0 && (left -= dt) <= 0) bar.className = dimTo === 'dim' ? 'on dim' : '';
    },
  };
}
