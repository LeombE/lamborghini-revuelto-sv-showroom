// Driver display. Four drive modes with four layouts: Citta = battery level and energy flow, Strada = round gauge in
// the center, Sport = large rpm arc, Corsa = horizontal rpm bar + shift lights.
// All numbers come from m (see model in screens.js): rpm is read from ctx.car.rpm; the car never moves, so the speed is
// always 0 and the gear is always P.
import { DRIVE_MODES, EV_MODES } from '../../config.js';
import {
  C,
  arrow,
  clamp,
  cutPts,
  ease,
  gearP,
  glow,
  glyphs,
  glyphWidth,
  honeycomb,
  icon,
  layer,
  mix,
  out,
  rgba,
  seg,
  spriteCache,
  text,
  textWidth,
  themeOf,
  trace,
  vgrad,
} from './kit.js';
import { carPainter, drawLines, perspective, sideView, topView } from './car3d.js';

const MAX = 10000;
const RED = 9000;
const TAU = Math.PI * 2;
const polar = (x, y, r, a) => [x + Math.cos(a) * r, y + Math.sin(a) * r];
export const doorText = (m) =>
  m.doorL && m.doorR ? 'Both doors open' : m.doorL ? 'Left door open' : m.doorR ? 'Right door open' : null;
export const LIGHT = {
  off: { icon: 'lampOff', label: 'Off', event: 'Lights off' },
  drl: { icon: 'drl', label: 'DRL', event: 'Daytime lights on' },
  low: { icon: 'low', label: 'Low beam', event: 'Low beams on' },
};

