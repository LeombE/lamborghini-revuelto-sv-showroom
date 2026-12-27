// Screenshots of the showroom:
//   node tools/shot.cjs --views front34,driver --q high --size 960x540 --out dir [options]
//     --state '{"doorL":true}'   --extra car=blockout   --sheet 1
//     --cam '{"pos":[2,1,3],"at":[0,0.5,0],"fov":40}'   a custom viewpoint, or several: [{...},{...}]
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const { open, args } = require('./lib.cjs');
(async () => {
  const a = args();
  const size = (a.size ?? '960x540').split('x').map(Number);
  const out = path.resolve(a.out ?? 'shots');
  fs.mkdirSync(out, { recursive: true });
  const { page, errors, close } = await open({
    root: a.root,
    size,
    q: a.q ?? 'test',
    extra: a.extra === true ? '' : (a.extra ?? ''),
  });
  const files = [];
  await page.evaluate(
    (s) => {
      __app.begin();
      for (const [k, v] of Object.entries(s)) __app.ctx.state.set(k, v);
      __app.step(2.5, 1 / 30);
    },
    a.state ? JSON.parse(a.state) : {},
  );
  const cam = a.cam && JSON.parse(a.cam);
  const list = cam
    ? Array.isArray(cam)
      ? cam.map((c, i) => ['cam' + i, c])
      : [['cam', cam]]
    : (a.views ?? 'front34').split(',').map((v) => [v, v]);
  for (const [name, v] of list) {
    const t = Date.now();
    const b64 = await page.evaluate((v) => {
      if (!__app.view(v)) throw new Error('Unknown viewpoint: ' + v);
      __app.step(1 / 60);
      __app.render();
      return __app.render();
    }, v);
    const f = path.join(out, `${a.prefix ?? ''}${name}.png`);
    fs.writeFileSync(f, Buffer.from(b64.split(',')[1], 'base64'));
    files.push(f);
    console.log(`${name} ${((Date.now() - t) / 1000).toFixed(1)}s -> ${f}`);
  }
  const info = await page.evaluate(() => {
    const i = __app.ctx.renderer.three.info;
    return { textures: i.memory.textures, geometries: i.memory.geometries };
  });
  console.log(JSON.stringify(info));
  if (a.sheet && files.length > 1) {
    const n = files.length;
    const c = Math.ceil(Math.sqrt(n));
    const w = Math.min(960, size[0]);
    const h = Math.round((w * size[1]) / size[0]);
    const inp = files.flatMap((f) => ['-i', f]);
    const fc =
      files.map((_, i) => `[${i}]scale=${w}:${h}[s${i}]`).join(';') +
      ';' +
      files.map((_, i) => `[s${i}]`).join('') +
      `xstack=inputs=${n}:fill=black:layout=` +
      files.map((_, i) => `${(i % c) * w}_${Math.floor(i / c) * h}`).join('|');
    execFileSync('ffmpeg', [
      '-v',
      'error',
      '-y',
      ...inp,
      '-filter_complex',
      fc,
      '-frames:v',
      '1',
      path.join(out, `${a.prefix ?? ''}sheet.png`),
    ]);
    console.log('sheet -> ' + path.join(out, `${a.prefix ?? ''}sheet.png`));
  }
  await close();
  if (errors.length) {
    console.log('Page errors:\n' + errors.join('\n'));
    process.exit(1);
  }
})().catch((e) => {
  console.error(e.message);
  process.exit(1);
});
