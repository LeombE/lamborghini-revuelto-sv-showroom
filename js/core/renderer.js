// Renderer: creates the canvas and handles quality levels, adaptive performance, exposure, environment reflection
// baking and recovery from a lost GPU context.
// Post-processing lives in post/: pipeline, ao (ambient occlusion), bloom, emitters (finds light sources), tonemap
// (tone mapping), adapt (eye adaptation), governor (adaptive performance), envbake (environment bake).
import * as THREE from 'three';
import { QUALITY } from '../config.js';
import { TONEMAPPING } from './post/tonemap.js';
import { createPipeline } from './post/pipeline.js';
import { createAdapt } from './post/adapt.js';
import { createGovernor, createGpuTimer } from './post/governor.js';
import { createEnvBake } from './post/envbake.js';

// Maximum number of pixels rendered per level: 4K, 2560×1600, a bit more than 1080p
const MAX_PIXELS = { high: 8.4e6, medium: 4.2e6, low: 2.4e6 };
const HELP =
  'Use a current version of Chrome or Edge, turn on graphics acceleration in the System section of the browser ' +
  'settings, then restart the browser.';

function createContext(canvas, attrs) {
  let why = '';
  const fail = (e) => (why = e.statusMessage || '');
  canvas.addEventListener('webglcontextcreationerror', fail);
  const c = canvas.getContext('webgl2', attrs);
  canvas.removeEventListener('webglcontextcreationerror', fail);
  if (!c)
    throw new Error(`This browser cannot open the 3D view (WebGL 2 is required). ${HELP}${why ? ` (${why})` : ''}`);
  return c;
}
// Checks whether half-float textures can be rendered to. If not, there is no HDR and rendering falls back to drawing
// straight to the screen.
function canRenderHalfFloat(g) {
  if (!g.getExtension('EXT_color_buffer_float') && !g.getExtension('EXT_color_buffer_half_float')) return false;
  const t = g.createTexture();
  const f = g.createFramebuffer();
  g.bindTexture(g.TEXTURE_2D, t);
  g.texImage2D(g.TEXTURE_2D, 0, g.RGBA16F, 4, 4, 0, g.RGBA, g.HALF_FLOAT, null);
  g.bindFramebuffer(g.FRAMEBUFFER, f);
  g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, t, 0);
  const ok = g.checkFramebufferStatus(g.FRAMEBUFFER) === g.FRAMEBUFFER_COMPLETE;
  g.bindFramebuffer(g.FRAMEBUFFER, null);
  g.bindTexture(g.TEXTURE_2D, null);
  g.deleteFramebuffer(f);
  g.deleteTexture(t);
  return ok;
}