export function createDriver(W, H) {
  // Static backgrounds and car images: reused as long as the state has not changed
  const bases = {};
  const painter = {};
  const sprite = spriteCache();
  const carKey = (m) => [m.paint, m.dl, m.dr, m.wingK, m.steer, m.headlights, m.turnL, m.turnR].join();
  const carOpts = (m) => ({
    paint: m.paintColor,
    doorL: m.dl,
    doorR: m.dr,
    wing: m.wingK,
    steer: m.steer,
    lights: m.headlights,
    turnL: m.turnL,
    turnR: m.turnR,
    warn: true,
  });
  // Small car from above; turned = lying sideways with its front to the left. The rotation is done in the cache, so
  // each frame only copies the image.
  const topCar = (g, m, cx, cy, k, slot, turned = false) => {
    const w = Math.ceil(k * 1.75) * 2;
    const h = Math.ceil(k * 2.7) * 2;
    const [W2, H2] = turned ? [h, w] : [w, h];
    g.drawImage(
      sprite(slot, W2, H2, carKey(m), (q) => {
        q.translate(W2 / 2, H2 / 2);
        if (turned) q.rotate(-Math.PI / 2);
        (painter[slot] ??= carPainter(w, h))(q, topView(0, 0, k), carOpts(m), topView(w / 2, h / 2, k));
      }),
      Math.round(cx - W2 / 2),
      Math.round(cy - H2 / 2),
    );
  };

  const HERO = perspective([3.9, 1.35, 5.6], [0, 0.5, 0.05], 480, 190, 150);

  // ---------- Static backgrounds: drawn only once per mode ----------
  const DIAL = { x: 768, y: 284, r: 228, a0: Math.PI * 0.765, a1: Math.PI * 2.235 };
  const ARC = { x: 768, y: 770, r: 690, a0: Math.PI * 1.5 - 0.8, a1: Math.PI * 1.5 + 0.8 };
  const BAR = { x: 96, y: 92, w: 1344, h: 96, n: 100 };
  const angle = (d, v) => d.a0 + ((d.a1 - d.a0) * v) / MAX;
  const texture = (g, th, mask) => honeycomb(g, W, H, { r: 13, tex: th.tex, mask, skew: 0 });
  const paintBase = {
    citta(g, th) {
      texture(
        g,
        th,
        (x, y) =>
          Math.max(0, 1 - Math.hypot((x - 60) / 520, (y - 20) / 470)) * 1.05 +
          Math.max(0, 1 - Math.hypot((x - 1476) / 520, (y - 20) / 470)) * 1.05,
      );
      trace(g, cutPts(430, 88, 676, 352, [54, 54, 54, 54]));
      g.fillStyle = vgrad(g, 88, 440, '#071019', '#050a10');
      g.fill();
      g.strokeStyle = rgba(th.main, 0.38);
      g.lineWidth = 2;
      g.stroke();
      g.strokeStyle = rgba(th.main, 0.9);
      g.lineWidth = 4;
      for (const s of [-1, 1]) {
        g.beginPath();
        g.moveTo(768 + s * 200, 88);
        g.lineTo(768 + s * 284, 88);
        g.lineTo(768 + s * 338, 142);
        g.lineTo(768 + s * 338, 196);
        g.stroke();
      }
    },
    strada(g, th) {
      texture(g, th, (x, y) => {
        const l = Math.max(0, 1 - Math.hypot((x - 40) / 640, (y - 40) / 560));
        const r = Math.max(0, 1 - Math.hypot((x - 1496) / 620, (y - 70) / 520));
        return l * 1.05 + r * 1.15;
      });
      // Info card on the left, one corner covered by the round gauge in the center
      trace(g, cutPts(112, 104, 520, 344, [0, 0, 0, 34]));
      const gr = g.createLinearGradient(112, 104, 560, 448);
      gr.addColorStop(0, '#1fb6aa');
      gr.addColorStop(0.55, '#0f7f7b');
      gr.addColorStop(1, '#074645');
      g.fillStyle = gr;
      g.fill();
      const { x, y, r, a0, a1 } = DIAL;
      g.beginPath();
      g.arc(x, y, r + 34, 0, TAU);
      g.fillStyle = '#03070a';
      g.fill();
      const disc = g.createRadialGradient(x, y, 40, x, y, r);
      disc.addColorStop(0, '#081217');
      disc.addColorStop(1, '#03070a');
      g.beginPath();
      g.arc(x, y, r, 0, TAU);
      g.fillStyle = disc;
      g.fill();
      for (let v = 0; v <= MAX; v += 100) {
        const a = angle(DIAL, v);
        const big = v % 1000 === 0;
        g.beginPath();
        g.moveTo(...polar(x, y, r - 10, a));
        g.lineTo(...polar(x, y, r - (big ? 40 : 32), a));
        g.strokeStyle = v >= RED ? 'rgba(255,72,56,.75)' : big ? 'rgba(220,236,240,.8)' : 'rgba(160,185,195,.28)';
        g.lineWidth = big ? 3 : 2;
        g.stroke();
      }
      g.lineWidth = 3;
      g.strokeStyle = 'rgba(214,232,236,.7)';
      g.beginPath();
      g.arc(x, y, r, a0, angle(DIAL, RED));
      g.stroke();
      g.strokeStyle = C.red;
      g.lineWidth = 6;
      g.beginPath();
      g.arc(x, y, r, angle(DIAL, RED), a1);
      g.stroke();
      g.lineWidth = 3;
      g.strokeStyle = 'rgba(214,232,236,.7)';
      for (const a of [a0, a1]) {
        g.beginPath();
        g.moveTo(...polar(x, y, r + 1, a));
        g.lineTo(...polar(x, y, r - 48, a));
        g.stroke();
      }
      for (let i = 0; i <= 10; i++) {
        const [px, py] = polar(x, y, r - 64, angle(DIAL, i * 1000));
        glyphs(g, i, px, py + 11, 23, { align: 'center', w: 0.14, color: i >= 9 ? '#ff8276' : '#c8d6db' });
      }
    },
    sport(g, th) {
      texture(
        g,
        th,
        (x, y) =>
          0.8 *
          (Math.max(0, 1 - Math.hypot((x - 30) / 500, (y - 60) / 520)) +
            Math.max(0, 1 - Math.hypot((x - 1506) / 500, (y - 60) / 520))),
      );
      const { x, y, r, a0, a1 } = ARC;
      g.beginPath();
      g.arc(x, y, r + 14, a0 - 0.02, a1 + 0.02);
      g.arc(x, y, r - 330, a1 + 0.02, a0 - 0.02, true);
      g.closePath();
      g.fillStyle = vgrad(g, 60, 420, '#0c0803', '#030405');
      g.fill();
      for (let i = 0; i < 50; i++) cell(g, i, 'rgba(210,190,160,.13)');
      g.lineWidth = 3;
      g.strokeStyle = 'rgba(240,226,206,.7)';
      g.beginPath();
      g.arc(x, y, r + 12, a0, angle(ARC, RED));
      g.stroke();
      g.strokeStyle = C.red;
      g.lineWidth = 7;
      g.beginPath();
      g.arc(x, y, r + 12, angle(ARC, RED), a1);
      g.stroke();
      for (let i = 0; i <= 10; i++) {
        const a = angle(ARC, i * 1000);
        const [px, py] = polar(x, y, r - 88, a);
        g.beginPath();
        g.moveTo(...polar(x, y, r - 54, a));
        g.lineTo(...polar(x, y, r - 64, a));
        g.lineWidth = 3;
        g.strokeStyle = 'rgba(240,226,206,.7)';
        g.stroke();
        glyphs(g, i, px, py + 16, 30, { align: 'center', w: 0.15, color: i >= 9 ? '#ff8276' : '#e9e2d6', slant: 0.1 });
      }
    },
    corsa(g, th) {
      texture(
        g,
        th,
        (x, y) =>
          (Math.max(0, 1 - Math.hypot((x - 10) / 430, (y - 520) / 420)) +
            Math.max(0, 1 - Math.hypot((x - 1526) / 430, (y - 520) / 420))) *
          0.78,
      );
      g.fillStyle = vgrad(g, 0, 250, '#120304', 'rgba(3,4,5,0)');
      g.fillRect(0, 0, W, 250);
      for (let i = 0; i < BAR.n; i++) barCell(g, i, i >= 90 ? 'rgba(255,70,56,.24)' : 'rgba(220,225,230,.12)');
      for (let i = 0; i <= 10; i++) {
        const px = BAR.x + (BAR.w * i) / 10;
        glyphs(g, i, px, 236, 30, { align: 'center', w: 0.16, color: i >= 9 ? '#ff7a6e' : '#e8eef0', slant: 0.1 });
      }
      g.strokeStyle = 'rgba(230,238,240,.45)';
      g.lineWidth = 2;
      g.beginPath();
      g.moveTo(BAR.x, BAR.y + BAR.h + 8);
      g.lineTo(BAR.x + BAR.w, BAR.y + BAR.h + 8);
      g.stroke();
    },
  };
  const cell = (g, i, c) => {
    const { x, y, r } = ARC;
    const a = angle(ARC, i * 200 + 24);
    const b = angle(ARC, i * 200 + 176);
    g.beginPath();
    g.moveTo(...polar(x, y, r, a));
    g.lineTo(...polar(x, y, r, b));
    g.lineTo(...polar(x, y, r - 48, b - 0.004));
    g.lineTo(...polar(x, y, r - 48, a - 0.004));
    g.closePath();
    g.fillStyle = c;
    g.fill();
  };
  const barCell = (g, i, c) => {
    const w = BAR.w / BAR.n;
    const x = BAR.x + i * w;
    const h = 34 + (BAR.h - 34) * Math.min(1, (i / 88) ** 1.5);
    const y = BAR.y + BAR.h - h;
    trace(g, [
      [x + 6, y],
      [x + w + 2, y],
      [x + w - 4, BAR.y + BAR.h],
      [x, BAR.y + BAR.h],
    ]);
    g.fillStyle = c;
    g.fill();
  };
  const base = (id) =>
    (bases[id] ??= layer(W, H, (g) => {
      g.fillStyle = C.bg;
      g.fillRect(0, 0, W, H);
      (paintBase[id] ?? paintBase.strada)(g, themeOf(id));
    }));

  // ---------- Common to all modes: top row, mode bar at the bottom, door warning ----------
  function rail(g, x, w, items, id, color, right) {
    const n = items.length;
    const i0 = Math.max(
      0,
      items.findIndex((i) => i.id === id),
    );
    const it = items[i0];
    const bw = w / n;
    for (let i = 0; i < n; i++) {
      const on = i === i0;
      const X = x + i * bw;
      const y = 541;
      const h = on ? 13 : 5;
      trace(g, [
        [X + 8, y - h],
        [X + bw - 2, y - h],
        [X + bw - 10, y],
        [X, y],
      ]);
      g.fillStyle = on ? color : 'rgba(170,195,205,.34)';
      g.fill();
    }
    const nameW = glyphWidth(it.name, 30, 0.15, 0.17);
    glyphs(g, it.name, right ? x + w - nameW : x, 516, 30, { gap: 0.17, color: '#fff', slant: 0.12 });
    // The drive modes have Italian names, so the English one stands next to them
    if (!right && it.label.toUpperCase() !== it.name)
      text(g, it.label, x + nameW + 18, 517, { size: 40, color: '#d3e0e5' });
  }
  function chrome(g, m, th, test) {
    // The top row stays close to the center, clear of the steering wheel's upper rim
    glyphs(g, m.clock, 1000, 64, 36, { w: 0.13, color: '#fff', align: 'center' });
    const ic = LIGHT[m.headlights].icon;
    const lit = m.headlights !== 'off';
    const row = [[test ? 'low' : ic, test || lit ? C.green : 'rgba(170,190,200,.45)']];
    if (m.wing || test) row.push(['wing', test ? C.amber : '#dfeaee']);
    row.forEach(([n, c], i) => icon(g, n, 566 - i * 62, 48, 46, c, 2.2));
    arrow(g, 424, 48, 46, -1, m.turnL || test);
    arrow(g, 1536 - 424, 48, 46, 1, m.turnR || test);
  }
  function bottom(g, m, th, test) {
    rail(g, 92, 380, DRIVE_MODES, m.driveMode, th.main, false);
    rail(g, 1064, 380, EV_MODES, m.evMode, '#e9f4f6', true);
    const warn = test ? 'Self-test' : doorText(m);
    if (warn) {
      const w = textWidth(g, warn, { size: 42 }) + 116;
      const x = 768 - w / 2;
      trace(g, cutPts(x, 491, w, 66, [20, 0, 20, 0]));
      g.fillStyle = test ? 'rgba(120,80,0,.55)' : 'rgba(150,14,10,.88)';
      g.fill();
      g.strokeStyle = test ? C.amber : C.red;
      g.lineWidth = 2;
      g.stroke();
      icon(g, test ? 'engine' : 'door', x + 44, 524, 48, test ? C.amber : '#fff', 2.2);
      text(g, warn, x + 82, 539, { size: 42, color: test ? C.amber : '#fff' });
    }
  }
  const speed = (g, x, y, h, align = 'center', unit = 34) => {
    glyphs(g, '0', x, y, h, { align, w: 0.18, color: '#fff' });
    text(g, 'km/h', align === 'left' ? x + h * 0.72 : x, align === 'left' ? y : y + unit * 1.35, {
      size: unit,
      weight: 500,
      color: C.sub,
      align: align === 'left' ? 'left' : 'center',
    });
  };
  const rpmText = (g, m, x, y, h, align = 'center') => {
    const w = glyphWidth(String(m.rpmText), h, 0.15);
    const u = h * 0.72;
    const uw = textWidth(g, 'rpm', { size: u, weight: 500 }) + h * 0.3;
    const X = align === 'center' ? x + (w - uw) / 2 : align === 'right' ? x - uw : x + w;
    glyphs(g, m.rpmText, X, y, h, { align: 'right', w: 0.15 });
    text(g, 'rpm', X + h * 0.3, y, { size: u, weight: 500, color: C.sub });
  };

  // ---------- Dynamic part of the four layouts. k = 0..1 entry progress, v = needle rpm ----------
  const LAYOUT = {
    citta(g, m, th, v, k) {
      const px = (z) => 768 - z * 118;
      const py = (x) => 262 - x * 118;
      const hot = '#ffb45c';
      const flow = m.engineOn;
      g.globalAlpha = k * 0.8;
      topCar(g, m, 768, 262, 118, 'cittaCar', true);
      g.globalAlpha = k;
      g.fillStyle = 'rgba(4,9,14,.34)';
      g.fillRect(500, 112, 536, 300);
      const block = (z0, z1, x0, x1, c, on) => {
        trace(g, cutPts(px(z1), py(x1), px(z0) - px(z1), py(x0) - py(x1), [8, 8, 8, 8]));
        g.fillStyle = rgba(c, on ? 0.34 : 0.14);
        g.fill();
        g.strokeStyle = rgba(c, on ? 1 : 0.45);
        g.lineWidth = 3;
        g.stroke();
      };
      // Energy path: V12 → rear motor (generating) → battery. The car is parked, so the front motors are only on
      // standby.
      const run = (pts, c, on, dir = 1) => {
        trace(
          g,
          pts.map(([z, x]) => [px(z), py(x)]),
          false,
        );
        g.lineWidth = 10;
        g.strokeStyle = rgba(c, 0.16);
        g.stroke();
        if (!on) return;
        g.lineWidth = 6;
        g.strokeStyle = c;
        g.setLineDash([16, 13]);
        g.lineDashOffset = -dir * m.flow;
        g.stroke();
        g.setLineDash([]);
      };
      const strong = m.evMode === 'recharge' || m.evMode === 'performance';
      run(
        [
          [1.34, 0],
          [0.62, 0],
        ],
        th.main,
        false,
      );
      run(
        [
          [-1.72, 0],
          [-1.72, 0.52],
          [-0.62, 0.52],
          [-0.62, 0.02],
          [-0.36, 0.02],
        ],
        th.main,
        flow,
      );
      if (strong)
        run(
          [
            [-1.72, 0],
            [-1.72, -0.52],
            [-0.62, -0.52],
            [-0.62, -0.02],
            [-0.36, -0.02],
          ],
          th.main,
          flow,
        );
      run(
        [
          [-1.4, 0],
          [-1.62, 0],
        ],
        hot,
        flow,
      );
      block(-1.42, -0.7, -0.3, 0.3, hot, flow);
      block(-1.98, -1.6, -0.24, 0.24, th.main, flow);
      block(-0.36, 0.62, -0.17, 0.17, th.main, true);
      for (const s of [1, -1])
        block(1.18, 1.52, s > 0 ? 0.12 : -0.42, s > 0 ? 0.42 : -0.12, th.main, m.evMode === 'performance');
      const n = 8;
      const lit = m.soc * n;
      for (let i = 0; i < n; i++) {
        const X = px(0.62) + 7 + i * 13.0;
        g.fillStyle = i < Math.floor(lit) ? th.main : i < lit ? rgba(th.main, 0.5) : 'rgba(120,160,190,.16)';
        g.fillRect(X, py(0.17) + 8, 9, 24);
      }
      glyphs(g, 'V12', px(-1.06), py(0) + 11, 24, { align: 'center', w: 0.16, color: '#fff' });
      icon(g, 'bolt', px(-1.79), py(0), 30, '#fff', 2.4);
      for (const s of [1, -1])
        icon(g, 'bolt', px(1.35), py(0.27 * s), 26, m.evMode === 'performance' ? '#fff' : 'rgba(200,225,240,.5)', 2.4);
      for (const [s, z, c] of [
        ['Motors', 1.35, C.sub],
        ['Battery', 0.13, '#e4f4ff'],
        ['Engine', -1.02, '#ffd9ab'],
        ['Generator', -1.98, C.sub],
      ])
        text(g, s, px(z), 402, { size: 27, align: 'center', color: c });
      const L = -40 * (1 - k);
      const R = 40 * (1 - k);
      speed(g, 250 + L, 258, 150);
      gearP(g, 250 + L, 392, 104, th.main);
      text(g, 'Battery', 1156 + R, 154, { size: 38, color: C.sub });
      for (let i = 0; i < 10; i++) {
        const f = m.soc * 10 - i;
        const X = 1156 + R + i * 27;
        trace(g, [
          [X + 6, 172],
          [X + 25, 172],
          [X + 19, 232],
          [X, 232],
        ]);
        g.fillStyle = f >= 1 ? th.main : f > 0 ? rgba(th.main, 0.25 + 0.5 * f) : 'rgba(120,160,190,.16)';
        g.fill();
      }
      text(
        g,
        !m.engineOn
          ? 'Engine off'
          : m.soc > 0.995
            ? 'Fully charged'
            : m.evMode === 'recharge'
              ? 'Fast charging'
              : m.evMode === 'performance'
                ? 'Boost ready'
                : 'Slow charging',
        1156 + R,
        286,
        { size: 42, color: '#fff', max: 290 },
      );
      rpmText(g, m, 1156 + R, 366, 50, 'left');
      g.fillStyle = 'rgba(150,185,205,.2)';
      g.fillRect(1156 + R, 386, 270, 7);
      g.fillStyle = v >= RED ? C.red : hot;
      g.fillRect(1156 + R, 386, (270 * v) / MAX, 7);
    },
    strada(g, m, th, v, k) {
      const { x, y, r, a0 } = DIAL;
      const a = angle(DIAL, v);
      const col = v >= RED ? C.red : th.main;
      g.beginPath();
      for (let u = 0; u <= v; u += 100) {
        const b = angle(DIAL, u);
        g.moveTo(...polar(x, y, r - 10, b));
        g.lineTo(...polar(x, y, r - 32, b));
      }
      g.strokeStyle = col;
      g.lineWidth = 3;
      g.globalAlpha = 1;
      g.stroke();
      if (v > 20) {
        g.beginPath();
        g.arc(x, y, r + 13, a0, a);
        glow(g, col, 7);
      }
      g.beginPath();
      g.moveTo(...polar(x, y, r - 50, a));
      g.lineTo(...polar(x, y, r + 20, a));
      glow(g, '#ffffff', 6, 0.8);
      g.globalAlpha = k;
      speed(g, x, y - 6, 128);
      gearP(g, x, y + 116, 92, th.main);
      // Left card: the car and a one-line status
      const L = -46 * (1 - k);
      g.save();
      g.beginPath();
      g.rect(112, 104, 400, 344);
      g.clip();
      g.translate(L, 0);
      g.drawImage(
        sprite(
          'hero',
          380,
          250,
          carKey({ ...m, dl: Math.round(m.dl * 12) / 12, dr: Math.round(m.dr * 12) / 12 }),
          (q) => {
            const gr = q.createRadialGradient(190, 214, 10, 190, 214, 190);
            gr.addColorStop(0, 'rgba(0,20,22,.6)');
            gr.addColorStop(1, 'rgba(0,20,22,0)');
            q.save();
            q.translate(0, 172);
            q.scale(1, 0.2);
            q.fillStyle = gr;
            q.fillRect(0, 0, 380, 420);
            q.restore();
            (painter.hero ??= carPainter(380, 250))(q, HERO, { ...carOpts(m), warn: false });
          },
        ),
        106,
        104 + (m.dl || m.dr ? 16 : 0),
      );
      g.restore();
      g.fillStyle = 'rgba(2,24,26,.66)';
      g.fillRect(112, 366, 394, 82);
      text(g, m.note, 132 + L, 423, { size: 44, max: 350, color: '#fff' });
      const R = 46 * (1 - k);
      topCar(g, m, 1262 + R, 260, 64, 'stradaCar');
      text(g, doorText(m) ? 'Door open' : 'Doors closed', 1262 + R, 456, {
        size: 38,
        align: 'center',
        color: doorText(m) ? '#ff8a7e' : C.sub,
      });
    },
    sport(g, m, th, v, k) {
      const n = v / 200;
      for (let i = 0; i < n; i++)
        cell(g, i, i >= 45 ? C.red : rgba(mix('#ffd060', '#ff6a1a', Math.min(1, i / 44)), i + 1 > n ? n - i : 1));
      const { x, y, r } = ARC;
      const a = angle(ARC, v);
      g.beginPath();
      g.moveTo(...polar(x, y, r - 60, a));
      g.lineTo(...polar(x, y, r + 22, a));
      glow(g, '#ffffff', 7, 0.8);
      g.globalAlpha = k;
      gearP(g, 768, 330, 196, v >= RED ? C.red : th.main, { fill: rgba(th.main, 0.14), line: 6 });
      rpmText(g, m, 768, 477, 41);
      const L = -46 * (1 - k);
      const R = -L;
      speed(g, 232 + L, 410, 106, 'center', 32);
      topCar(g, m, 1348 + R, 380, 40, 'sportCar');
    },
    corsa(g, m, th, v, k) {
      const n = v / 100;
      for (let i = 0; i < n; i++)
        barCell(g, i, i >= 90 ? '#ff3327' : i >= 75 ? '#ffb020' : i >= 50 ? '#ffe9c8' : '#f1f6f8');
      // Shift lights: fill from both ends toward the middle; past the redline the whole row flashes
      const lit = clamp((v - 5600) / 3400) * 8;
      const flash = v >= RED;
      for (let i = 0; i < 15; i++) {
        const e = Math.min(i, 14 - i);
        const on = flash ? m.flash : e < lit;
        const c = flash ? '#5aa8ff' : e < 3 ? C.green : e < 6 ? C.amber : C.red;
        const X = 768 + (i - 7) * 62;
        trace(g, cutPts(X - 24, 18, 48, 22, [7, 7, 7, 7]));
        g.fillStyle = on ? c : 'rgba(200,215,220,.10)';
        g.fill();
        if (on) {
          g.strokeStyle = rgba(c, 0.32);
          g.lineWidth = 8;
          g.stroke();
        }
      }
      g.globalAlpha = k;
      gearP(g, 768, 376, 214, '#ffffff', { fill: rgba(th.main, 0.9), line: 5 });
      const L = -46 * (1 - k);
      const R = -L;
      speed(g, 210 + L, 410, 132);
      topCar(g, m, 432 + L, 376, 41, 'corsaCar');
      rpmText(g, m, 1436 + R, 402, 68, 'right');
      text(g, v >= RED ? 'Redline, ease off' : m.engineOn ? 'Engine speed' : 'Engine off', 1436 + R, 458, {
        size: 39,
        align: 'right',
        color: v >= RED ? '#ff9a90' : C.sub,
      });
    },
  };

  function main(g, m, { v = m.rpm, k = 1, test = false } = {}) {
    const id = LAYOUT[m.driveMode] ? m.driveMode : 'strada';
    const th = themeOf(m.driveMode);
    g.drawImage(base(id), 0, 0);
    g.save();
    LAYOUT[id](g, m, th, clamp(v, 0, MAX), k);
    g.restore();
    g.save();
    g.globalAlpha = test ? 1 : k;
    (id === 'corsa' ? chromeCorsa : chrome)(g, m, th, test);
    bottom(g, m, th, test);
    g.restore();
  }
  // In Corsa mode the shift lights take up the top, so the light icon and the clock move down
  function chromeCorsa(g, m, th, test) {
    glyphs(g, m.clock, 1436, 306, 36, { w: 0.13, color: '#fff', align: 'right' });
    const ic = LIGHT[m.headlights].icon;
    icon(g, test ? 'low' : ic, 1036, 316, 46, test || m.headlights !== 'off' ? C.green : 'rgba(170,190,200,.45)', 2.2);
    if (m.wing || test) icon(g, 'wing', 1036, 384, 44, test ? C.amber : '#dfeaee', 2.2);
    arrow(g, 596, 376, 48, -1, m.turnL || test);
    arrow(g, 936, 376, 48, 1, m.turnR || test);
  }

  // ---------- Welcome screen, boot, shutdown ----------
  // A raised door is 1.9 m high; shrink the view a bit so it fits
  const side = (m) => sideView(748, 392, 214 * (1 - 0.13 * ease(m.dl)));
  const brand = (g) => glyphs(g, 'REVUELTO SV', 768, 482, 46, { align: 'center', slant: 0.2, w: 0.16, gap: 0.2 });
  function outline(g, m, prog, a, tips) {
    g.save();
    g.globalAlpha = a;
    g.strokeStyle = 'rgba(120,190,195,.35)';
    g.lineWidth = 2;
    const w = 640 * out(prog);
    g.beginPath();
    g.moveTo(768 - w, 393);
    g.lineTo(768 + w, 393);
    g.stroke();
    drawLines(g, side(m), {
      prog,
      doorL: m.dl,
      wing: m.wingK,
      color: 'rgba(190,240,238,.95)',
      width: 2.6,
      tip: tips
        ? (x, y) => {
            g.save();
            g.setLineDash([]);
            g.fillStyle = 'rgba(120,255,240,.25)';
            g.beginPath();
            g.arc(x, y, 9, 0, TAU);
            g.fill();
            g.fillStyle = '#fff';
            g.beginPath();
            g.arc(x, y, 3.4, 0, TAU);
            g.fill();
            g.restore();
          }
        : null,
    });
    g.restore();
  }
  const veil = layer(W, H, (g) => {
    const th = themeOf('strada');
    honeycomb(g, W, H, {
      r: 13,
      tex: th.tex,
      mask: (x, y) =>
        0.5 * Math.max(0, 1 - Math.hypot((x - 60) / 560, (y - 60) / 520)) +
        0.5 * Math.max(0, 1 - Math.hypot((x - 1476) / 560, (y - 60) / 520)),
    });
  });
  function welcome(g, m, a = 1) {
    g.save();
    g.globalAlpha = a;
    g.drawImage(veil, 0, 0);
    g.restore();
    outline(g, m, 1, a * 0.8, false);
    g.save();
    g.globalAlpha = a;
    brand(g);
    glyphs(g, m.clock, 1310, 78, 38, { w: 0.13, color: C.sub });
    text(
      g,
      m.startCover ? 'Press the start button to wake the V12' : 'Lift the red cover and press the start button',
      768,
      545,
      { size: 46, align: 'center', color: '#e8f3f5', max: 1100 },
    );
    g.restore();
  }
  function boot(g, m, t) {
    // 0–0.95 s: the line drawing appears; 0.95–1.75 s: gauge sweep + self-test of all indicator lights; 1.6–2.15 s: the
    // main view moves into place
    const s = seg(t, 0.95, 1.75);
    const v = s <= 0 ? 0 : s < 0.5 ? MAX * ease(s * 2) : m.rpm + (MAX - m.rpm) * (1 - ease(s * 2 - 1));
    if (t < 0.95) {
      const w = out(seg(t, 0, 0.4)) * W;
      g.save();
      g.beginPath();
      g.rect(768 - w / 2, 0, w, H);
      g.clip();
      g.globalAlpha = 0.9;
      g.drawImage(veil, 0, 0);
      g.restore();
      if (t < 0.45) {
        g.fillStyle = rgba(C.teal, 0.8 * (1 - t / 0.45));
        g.fillRect(768 - w / 2 - 2, 0, 5, H);
        g.fillRect(768 + w / 2 - 3, 0, 5, H);
      }
      outline(g, m, seg(t, 0.04, 0.92), 1, true);
      g.save();
      g.globalAlpha = seg(t, 0.35, 0.7);
      brand(g);
      g.restore();
      return;
    }
    main(g, m, { v: t < 1.78 ? v : m.rpm, k: ease(seg(t, 1.6, 2.15)), test: t < 1.62 });
    const a = 1 - seg(t, 0.95, 1.25);
    if (a > 0) outline(g, m, 1, a * 0.9, false);
  }
  // 0–0.55 s: the main view leaves; 0.5–1.25 s: the line drawing cross-fades to the welcome screen
  function shut(g, m, t) {
    const k = 1 - ease(seg(t, 0, 0.5));
    if (t < 0.55) {
      main(g, m, { k });
      g.fillStyle = `rgba(2,4,7,${1 - k})`;
      g.fillRect(0, 0, W, H);
    }
    const a = ease(seg(t, 0.5, 1.25));
    if (a > 0) welcome(g, m, a);
  }

  return {
    prep: DRIVE_MODES.map((m) => () => base(LAYOUT[m.id] ? m.id : 'strada')),
    draw(g, m) {
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.globalAlpha = 1;
      if (m.power !== 'on') {
        g.fillStyle = C.bg;
        g.fillRect(0, 0, W, H);
      }
      if (m.power === 'boot') boot(g, m, m.powerT);
      else if (m.power === 'on') {
        main(g, m);
        const f = seg(m.modeT, 0, 0.35);
        if (f < 1) {
          g.fillStyle = `rgba(2,4,7,${0.85 * (1 - ease(f))})`;
          g.fillRect(0, 0, W, H);
        }
      } else if (m.power === 'shutdown') shut(g, m, m.powerT);
      else if (m.power === 'standby') welcome(g, m, 1);
    },
  };
}
