// Captures a whole visit as a series of pictures, interface included:
//   node tools/film.cjs [--root dir] [--q high] [--size 1280x720] [--out .work/film] [--only 03,07]
const fs = require('fs');
const path = require('path');
const { open, args } = require('./lib.cjs');
(async () => {
  const a = args();
  const out = path.resolve(a.out ?? '.work/film');
  fs.mkdirSync(out, { recursive: true });
  const only = a.only?.split(',');
  const { page, errors, close } = await open({
    root: a.root,
    size: (a.size ?? '1280x720').split('x').map(Number),
    q: a.q ?? 'high',
  });
  let n = 0;
  const step = (s) => page.evaluate((s) => __app.step(s), s);
  const run = (id) => page.evaluate((id) => __app.run(id), id);
  const tap = async (k) => {
    await page.keyboard.press(k);
    await step(0.05);
  };
  const stand = (x, z, at) =>
    page.evaluate(
      ([x, z, at]) => {
        __app.ctx.player.teleport(x, z, at);
        __app.step(1 / 60);
      },
      [x, z, at],
    );
  // Turns the head the way real mouse movement does, so the neck limit applies while seated
  const look = (at) =>
    page.evaluate((at) => {
      const p = __app.ctx.player;
      const c = __app.ctx.camera;
      const R = Math.PI / 180;
      const wrap = (v) => Math.atan2(Math.sin(v), Math.cos(v));
      for (let i = 0; i < 8; i++) {
        const k = 0.0021 * p.sensitivity * (Math.tan((c.fov * R) / 2) / Math.tan(30 * R));
        const { x, y, z } = c.position;
        p.look(
          -wrap(Math.atan2(x - at[0], z - at[2]) - p.yaw) / k,
          -(Math.atan2(at[1] - y, Math.hypot(at[0] - x, at[2] - z)) - p.pitch) / k,
        );
        __app.step(0.1);
      }
    }, at);
  // Save the 3D view as an image and put it under the UI before the screenshot: a direct capture times out without a
  // GPU
  const shot = async (name) => {
    const k = String(++n).padStart(2, '0');
    if (only && !only.includes(k)) return;
    await page.evaluate(async () => {
      __app.ctx.renderer.render(1 / 60);
      const u = __app.render();
      const c = __app.ctx.renderer.canvas;
      let im = document.getElementById('film');
      if (!im) {
        im = new Image();
        im.id = 'film';
        im.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none';
        c.after(im);
        c.style.visibility = 'hidden';
      }
      im.src = u;
      await im.decode();
    });
    const f = path.join(out, `${k}_${name}.png`);
    await page.screenshot({ path: f });
    console.log(f);
  };
  await shot('start screen');
  await page.click('#start');
  await step(1.2);
  await shot('entering the showroom');
  await stand(1.75, 0.1, [0.95, 0.6, 0.25]);
  await step(0.3);
  await shot('at the door');
  await tap('KeyE');
  await step(0.8);
  await shot('door half open');
  await step(1.6);
  await shot('door open');
  await stand(1.55, -0.1, [0.37, 0.6, 0.05]);
  await step(0.3);
  await shot('about to get in');
  await tap('KeyE');
  await step(1.0);
  await shot('getting in');
  await step(3.2);
  await shot('seated');
  await look([0.0, 0.52, 0.42]);
  await shot('start button');
  await run('cover_start');
  await step(0.8);
  await run('btn_start');
  await step(4);
  await look([0.37, 0.8, 0.75]);
  await shot('engine running, driver display');
  await look([0.0, 0.66, 0.62]);
  await shot('center touchscreen');
  await tap('KeyC');
  await step(3);
  await look([0.37, 0.66, 0.1]);
  await shot('passenger seat, looking across');
  await look([-0.4, 0.76, 0.8]);
  await shot('passenger display');
  await tap('KeyC');
  await step(3);
  await tap('KeyF');
  await step(6);
  await shot('back outside');
  await page.evaluate(() => {
    __app.ctx.state.set('mood', 'night');
    __app.ctx.state.set('headlights', 'low');
  });
  await step(1.5);
  await stand(1.9, 5.6, [0, 0.5, 1.5]);
  await step(0.5);
  await shot('night');
  await tap('Escape');
  await step(0.5);
  await shot('menu');
  if (errors.length) console.log('page errors', errors.slice(0, 4));
  await close();
})().catch((e) => {
  console.error(e.message);
  process.exit(1);
});
