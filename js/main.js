// Entry point: sets up the modules in order, then updates them once per frame. Read this file to see how the whole
// project runs.
import * as THREE from 'three';
import { INITIAL_STATE, PAINTS } from './config.js';
import { createBus } from './core/bus.js';
import { createState } from './core/state.js';
import { createColliders } from './core/colliders.js';
import { createInput } from './core/input.js';
import { createInteract } from './core/interact.js';
import { createRenderer } from './core/renderer.js';
import { VIEWS } from './core/views.js';
import { createShowroom } from './world/showroom.js';
import { createMaterials } from './car/materials.js';
import { createCar } from './car/car.js';
import { createControls } from './car/controls.js';
import { createScreens } from './car/screens.js';
import { loadFonts } from './car/screens/kit.js';
import { createPlayer } from './player/player.js';
import { createAudio } from './audio/audio.js';
import { createHud } from './ui/hud.js';

const params = new URLSearchParams(location.search);
const ctx = { params, manual: params.has('manual'), freezeCamera: false };
let t = 0;
let drag = null;
let tap = null;

// Everything that moves is driven from here, so tests can fast-forward time by hand
function tick(dt) {
  t += dt;
  ctx.materials.update(dt);
  const [dx, dy] = ctx.input.consumeLook();
  if (tap) tap.far += Math.hypot(dx, dy);
  if (drag) drag.move?.(dx, dy);
  else if (dx || dy) ctx.player.look(dx, dy);
  ctx.player.update(dt, t);
  ctx.car.update(dt, t);
  ctx.interact.update(dt, t);
  ctx.controls.update(dt, t);
  ctx.screens.update(dt, t);
  ctx.world.update(dt, t);
  ctx.audio.update(dt, t);
  ctx.hud.update(dt, t);
}

