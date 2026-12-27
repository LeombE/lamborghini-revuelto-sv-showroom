// Inspect a GLB on its own, without starting the whole showroom:
//   node tools/glbview.cjs --glb a.glb,b.glb --views left,front34 --out dir [options]
//     --mode shaded|clay|wire|normals|backface   --size 960x540   --scale 5.6   --sheet 1
//     --pose '{"door_L":{"rot":[1.22,0,-0.14]}}'   pose a part, here: open the door
//     --only door_L,wing   --hide engine           show or hide parts
//     --photo photo.jpg --cam '{"pos":[..],"at":[..],"fov":20,"roll":0}'
//         lay the model over a photo: writes overlay.png (semi-transparent) and compare.png (side by side)
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const { chromium } = require('playwright');
const { serve, args } = require('./lib.cjs');
(async () => {
  const a = args();
  const out = path.resolve(a.out ?? 'shots');
  fs.mkdirSync(out, { recursive: true });
  let size = (a.size ?? '960x540').split('x').map(Number);
  if (a.photo)
    size = execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'stream=width,height', '-of', 'csv=p=0', a.photo])
      .toString()
      .trim()
      .split(',')
      .map(Number);
  const srv = await serve(path.join(__dirname, '..'));
  const b = await chromium.launch({
    args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
  });
  const page = await b.newPage();
  page.on('pageerror', (e) => console.log('page error', e.message));
  page.on('console', (m) => m.type() === 'error' && console.log('page error', m.text()));
  await page.goto(srv.url + 'tools/glbview.html');
  await page.waitForFunction('window.viewer');
  for (const f of a.glb.split(','))
    await page.evaluate((x) => window.viewer.add(x), fs.readFileSync(f).toString('base64'));
  const opt = {
    mode: a.mode ?? 'shaded',
    size,
    pose: a.pose ? JSON.parse(a.pose) : {},
    hide: a.hide?.split(','),
    only: a.only?.split(','),
    floor: a.floor !== 'false',
  };
  const files = [];
  const save = (n, u) => {
    const f = path.join(out, (a.prefix ?? '') + n + '.png');
    fs.writeFileSync(f, Buffer.from(u.split(',')[1], 'base64'));
    files.push(f);
    console.log(f);
    return f;
  };
  if (a.photo) {
    const f = save('model', await page.evaluate(([c, o]) => window.viewer.render(c, o), [JSON.parse(a.cam), opt]));
    const ov = path.join(out, (a.prefix ?? '') + 'overlay.png');
    const cmp = path.join(out, (a.prefix ?? '') + 'compare.png');
    execFileSync('ffmpeg', [
      '-v',
      'error',
      '-y',
      '-i',
      a.photo,
      '-i',
      f,
      '-filter_complex',
      `[1]format=rgba,colorchannelmixer=aa=${a.blend ?? 0.5}[m];[0][m]overlay`,
      '-frames:v',
      '1',
      ov,
    ]);
    execFileSync('ffmpeg', [
      '-v',
      'error',
      '-y',
      '-i',
      a.photo,
      '-i',
      f,
      '-filter_complex',
      '[0]format=rgb24[x];[1]format=rgb24[y];[x][y]hstack',
      '-frames:v',
      '1',
      cmp,
    ]);
    console.log(ov + '\n' + cmp);
  } else
    for (const v of a.cam ? ['cam'] : (a.views ?? 'front34').split(','))
      save(
        v,
        await page.evaluate(
          ([c, o]) => window.viewer.render(c, o),
          [v === 'cam' ? JSON.parse(a.cam) : { view: v, scale: a.scale ? +a.scale : undefined }, opt],
        ),
      );
  if (a.sheet && files.length > 1) {
    const n = files.length;
    const c = Math.ceil(Math.sqrt(n));
    const w = Math.min(960, size[0]);
    const h = Math.round((w * size[1]) / size[0]);
    const f = path.join(out, (a.prefix ?? '') + 'sheet.png');
    execFileSync('ffmpeg', [
      '-v',
      'error',
      '-y',
      ...files.flatMap((x) => ['-i', x]),
      '-filter_complex',
      files.map((_, i) => `[${i}]scale=${w}:${h}[s${i}]`).join(';') +
        ';' +
        files.map((_, i) => `[s${i}]`).join('') +
        `xstack=inputs=${n}:fill=black:layout=` +
        files.map((_, i) => `${(i % c) * w}_${Math.floor(i / c) * h}`).join('|'),
      '-frames:v',
      '1',
      f,
    ]);
    console.log('sheet -> ' + f);
  }
  await b.close();
  srv.close();
})().catch((e) => {
  console.error(e.message);
  process.exit(1);
});
