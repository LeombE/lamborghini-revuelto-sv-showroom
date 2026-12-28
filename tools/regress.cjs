// Regression tests: one for each past bug, so that changes elsewhere do not bring it back. The last one makes sure that
// the page is in English everywhere.
//   node tools/regress.cjs [which tests to run, e.g. 1,4] [--root dir]
// Each test opens its own page; without a GPU a full run takes about a minute.
const lib = require('./lib.cjs');
const { chromium } = require('playwright');
const path = require('path');
const arg = process.argv.slice(2);
const at = arg.indexOf('--root');
const root = path.resolve(at >= 0 ? arg.splice(at, 2)[1] : path.join(__dirname, '..'));
const only = arg[0]?.split(',').map(Number);
const settle = "window.__app && window.__app.status !== 'loading'";
let browser;
let srv;
let bad = 0;
const say = (ok, name, got) => {
  if (!ok) bad++;
  console.log(
    `${ok ? 'PASS' : 'FAIL'}  ${name}` +
      (got === undefined ? '' : ': ' + (typeof got === 'string' ? got : JSON.stringify(got))),
  );
};
async function open({ q = 'test', size = [320, 180], manual = true, route, init, wait = true, locale } = {}) {
  const cx = await browser.newContext({ viewport: { width: size[0], height: size[1] }, locale });
  const page = await cx.newPage();
  page.errors = [];
  page.on('pageerror', (e) => page.errors.push(e.message));
  if (init) await page.addInitScript(init);
  if (route) await route(page);
  await page.goto(`${srv.url}?q=${q}${manual ? '&manual=1' : ''}`);
  if (wait) await page.waitForFunction(settle, null, { timeout: 90000 });
  page.done = () => cx.close();
  return page;
}
// Average brightness of the lower half of the picture
const LUM = `window.lum = (y0 = 0.45, h = 0.5) => {
  const cv = __app.ctx.renderer.canvas;
  const k = (window.__k ??= document.createElement('canvas'));
  k.width = cv.width;
  k.height = cv.height;
  const g = k.getContext('2d', { willReadFrequently: true });
  g.drawImage(cv, 0, 0);
  const d = g.getImageData(0, Math.round(k.height * y0), k.width, Math.round(k.height * h)).data;
  let s = 0;
  for (let i = 0; i < d.length; i += 4) s += d[i] * 0.3 + d[i + 1] * 0.59 + d[i + 2] * 0.11;
  return s / (d.length / 4);
}`;

