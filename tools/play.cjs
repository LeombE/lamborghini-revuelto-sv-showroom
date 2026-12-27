// Automated playthrough: goes through a whole visit with real key presses; every check has to pass.
//   node tools/play.cjs [--root dir] [--extra car=blockout]
const { open, args } = require('./lib.cjs');
(async () => {
  const a = args();
  const { page, errors, close } = await open({
    root: a.root,
    size: [480, 270],
    extra: a.extra === true ? '' : (a.extra ?? ''),
  });
  let bad = 0;
  const ok = (name, pass, info = '') => {
    console.log((pass ? 'PASS ' : 'FAIL ') + name + (info ? '  ' + info : ''));
    if (!pass) bad++;
  };
  await page.evaluate(() => {
    __app.ctx.bus.on('ui:start', () => {});
  });
  const S = (k) => page.evaluate((k) => __app.ctx.state.get(k), k);
  const step = (s) => page.evaluate((s) => __app.step(s), s);
  const cam = () => page.evaluate(() => __app.ctx.camera.position.toArray().map((v) => +v.toFixed(3)));
  const hold = async (key, s) => {
    await page.keyboard.down(key);
    await step(s);
    await page.keyboard.up(key);
  };
  const tap = async (key) => {
    await page.keyboard.press(key);
    await step(0.05);
  };
  // Go to one point, look at another, then check the crosshair prompt
  const stand = (x, z, at) =>
    page.evaluate(
      ([x, z, at]) => {
        __app.ctx.player.teleport(x, z, at);
        __app.step(1 / 60);
        return __app.ctx.interact.current?.id ?? null;
      },
      [x, z, at],
    );
  await page.click('#start');
  await step(0.1);
  ok('clicking start lets you walk', (await S('mode')) === 'walk');
  const p0 = await cam();
  await hold('KeyW', 0.8);
  const p1 = await cam();
  ok('W walks forward', Math.hypot(p1[0] - p0[0], p1[2] - p0[2]) > 0.8, `${p0} -> ${p1}`);
  await page.evaluate(() => __app.ctx.player.teleport(4, 0, [0, 1.7, 0]));
  await hold('KeyW', 5);
  const p2 = await cam();
  ok('the car blocks the way', p2[0] > 1.2 && p2[0] < 1.6, `x=${p2[0]}`);
  await page.evaluate(() => __app.ctx.player.teleport(4, 9, [40, 1.7, 9]));
  await hold('KeyW', 12);
  const p3 = await cam();
  ok('no way out of the showroom', Math.abs(p3[0]) < 16 && Math.abs(p3[2]) < 16, `${p3}`);
  const id = await stand(1.75, 0.1, [0.95, 0.6, 0.25]);
  ok('looking at the door shows a prompt', id === 'door_out_L', String(id));
  await tap('KeyE');
  await step(2);
  ok(
    'E opens the scissor door',
    (await S('doorL')) === true && (await page.evaluate(() => __app.ctx.car.doorAmount('L'))) > 0.98,
  );
  const id2 = await stand(1.55, -0.1, [0.37, 0.6, 0.05]);
  ok('looking at the seat offers to get in', id2 === 'enter_L', String(id2));
  await tap('KeyE');
  await step(4);
  const p4 = await cam();
  ok(
    "sitting in the driver's seat",
    (await S('mode')) === 'seated' && (await S('seat')) === 'L' && Math.abs(p4[0] - 0.37) < 0.05 && p4[1] < 1.0,
    `${p4}`,
  );
  await hold('KeyW', 1.5);
  const p5 = await cam();
  ok('leaning works and stays inside the cabin', p5[2] - p4[2] > 0.1 && p5[2] - p4[2] < 0.4, `z ${p4[2]} -> ${p5[2]}`);
  ok('the start button cover lifts', await page.evaluate(() => __app.run('cover_start')));
  await step(0.6);
  ok('the start button can be pressed', await page.evaluate(() => __app.run('btn_start')));
  await step(5);
  ok('the engine starts', (await S('engine')) === 'on');
  await tap('KeyC');
  await step(3);
  const p6 = await cam();
  ok('C switches to the passenger seat', (await S('seat')) === 'R' && Math.abs(p6[0] + 0.37) < 0.2, `${p6}`);
  await tap('KeyC');
  await step(3);
  await page.evaluate(() => __app.run('door_in_L'));
  await step(2);
  ok('the door closes from inside', (await S('doorL')) === false);
  await tap('KeyF');
  await step(6);
  const p7 = await cam();
  ok('F gets out (the door opens by itself)', (await S('mode')) === 'walk' && p7[0] > 1.2 && p7[1] > 1.5, `${p7}`);
  await tap('Digit3');
  ok(
    'number keys change the paint',
    (await S('paint')) === (await page.evaluate(async () => (await import('./js/config.js')).PAINTS[2].id)),
  );
  await tap('KeyV');
  ok('V starts the free camera', (await S('mode')) === 'orbit');
  await tap('KeyV');
  await step(2);
  ok('V again returns to walking', (await S('mode')) === 'walk');
  ok('no errors on the way', errors.length === 0, errors.slice(0, 5).join(' | '));
  await close();
  console.log(bad ? `\n${bad} failed` : '\nAll passed');
  process.exit(bad ? 1 : 0);
})().catch((e) => {
  console.error(e.message);
  process.exit(1);
});