export function createRenderer(ctx, parent) {
  const canvas = document.createElement('canvas');
  const attrs = {
    alpha: true,
    depth: true,
    stencil: false,
    antialias: false,
    premultipliedAlpha: true,
    preserveDrawingBuffer: ctx.manual,
    powerPreference: 'high-performance',
  };
  const context = createContext(canvas, attrs);
  const hdr = canRenderHalfFloat(context);
  const info = context.getExtension('WEBGL_debug_renderer_info');
  const gpuName = String(context.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : context.RENDERER));
  const software = /swiftshader|llvmpipe|softpipe|basic render|software/i.test(gpuName);
  const gl = new THREE.WebGLRenderer({ canvas, context, ...attrs });
  canvas.style.display = 'block';
  parent.prepend(canvas);
  // A frame contains many small renders, so render() resets the counters itself
  gl.shadowMap.enabled = true;
  gl.shadowMap.type = THREE.PCFShadowMap;
  gl.toneMapping = TONEMAPPING;
  gl.info.autoReset = false;

  let q = QUALITY.high;
  let name = 'high';
  let pipe = null;
  let scale = 1;
  let dirty = false;
  let warm = false;
  let lost = false;
  let byGovernor = false;
  let ratioWatch = null;
  const adapt = createAdapt(ctx);
  const bake = hdr ? createEnvBake(ctx, gl, { software }) : null;
  const timer = ctx.manual ? null : createGpuTimer(gl);
  const toast = (text) => ctx.bus.emit('ui:toast', { text });
  // Without environment reflections, add a sky light so the scene is not pitch black
  if (!hdr) {
    const fill = new THREE.HemisphereLight(0xf4f6ff, 0x55504a, 1.1);
    fill.name = 'fallback_fill';
    ctx.scene.add(fill);
  }
  const governor = ctx.manual
    ? null
    : createGovernor({
        timer,
        setScale(s) {
          scale = s;
          dirty = true;
        },
        lower(to) {
          byGovernor = true;
          ctx.state.set('quality', to);
          byGovernor = false;
          toast(`Running slow, so quality is now ${QUALITY[to].label}`);
        },
      });

  const api = {
    three: gl,
    canvas,
    get quality() {
      return q;
    },
    get qualityName() {
      return name;
    },
    // Read-only: current total exposure = eye adaptation × brightness slider
    get exposure() {
      return adapt.exposure;
    },
    // Brightness slider, 0.5–2, default 1
    get exposureBias() {
      return adapt.bias;
    },
    setExposureBias(v) {
      adapt.bias = v;
    },
    get renderScale() {
      return scale;
    },
    get stats() {
      return {
        ...(governor?.stats ?? { ms: 0, gpu: 0 }),
        scale,
        quality: name,
        gpuName,
        software,
        hdr,
        bake: bake?.last ?? null,
      };
    },
    // True while environment reflections are being baked; camera-dependent effects such as the floor reflection can
    // check it and skip their work
    baking: false,
    get pipeline() {
      return pipe;
    },
    adapt,
    setQuality(next) {
      const first = !pipe && !warm;
      name = QUALITY[next] ? next : 'high';
      q = QUALITY[name];
      pipe?.dispose();
      pipe = null;
      if (name !== 'test' && hdr) pipe = createPipeline(ctx, gl, q);
      warm = ctx.manual || !pipe;
      governor?.reset(name, { start: byGovernor ? 1 : 0, chosen: !byGovernor && (!first || !!ctx.settings?.picked) });
      timer?.reset();
      if (!governor) scale = 1;
      api.resize();
      ctx.bus.emit('quality:applied', { name, q });
    },
    resize() {
      dirty = false;
      const w = Math.max(1, innerWidth);
      const h = Math.max(1, innerHeight);
      const cam = ctx.camera;
      const aspect = w / h;
      // Ultrawide screens: beyond 2:1 the horizontal field of view widens only partly, otherwise both sides stretch and
      // distort; narrow portrait windows get a slightly wider view instead. Done with zoom, so the fov managed by the
      // camera module stays untouched.
      cam.aspect = aspect;
      cam.zoom =
        aspect > 2 ? aspect / (2 + (aspect - 2) * 0.45) : aspect < 1.1 ? Math.max(0.6, (aspect / 1.1) ** 0.7) : 1;
      cam.updateProjectionMatrix();
      let ratio = Math.min(devicePixelRatio || 1, q.dpr);
      ratio *= Math.min(1, Math.sqrt((MAX_PIXELS[name] ?? 4e6) / (w * h * ratio * ratio)));
      gl.setPixelRatio(ratio);
      gl.setSize(w, h);
      pipe?.setSize(canvas.width, canvas.height, scale);
      watchRatio();
    },
    render(dt = 0) {
      if (lost) return;
      const t0 = performance.now();
      if (dirty) api.resize();
      adapt.update(dt, ctx.manual);
      gl.toneMappingExposure = adapt.exposure;
      gl.info.reset();
      // Compile all materials before entering the showroom, so looking around does not stutter
      if (!warm) {
        warm = true;
        pipe.compile();
      }
      timer?.begin();
      if (pipe) pipe.render(Number.isFinite(dt) ? Math.min(Math.max(dt, 0), 0.1) : 0, ctx.manual, adapt.inside);
      else {
        gl.setRenderTarget(null);
        gl.render(ctx.scene, ctx.camera);
      }
      timer?.end();
      governor?.frame(t0, performance.now() - t0);
    },
    // Capture the surroundings and turn them into a reflection map: at = where to capture from, hide = objects to leave
    // out (e.g. the car itself). Repeated calls for the same position update the same texture, so there is no need to
    // dispose of it yourself.
    bakeEnvironment(opt) {
      if (!bake || lost) return null;
      api.baking = true;
      try {
        return bake(opt, name);
      } finally {
        api.baking = false;
        timer?.reset();
        governor?.pause();
      }
    },
  };

  // ---- Window, pixel ratio, background tab ----
  // Moved to another screen, or browser zoom changed
  function watchRatio() {
    ratioWatch?.removeEventListener('change', onRatio);
    ratioWatch = matchMedia(`(resolution: ${devicePixelRatio}dppx)`);
    ratioWatch.addEventListener('change', onRatio);
  }
  function onRatio() {
    dirty = true;
  }
  // The actual resize waits for the next frame: at most once per frame while the window is dragged
  addEventListener('resize', () => {
    dirty = true;
  });
  document.addEventListener('visibilitychange', () => {
    governor?.pause();
    timer?.reset();
  });

  // ---- GPU context loss ----
  // Causes: driver update, sleep, out of video memory. three.js rebuilds textures and models by itself, but the
  // reflections were captured, so they must be baked again.
  let giveUp = 0;
  canvas.addEventListener('webglcontextlost', (e) => {
    e.preventDefault();
    lost = true;
    toast('The graphics card was reset, restoring the picture...');
    clearTimeout(giveUp);
    giveUp = setTimeout(() => lost && toast('The picture could not be restored. Please reload the page.'), 8000);
  });
  canvas.addEventListener('webglcontextrestored', () => {
    lost = false;
    clearTimeout(giveUp);
    timer?.lost();
    gl.shadowMap.needsUpdate = true;
    ctx.scene.traverse((o) => {
      if (o.shadow) o.shadow.needsUpdate = true;
    });
    const n = name;
    pipe?.dispose();
    pipe = null;
    if (n !== 'test' && hdr) pipe = createPipeline(ctx, gl, q);
    api.resize();
    governor?.reset(n);
    ctx.bus.emit('renderer:restored', {});
    ctx.bus.emit('world:relit', {});
  });
  if (!ctx.manual)
    ctx.bus.on('ui:start', () => {
      if (software) toast('No graphics acceleration, so this will be slow. Turn it on in the browser settings.');
      else if (!hdr) toast('This graphics card cannot render in HDR, using simpler effects');
    });
  return api;
}