const TESTS = {
  1: [
    'the floor next to the car stays lit after a graphics reset',
    async (name) => {
      const p = await open({ q: 'low' });
      await p.click('#start');
      await p.evaluate(LUM);
      const r = await p.evaluate(async () => {
        __app.view({ pos: [3.4, 1.7, 0.6], at: [1.4, 0, 0.6], fov: 50 });
        __app.step(0.5);
        __app.render();
        __app.render();
        const a = window.lum();
        const e = __app.ctx.renderer.three.getContext().getExtension('WEBGL_lose_context');
        e.loseContext();
        await new Promise((r) => setTimeout(r, 200));
        e.restoreContext();
        await new Promise((r) => setTimeout(r, 900));
        __app.step(0.2);
        __app.render();
        __app.render();
        return [a, window.lum()].map((x) => +x.toFixed(1));
      });
      say(r[0] > 20 && Math.abs(r[0] - r[1]) < 3, name, `floor brightness ${r[0]} -> ${r[1]}`);
      await p.done();
    },
  ],
  2: [
    'the center screen opens with the engine off',
    async (name) => {
      const p = await open();
      await p.click('#start');
      const r = await p.evaluate(() => {
        const c = __app.ctx;
        const said = [];
        c.bus.on('ui:toast', (x) => said.push(x.text ?? x));
        c.state.set('doorL', true);
        __app.step(2.5);
        c.player.teleport(1.55, -0.1, [0.37, 0.6, 0.05]);
        __app.step(0.05);
        c.interact.trigger();
        __app.step(5);
        const mode = c.state.get('mode');
        const eng = c.state.get('engine');
        __app.run('screen_center', { uv: { x: 0.5, y: 0.2 } });
        __app.step(0.5);
        return { mode, eng, menu: !!c.screens.model?.menu, said };
      });
      say(r.mode === 'seated' && r.eng === 'off' && r.menu && !r.said.length, name, r);
      await p.done();
    },
  ],
  3: [
    'closing the menu with Esc asks for a click on the view',
    async (name) => {
      const p = await open({ size: [900, 560] });
      await p.click('#start');
      const r = await p.evaluate(async () => {
        const c = __app.ctx;
        const b = c.bus;
        const wait = (ms) => new Promise((r) => setTimeout(r, ms));
        b.emit('input:active', { locked: true, fallback: false });
        b.emit('input:inactive', {});
        await wait(350);
        const title = document.getElementById('t-menu').textContent;
        b.emit('ui:start', {});
        b.emit('input:active', { locked: false, fallback: true });
        await wait(500);
        const t = document.getElementById('toast');
        const a = t.classList.contains('on') ? t.textContent : '';
        b.emit('input:active', { locked: true, fallback: false });
        return { title, a, after: t.classList.contains('on') };
      });
      say(r.title === 'Menu' && r.a.startsWith('Click the view') && !r.after, name, r);
      await p.done();
    },
  ],
  4: [
    'a missing car file is explained on the start screen, with a reload button',
    async (name) => {
      const p = await open({
        manual: false,
        size: [900, 560],
        route: (p) => p.route('**/assets/cabin.glb*', (r) => r.fulfill({ status: 404, body: '' })),
      });
      const shown = () =>
        p.evaluate(() => ({
          missing: __app.ctx.car.missing,
          shown: !!document.getElementById('short').offsetParent,
          start: !!document.getElementById('start').offsetParent,
        }));
      const a = await shown();
      await p.unroute('**/assets/cabin.glb*');
      await Promise.all([p.waitForEvent('load', { timeout: 20000 }), p.click('#short button')]);
      await p.waitForFunction(settle, null, { timeout: 90000 });
      const b = await shown();
      say(a.shown && a.start && a.missing[0] === 'cabin' && !b.shown && !b.missing.length, name, [a, b]);
      await p.done();
    },
  ],
  5: [
    'a stalled download is aborted and retried, and the showroom still opens',
    async (name) => {
      let n = 0;
      const p = await open({
        manual: false,
        wait: false,
        route: async (p) => {
          await p.route('**/js/core/asset.js', async (r) => {
            const res = await r.fetch();
            const t = await res.text();
            if (!t.includes('STALL = 20000')) throw new Error('STALL in asset.js has changed');
            r.fulfill({ response: res, body: t.replace('STALL = 20000', 'STALL = 1500') });
          });
          await p.route('**/assets/wheels.glb*', () => {
            n++;
          });
        },
      });
      await p.waitForFunction(settle, null, { timeout: 60000 });
      const r = await p.evaluate(() => ({ status: __app.status, missing: __app.ctx.car.missing }));
      say(r.status === 'ready' && n === 2 && r.missing.join() === 'wheels', name, { requests: n, ...r });
      await p.done();
    },
  ],
  6: [
    'holding Ctrl does not crouch (Ctrl+W would close the tab)',
    async (name) => {
      const p = await open();
      await p.click('#start');
      const r = await p.evaluate(() => {
        __app.step(0.5);
        const c = __app.ctx;
        const a = c.camera.position.y;
        c.input.keys.add('ControlLeft');
        __app.step(1);
        const b = c.camera.position.y;
        c.input.keys.delete('ControlLeft');
        c.input.keys.add('KeyC');
        c.bus.emit('input:down', { code: 'KeyC', repeat: false });
        __app.step(1);
        return [a, b, c.camera.position.y].map((x) => +x.toFixed(2));
      });
      say(
        Math.abs(r[0] - r[1]) < 0.03 && r[2] < r[0] - 0.3,
        name,
        `standing ${r[0]}, with Ctrl ${r[1]}, with C ${r[2]}`,
      );
      await p.done();
    },
  ],
  7: [
    'low beams do not flicker when day turns to night',
    async (name) => {
      const p = await open({ q: 'low' });
      await p.click('#start');
      const r = await p.evaluate(() => {
        const c = __app.ctx;
        const sum = () => c.car.lights.rig.reduce((s, x) => s + x.l.intensity, 0);
        c.state.set('headlights', 'low');
        __app.step(4);
        const a = sum();
        let low = 1e9;
        let relit = 0;
        c.bus.on('world:relit', () => relit++);
        c.state.set('mood', 'night');
        for (let i = 0; i < 90; i++) {
          __app.step(1 / 60);
          low = Math.min(low, sum());
        }
        return { before: +a.toFixed(1), lowest: +low.toFixed(1), rebakes: relit };
      });
      say(r.rebakes === 2 && r.before > 0 && r.lowest > r.before * 0.5, name, r);
      await p.done();
    },
  ],
  8: [
    'resolution does not pump when the frame rate is capped at 30',
    async (name) => {
      const { createGovernor } = await import(
        require('url').pathToFileURL(path.join(root, 'js/core/post/governor.js')).href
      );
      let sw = 0;
      let scale = 1;
      let now = 1000;
      const T = { ms: 25 };
      const g = createGovernor({
        timer: T,
        setScale(s) {
          if (s !== scale) sw++;
          scale = s;
        },
        lower() {},
      });
      g.reset('high', { now });
      for (const end = now + 600000; now < end; now += 1000 / 30) {
        T.ms = 25 * (0.25 + 0.75 * scale * scale) * (0.95 + 0.1 * Math.random());
        g.frame(now, 4);
      }
      say(sw <= 45, name, `${sw} changes in ten minutes`);
    },
  ],
  9: [
    'the floor reflection fades while sitting down and getting up',
    async (name) => {
      const p = await open({ q: 'medium' });
      await p.click('#start');
      await p.evaluate(LUM);
      const r = await p.evaluate(() => {
        const c = __app.ctx;
        __app.view({ pos: [0.37, 0.95, 0.05], at: [1.9, 0, 0.9], fov: 70 });
        c.state.set('doorL', true);
        __app.step(3, 1 / 30);
        const list = [];
        for (let i = 0; i < 40; i++) {
          if (i === 4) c.state.set('mode', 'seated');
          __app.step(1 / 60);
          c.renderer.render(1 / 60);
          list.push(window.lum(0, 1));
        }
        let step = 0;
        for (let i = 5; i < 40; i++) step = Math.max(step, Math.abs(list[i] - list[i - 1]));
        return { total: +Math.abs(list[39] - list[3]).toFixed(2), largestStep: +step.toFixed(2) };
      });
      say(r.largestStep < Math.max(0.25, r.total * 0.35), name, r);
      await p.done();
    },
  ],
  10: [
    'every text stays in English in a browser set to Chinese',
    async (name) => {
      // Collect everything that is written into the page or drawn on a canvas, from the first moment on
      const init = () => {
        const texts = (window.texts = new Set());
        const fill = CanvasRenderingContext2D.prototype.fillText;
        CanvasRenderingContext2D.prototype.fillText = function (text, ...rest) {
          texts.add(String(text));
          return fill.call(this, text, ...rest);
        };
        const read = (node) => {
          if (node.nodeType === Node.TEXT_NODE) return void (node.data.trim() && texts.add(node.data.trim()));
          if (node.nodeType !== Node.ELEMENT_NODE || ['SCRIPT', 'STYLE'].includes(node.tagName)) return;
          for (const a of ['aria-label', 'aria-valuetext', 'title', 'alt', 'placeholder'])
            if (node.getAttribute(a)) texts.add(node.getAttribute(a));
          node.childNodes.forEach(read);
        };
        new MutationObserver((list) => {
          for (const m of list) m.type === 'childList' ? m.addedNodes.forEach(read) : read(m.target);
        }).observe(document, { subtree: true, childList: true, characterData: true, attributes: true });
      };
      const p = await open({ locale: 'zh-CN', init });
      await p.click('#start');
      const r = await p.evaluate(() => {
        const { state, screens, interact } = __app.ctx;
        // Let some time pass, then have all three screens draw themselves
        const run = (seconds) => {
          __app.step(seconds, 1 / 20);
          for (const s of ['driver', 'center', 'passenger']) screens.canvas(s);
        };
        const set = (o, seconds) => {
          for (const k in o) state.set(k, o[k]);
          run(seconds);
          // Prompts of everything that can be pointed at
          for (const it of interact.list())
            for (const x of [0.2, 0.8]) {
              const text = typeof it.label === 'function' ? it.label({ uv: { x, y: 0.5 } }) : it.label;
              if (text) window.texts.add(String(text));
            }
        };
        const tap = (id) => {
          const b = screens.buttons().find((b) => b.id === id);
          const mid = (i) => b.pts.reduce((s, q) => s + q[i], 0) / b.pts.length;
          screens.tap('center', mid(0) / 640, 1 - mid(1) / 1024);
          run(0.6);
        };
        set({}, 0.1);
        set({ seat: 'L', mode: 'seated' }, 0.5);
        set({ engine: 'on' }, 6);
        for (const id of ['vehicle', 'drive', 'ambient', 'paint', 'room', 'sound', 'bright']) {
          tap(id);
          tap('nav_home');
        }
        for (const driveMode of ['citta', 'strada', 'sport', 'corsa']) set({ driveMode }, 4.5);
        set({ doorL: true, doorR: true, hazard: true, muted: true, headlights: 'low', mood: 'night' }, 3);
        for (let i = 0; i < 3; i++) {
          screens.tap('passenger', 0.5, 0.5);
          run(1);
        }
        set({ engine: 'off', ambient: false }, 1);
        const other = [...window.texts].filter((t) =>
          /[^\p{Script=Latin}\p{Script=Common}\p{Script=Inherited}]/u.test(t),
        );
        return {
          browser: navigator.language,
          texts: window.texts.size,
          other,
          translate: document.documentElement.translate,
        };
      });
      say(r.browser === 'zh-CN' && r.texts > 200 && !r.other.length && !r.translate, name, r);
      await p.done();
    },
  ],
};
(async () => {
  srv = await lib.serve(root);
  browser = await chromium.launch({
    args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
  });
  const todo = Object.keys(TESTS).filter((k) => !only || only.includes(+k));
  const run = async () => {
    for (let k; (k = todo.shift());) {
      const [name, fn] = TESTS[k];
      try {
        await fn(`${k} ${name}`);
      } catch (e) {
        say(false, `${k} ${name}`, String(e.message).split('\n')[0]);
      }
    }
  };
  await Promise.all([run(), run()]);
  await browser.close();
  srv.close?.();
  console.log(bad ? `\n${bad} failed` : '\nAll passed');
  process.exit(bad ? 1 : 0);
})();