async function boot() {
  ctx.bus = createBus();
  ctx.state = createState(ctx.bus, { ...INITIAL_STATE, quality: params.get('q') ?? INITIAL_STATE.quality });
  ctx.scene = new THREE.Scene();
  ctx.camera = new THREE.PerspectiveCamera(60, innerWidth / innerHeight, 0.02, 120);
  ctx.scene.add(ctx.camera);
  ctx.hud = createHud(ctx);
  ctx.hud.setProgress(0.03, 'Starting the renderer');
  ctx.renderer = createRenderer(ctx, document.getElementById('app'));
  ctx.renderer.setQuality(ctx.state.get('quality'));
  ctx.state.on('quality', ({ value }) => ctx.renderer.setQuality(value));
  ctx.input = createInput(ctx, ctx.renderer.canvas);
  ctx.colliders = createColliders();
  ctx.interact = createInteract(ctx);
  ctx.hud.setProgress(0.08, 'Building the showroom');
  ctx.world = await createShowroom(ctx);
  ctx.materials = createMaterials(ctx);
  ctx.car = await createCar(ctx, (p) => ctx.hud.setProgress(0.1 + p * 0.75, 'Loading the car'));
  await loadFonts();
  ctx.screens = createScreens(ctx);
  ctx.controls = createControls(ctx);
  ctx.player = createPlayer(ctx);
  ctx.audio = createAudio(ctx);
  ctx.hud.setProgress(0.92, 'Computing reflections');
  const rebake = () => {
    ctx.scene.updateMatrixWorld(true);
    ctx.scene.environment = ctx.renderer.bakeEnvironment({ hide: [ctx.car.root] });
    ctx.materials.setCabinEnvironment(ctx.renderer.bakeEnvironment({ at: [0, 0.86, 0.12] }));
  };
  // Recapture reflections after a relight. The car's lights are off meanwhile; restore them at once to avoid a flicker
  rebake();
  ctx.bus.on('world:relit', () => {
    rebake();
    ctx.car.lights.update(0, t);
  });
  ctx.player.teleport(ctx.world.spawn.x, ctx.world.spawn.z, ctx.world.spawn.lookAt);

  const { bus, state, player, interact } = ctx;
  const begin = () => {
    if (state.get('mode') === 'intro') state.set('mode', 'walk');
    ctx.audio.unlock();
    ctx.hud.hideIntro();
  };
  bus.on('ui:start', async () => {
    begin();
    if (!ctx.manual) await ctx.input.lock();
  });
  // With the pointer locked, a press triggers right away. Without the lock, a press may be the start of a drag to look
  // around: it only counts as a click if the pointer has barely moved by the time the button is released
  bus.on('input:press', () => {
    const free = !!ctx.input.cursor;
    if (free) interact.update(0);
    const it = interact.current;
    if (it?.drag) {
      drag = it.drag;
      drag.start?.();
    } else if (it && free) tap = { it, far: 0 };
    else if (it) interact.trigger();
  });
  // Include the movement from the last frame before release
  const settle = () => {
    const [dx, dy] = ctx.input.consumeLook();
    if (tap) tap.far += Math.hypot(dx, dy);
    if (drag) drag.move?.(dx, dy);
    else if (dx || dy) ctx.player.look(dx, dy);
  };
  bus.on('input:release', ({ cancel }) => {
    settle();
    drag?.end?.();
    drag = null;
    if (tap && !cancel && ctx.input.cursor && tap.far < 6 && interact.current === tap.it && interact.usable(tap.it.id))
      interact.trigger();
    tap = null;
  });
  bus.on('input:down', ({ code, repeat }) => {
    // Menu open: the player and car do not respond, but paint, light and mute keys still work so the effect can be seen
    if (repeat || state.get('mode') === 'intro') return;
    const on = ctx.input.active || ctx.manual;
    if (!on && /^Key[EFCV]$/.test(code)) return;
    // The prompt freezes while dragging to look around; aim again first, or a door could be opened after walking away
    // from it
    if (code === 'KeyE') {
      if (ctx.input.looking) interact.update(0);
      interact.trigger();
    } else if (code === 'KeyF') player.exit();
    else if (code === 'KeyC' && state.get('mode') === 'seated') player.switchSeat();
    else if (code === 'KeyV') player.toggleOrbit();
    else if (code === 'KeyL') state.set('headlights', state.get('headlights') === 'low' ? 'drl' : 'low');
    else if (code === 'KeyM') state.toggle('muted');
    else if (code === 'KeyN') state.set('mood', state.get('mood') === 'day' ? 'night' : 'day');
    else if (/^Digit[1-9]$/.test(code)) {
      const p = PAINTS[+code[5] - 1];
      if (p) state.set('paint', p.id);
    }
  });
  tick(1 / 60);
  ctx.renderer.render(0);
  ctx.hud.setProgress(1, '');
  ctx.hud.ready();
  if (!ctx.manual) {
    let last = performance.now();
    ctx.renderer.three.setAnimationLoop((now) => {
      const dt = Math.min(0.05, Math.max(0, (now - last) / 1000));
      last = now;
      tick(dt);
      ctx.renderer.render(dt);
    });
  }

  // Test interface: scripts in tools/ use it to fast-forward time, switch viewpoints and trigger actions
  Object.assign(window.__app, {
    status: 'ready',
    begin,
    step(sec = 1 / 60, dt = 1 / 60) {
      for (let i = 0, n = Math.max(1, Math.round(sec / dt)); i < n; i++) tick(dt);
    },
    render() {
      ctx.renderer.render(1 / 60);
      return ctx.renderer.canvas.toDataURL('image/png');
    },
    view(name) {
      const v = typeof name === 'string' ? VIEWS[name] : name;
      if (!v) {
        ctx.freezeCamera = false;
        return false;
      }
      ctx.freezeCamera = true;
      const c = ctx.camera;
      c.position.set(...v.pos);
      c.up.set(0, 1, 0);
      c.lookAt(...v.at);
      c.fov = v.fov;
      c.updateProjectionMatrix();
      return true;
    },
    run: (id, extra) => interact.run(id, extra),
  });
}
window.__app = { ctx, status: 'loading' };
boot().catch((e) => {
  console.error(e);
  window.__app.status = 'error';
  window.__app.error = String(e?.stack ?? e);
  document.getElementById('loadText').textContent = 'Failed to load: ' + (e?.message ?? e);
});
