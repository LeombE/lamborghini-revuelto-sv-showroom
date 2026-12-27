// Saves and restores the settings, using the browser's localStorage. Where saving is not allowed (private browsing,
// embedded pages) they only last for this visit.
import { PAINTS } from '../config.js';
const KEY = 'revuelto-sv.settings';
const num = (a, b) => (v) => typeof v === 'number' && v >= a && v <= b;
const STATE = {
  quality: (v) => ['high', 'medium', 'low'].includes(v),
  mood: (v) => v === 'day' || v === 'night',
  paint: (v) => PAINTS.some((p) => p.id === v),
  volume: num(0, 1),
  muted: (v) => typeof v === 'boolean',
};
const OWN = { exposure: [1, num(0.5, 2)], sensitivity: [1, num(0.25, 4)] };

export function createSettings(ctx) {
  let saved = {};
  try {
    saved = JSON.parse(localStorage.getItem(KEY)) ?? {};
  } catch {
    /* Unreadable: use the defaults */
  }
  // Not restored when the URL sets the quality level (automated tests)
  const skip = (k) => k === 'quality' && ctx.params.has('q');
  // The user picked the quality level themselves, so the renderer does not step it down automatically
  const values = (ctx.settings ??= {});
  Object.defineProperty(values, 'picked', { value: STATE.quality(saved.quality) && !skip('quality') });
  values.seen = { ...saved.seen }; // seen: how many times each key bar has been shown
  for (const [k, [def, ok]] of Object.entries(OWN)) values[k] = ok(saved[k]) ? saved[k] : def;
  for (const [k, ok] of Object.entries(STATE)) if (ok(saved[k]) && !skip(k)) ctx.state.set(k, saved[k]);

  let timer = 0;
  const write = () => {
    timer = 0;
    const out = { ...saved, ...values };
    for (const k of Object.keys(STATE)) if (k !== 'quality') out[k] = ctx.state.get(k);
    try {
      localStorage.setItem(KEY, JSON.stringify(out));
    } catch {
      /* Ignore it if saving fails */
    }
  };
  const save = () => {
    if (!timer) timer = setTimeout(write, 250);
  };
  for (const k of Object.keys(STATE)) if (k !== 'quality') ctx.state.on(k, save);
  addEventListener('pagehide', () => {
    if (timer) {
      clearTimeout(timer);
      write();
    }
  });

  // Brightness goes to the renderer, sensitivity to the camera module (1 = default). Both are created after the UI, so
  // apply the values once more when loading is done
  const apply = () => {
    ctx.renderer?.setExposureBias?.(values.exposure);
    if (ctx.player) ctx.player.sensitivity = values.sensitivity;
  };
  // Only a quality level the user picks in the menu is saved; an automatic step down by a struggling renderer does not
  // count, so the next visit still starts from the user's choice. Changing the level stalls for a moment, so let the
  // button light up first
  const pickQuality = (q) => {
    saved.quality = q;
    save();
    requestAnimationFrame(() => setTimeout(() => ctx.state.set('quality', q)));
  };
  return {
    values,
    save,
    apply,
    pickQuality,
    set(k, v) {
      values[k] = v;
      apply();
      save();
    },
  };
}
