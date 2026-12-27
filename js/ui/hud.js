// UI entry point: connects the panel (start screen, menu), the prompts shown during play, the settings and the loading
// line drawing to the main loop.
// <body data-ui> holds the page's current stage: load = loading | intro = ready to start | play = walking around | menu
// = menu open | error = failed
import { PAINTS, PLAYER } from '../config.js';
import { createSettings } from './settings.js';
import { createPanel } from './panel.js';
import { createPlayHud } from './play.js';
import { outlinePaths } from './outline.js';

// Spawn point for the line drawing until the showroom module is ready; after that ctx.world.spawn applies
const SPAWN = { x: 4.7, z: 5.9, lookAt: [0, 0.75, 0.2] };
const hasWebGL2 = () => {
  try {
    const gl = document.createElement('canvas').getContext('webgl2');
    gl?.getExtension('WEBGL_lose_context')?.loseContext();
    return !!gl;
  } catch {
    return false;
  }
};

export function createHud(ctx) {
  const $ = (id) => document.getElementById(id);
  const { bus, state } = ctx;
  const page = document.body;
  const ui = () => page.dataset.ui;
  // Touch screen only, no mouse
  const touch = matchMedia('(any-pointer: coarse)').matches && !matchMedia('(any-pointer: fine)').matches;
  page.classList.toggle('touch', touch);
  const settings = createSettings(ctx);
  const panel = createPanel(ctx, settings);
  const play = createPlayHud(ctx, settings);
  page.dataset.mood = state.get('mood');
  state.on('mood', ({ value }) => (page.dataset.mood = value));

  // ---- Loading: the red line and the line drawing both follow the real progress from setProgress
  let progress = 0;
  let drawn = '';
  let loaded = false;
  let slow = 0;
  const drawPlan = () => {
    const s = ctx.world?.spawn ?? SPAWN;
    const zoom = ctx.camera?.zoom ?? 1;
    const key = [s.x, s.z, ...s.lookAt, zoom, innerWidth, innerHeight].join();
    if (key === drawn || ui() !== 'load') return;
    drawn = key;
    const o = outlinePaths(
      { pos: [s.x, PLAYER.height, s.z], at: s.lookAt, fov: PLAYER.fovWalk, zoom },
      innerWidth,
      innerHeight,
    );
    for (const svg of $('plan').children) {
      svg.children[0].setAttribute('d', o.ink);
      svg.children[1].setAttribute('d', o.red);
    }
  };
  addEventListener('resize', drawPlan);
  drawPlan();

  // ---- Errors
  // The main loop writes the failure reason into #loadText; once it shows up there, switch to the error page
  if (!hasWebGL2()) panel.error('nogl');
  new MutationObserver(() => {
    const t = $('loadText').textContent;
    if (t.startsWith('Failed to load')) panel.error('load', window.__app?.error || t);
  }).observe($('loadText'), { childList: true, characterData: true, subtree: true });
  // WebGL context lost: the renderer tries to restore it. Switch to the error page only if it is not back within 3 s;
  // if it recovers later, switch back
  let watched = false;
  let lostTimer = 0;
  const watchContext = () => {
    if (watched || !ctx.renderer) return;
    watched = true;
    const c = ctx.renderer.canvas;
    // No pointer lock on touch screens: use "drag to look around" directly, or the "Menu" button could not be tapped
    if (touch) c.requestPointerLock = null;
    c.addEventListener('webglcontextlost', () => {
      clearTimeout(lostTimer);
      lostTimer = setTimeout(() => {
        if (document.pointerLockElement) document.exitPointerLock();
        panel.error('lost');
      }, 3000);
    });
    c.addEventListener('webglcontextrestored', () => {
      clearTimeout(lostTimer);
      panel.recover(state.get('mode') === 'intro' ? (loaded ? 'intro' : 'load') : null);
    });
  };

  // ---- Pointer lock: locked or fallen back to dragging = walking around; released = menu
  // worked: the lock has succeeded at least once since the page was opened
  let tries = 0;
  let freed = -1e9;
  let retry = 0;
  let worked = false;
  bus.on('input:active', ({ locked, fallback }) => {
    clearTimeout(retry);
    if (locked) {
      tries = 0;
      worked = true;
    }
    if (state.get('mode') !== 'intro') panel.play();
    // Browsers refuse to relock for 1.25 s after Esc: retry automatically after that, without suggesting dragging yet
    const drag = !!fallback && !locked;
    const wait = freed + 1400 - performance.now();
    if (drag && wait > 0 && !ctx.manual && !touch) {
      retry = setTimeout(() => {
        if (ui() === 'play' && !ctx.input.locked) ctx.input.lock();
      }, wait);
      return;
    }
    play.setDragLook(drag, worked);
    page.classList.toggle('drag-look', drag);
  });
  bus.on('input:inactive', () => {
    freed = performance.now();
    clearTimeout(retry);
    if (state.get('mode') !== 'intro') panel.menu();
  });
  bus.on('input:down', ({ code, repeat }) => {
    if (repeat || ui() !== 'play') return;
    if (code === 'KeyH') panel.peek();
    else if (code === 'Escape' && !ctx.input.locked) ctx.input.unlock();
  });
  // When locking fails, clicking the view tries again, up to three times. Clicking the view while the menu is open =
  // resume
  $('app').addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return;
    if (ui() === 'menu') bus.emit('ui:start', {});
    else if (
      ui() === 'play' &&
      !ctx.manual &&
      e.pointerType === 'mouse' &&
      !ctx.input.locked &&
      page.classList.contains('drag-look') &&
      tries++ < 3
    )
      ctx.input.lock();
  });
  $('more').addEventListener('click', () => ctx.input.unlock());

  // ---- When a key changes something that is not visible, say so (not needed while the menu is open)
  const say = (k, text) =>
    state.on(k, ({ value }) => {
      if (ui() === 'play') play.toast(text(value));
    });
  say('paint', (v) => 'Paint: ' + (PAINTS.find((p) => p.id === v)?.name ?? v));
  say('muted', (v) => (v ? 'Muted' : 'Sound on'));
  say('mood', (v) => (v === 'night' ? 'Lighting: night' : 'Lighting: day'));

  return {
    setProgress(p, label) {
      watchContext();
      if (ui() !== 'load') return;
      progress = Math.max(progress, Math.min(1, p));
      page.style.setProperty('--p', progress);
      drawPlan();
      $('loadPct').textContent = Math.round(progress * 100) + '%';
      if (label) $('loadText').textContent = label;
      clearTimeout(slow);
      if (progress < 1)
        slow = setTimeout(() => {
          if (ui() === 'load') $('loadText').textContent = 'Slow connection, still downloading';
        }, 7000);
    },
    ready() {
      loaded = true;
      clearTimeout(slow);
      watchContext();
      $('short').hidden = !ctx.car?.missing?.length;
      settings.apply();
      page.style.setProperty('--p', 1);
      $('loading').hidden = true;
      $('start').hidden = false;
      if (ui() !== 'error') panel.intro();
    },
    hideIntro() {
      panel.play();
    },
    toast: (text) => play.toast(text),
    update(dt) {
      play.update(dt);
    },
  };
}
