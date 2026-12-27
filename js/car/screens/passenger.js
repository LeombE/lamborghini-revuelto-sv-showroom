// Passenger display: slanted hexagon textures at both ends (as in the official press photos), three layouts in the
// middle that switch with a tap; the strip at the bottom shows the latest action.
import { DRIVE_MODES, EV_MODES } from '../../config.js';
import {
  C,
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
} from './kit.js';
import { carPainter, sideView } from './car3d.js';
import { LIGHT } from './driver.js';

const MAX = 10000;
const RED = 9000;
const NAMES = ['Drive', 'Engine', 'Vehicle'];
export function createPassenger(W, H) {
  let page = 0;
  let pageT = -9;
  let now = 0;
  let hover = false;
  let press = -9;
  let painter = null;
  const bases = {};
  const sprite = spriteCache();
  const SIDE = sideView(276, 226, 104);
  const edge = (y, s) => (s < 0 ? 196 - y * 0.2 : W - 196 + y * 0.2); // Slanted lines at both ends
  const base = (id) =>
    (bases[id] ??= layer(W, H, (g) => {
      const th = themeOf(id);
      g.fillStyle = C.bg;
      g.fillRect(0, 0, W, H);
      g.save();
      trace(g, [
        [edge(0, -1), 0],
        [edge(0, 1), 0],
        [edge(H, 1), H],
        [edge(H, -1), H],
      ]);
      g.clip();
      g.fillStyle = '#070b0e';
      g.fillRect(0, 0, W, H);
      honeycomb(g, W, H, {
        r: 13,
        tex: th.tex.map((v) => v * 1.12),
        mask: (x, y) => {
          const d = Math.min(x - edge(y, -1), edge(y, 1) - x);
          return 1.15 * Math.max(0, 1 - d / 250) * (0.55 + 0.45 * Math.abs((y / H) * 2 - 1));
        },
      });
      g.restore();
      for (const s of [-1, 1]) {
        const o = (d, y) => [edge(y, s) + s * d, y];
        trace(g, [o(-4, 0), o(-4, 26), o(4, 38), o(4, H - 38), o(-4, H - 26), o(-4, H)], false);
        g.lineJoin = 'round';
        glow(g, th.main, 4, 0.9);
        trace(g, [
          [s < 0 ? 0 : W, 0],
          [edge(0, s) + s * 10, 0],
          [edge(H, s) + s * 10, H],
          [s < 0 ? 0 : W, H],
        ]);
        g.fillStyle = '#0a0d10';
        g.fill();
      }
    }));
  const carKey = (m) => [m.paint, m.dl, m.wingK, m.headlights, m.turnL].join();
  const sideCar = (g, m, x, y) =>
    g.drawImage(
      sprite('side', 560, 260, carKey(m), (q) =>
        (painter ??= carPainter(560, 260))(q, SIDE, {
          paint: m.paintColor,
          doorL: m.dl,
          wing: m.wingK,
          lights: m.headlights,
          turnL: m.turnL,
        }),
      ),
      x,
      y,
    );
  const rpmColor = (v, th) => (v >= RED ? C.red : th.main);
  // The descriptive name is the large one, readable from the seat; the original name is below it
  const tag = (g, x, name, cn, color, right) => {
    g.fillStyle = color;
    g.fillRect(x - 3, 100, 6, 112);
    const X = right ? x - 20 : x + 20;
    const h = Math.min(29, (29 * 168) / glyphWidth(name, 29, 0.15, 0.17));
    const align = right ? 'right' : 'left';
    text(g, cn, X, 158, { size: 66, align });
    glyphs(g, name, X, 208, h, { align, w: 0.15, gap: 0.17, slant: 0.1, color: C.sub });
  };

  const LAYOUT = [
    (g, m, th, v) => {
      // Driving: arranged as in the official press photos
      const mode = DRIVE_MODES.find((d) => d.id === m.driveMode) ?? DRIVE_MODES[0];
      const ev = EV_MODES.find((e) => e.id === m.evMode) ?? EV_MODES[0];
      glyphs(g, '0', 322, 204, 140, { align: 'center', w: 0.19 });
      text(g, 'km/h', 322, 256, { size: 44, align: 'center', weight: 500, color: '#dfe9ec' });
      tag(g, 444, mode.name, mode.label, th.main, false);
      gearP(g, 720, 152, 206, th.main, { line: 5 });
      tag(g, 996, ev.name, ev.label, '#eaf4f6', true);
      const x = 1128;
      const y = 152;
      const r = 112;
      const a0 = Math.PI * 0.75;
      const a1 = Math.PI * 2.25;
      const a = a0 + ((a1 - a0) * v) / MAX;
      const c = rpmColor(v, th);
      g.lineCap = 'butt';
      g.beginPath();
      g.arc(x, y, r, a0, a1);
      g.lineWidth = 14;
      g.strokeStyle = 'rgba(200,220,228,.16)';
      g.stroke();
      g.beginPath();
      g.arc(x, y, r, a0 + (a1 - a0) * 0.9, a1);
      g.strokeStyle = 'rgba(255,65,53,.6)';
      g.stroke();
      if (v > 20) {
        g.beginPath();
        g.arc(x, y, r, a0, a);
        glow(g, c, 14, 0.7);
      }
      g.beginPath();
      g.moveTo(x + Math.cos(a) * (r - 18), y + Math.sin(a) * (r - 18));
      g.lineTo(x + Math.cos(a) * (r + 12), y + Math.sin(a) * (r + 12));
      g.lineWidth = 6;
      g.strokeStyle = '#fff';
      g.stroke();
      glyphs(g, m.rpmText, x, y + 22, 52, { align: 'center', w: 0.16 });
      text(g, 'rpm', x, y + 66, { size: 38, align: 'center', weight: 500, color: C.sub });
    },
    (g, m, th, v) => {
      // rpm: large number + slanted bars
      const mode = DRIVE_MODES.find((d) => d.id === m.driveMode) ?? DRIVE_MODES[0];
      const w4 = glyphWidth('0000', 126, 0.16);
      glyphs(g, m.rpmText, 236 + w4, 162, 126, { align: 'right', w: 0.16, color: v >= RED ? '#ff7468' : '#fff' });
      text(g, 'rpm', 262 + w4, 162, { size: 50, weight: 500, color: C.sub });
      const twoLines = mode.label.toUpperCase() !== mode.name;
      text(g, `${mode.label} mode`, 1204, twoLines ? 104 : 134, { size: 66, align: 'right' });
      if (twoLines) glyphs(g, mode.name, 1204, 160, 36, { align: 'right', slant: 0.12, color: th.main });
      const n = 60;
      const x0 = 172;
      const bw = (W - x0 * 2) / n;
      for (let i = 0; i < n; i++) {
        const x = x0 + i * bw;
        const on = v >= ((i + 0.5) * MAX) / n;
        const red = i >= n * 0.9;
        trace(g, [
          [x + 9, 196],
          [x + bw + 4, 196],
          [x + bw - 5, 272],
          [x, 272],
        ]);
        g.fillStyle = on
          ? red
            ? C.red
            : rgba(mix(th.main, '#ffffff', 0.35 * (1 - i / n)))
          : red
            ? 'rgba(255,65,53,.24)'
            : 'rgba(200,220,228,.13)';
        g.fill();
      }
    },
    (g, m, th) => {
      // Car: small side view + four status items
      sideCar(g, m, 186, 26);
      g.strokeStyle = rgba(th.main, 0.5);
      g.lineWidth = 2;
      g.beginPath();
      g.moveTo(190, 253);
      g.lineTo(730, 253);
      g.stroke();
      const cells = [
        ['door', 'Left door', m.doorL ? 'Open' : 'Closed', m.doorL],
        ['door', 'Right door', m.doorR ? 'Open' : 'Closed', m.doorR],
        [LIGHT[m.headlights].icon, 'Lights', LIGHT[m.headlights].label, m.headlights !== 'off'],
        ['wing', 'Wing', m.wing ? 'Up' : 'Down', m.wing],
      ];
      cells.forEach(([ic, a, b, on], i) => {
        const x = 766 + (i % 2) * 226;
        const y = 36 + Math.floor(i / 2) * 122;
        const warn = i < 2 && on;
        trace(g, cutPts(x, y, 212, 108, [16, 0, 16, 0]));
        g.fillStyle = warn ? 'rgba(150,20,14,.75)' : 'rgba(16,24,28,.9)';
        g.fill();
        g.lineWidth = 2;
        g.strokeStyle = warn ? C.red : on ? th.main : C.hair;
        g.stroke();
        icon(g, ic, x + 46, y + 54, 56, warn ? '#fff' : on ? th.main : C.sub, 2.1);
        text(g, a, x + 86, y + 44, { size: 31, color: warn ? '#ffd8d3' : C.sub, max: 118 });
        text(g, b, x + 86, y + 89, { size: 42, max: 118 });
      });
    },
  ];
  function strip(g, m, th, k) {
    // Bottom: the latest action, or the page indicator if there is none
    const a = m.event ? ease(seg(m.eventT, 0, 0.22)) * (1 - ease(seg(m.eventT, 3.6, 4))) : 0;
    if (a < 1) {
      g.globalAlpha = k * (1 - a);
      for (let i = 0; i < 3; i++) {
        const x = 720 + (i - 1) * 58;
        trace(g, [
          [x - 20, 336],
          [x + 24, 336],
          [x + 20, 346],
          [x - 24, 346],
        ]);
        g.fillStyle = i === page ? th.main : 'rgba(190,212,220,.28)';
        g.fill();
      }
    }
    if (a > 0) {
      g.globalAlpha = k * a;
      const w = Math.min(900, textWidth(g, m.event.text, { size: 56 }) + 140);
      const x = 720 - w / 2;
      const y = 286 + 30 * (1 - a);
      trace(g, cutPts(x, y, w, 88, [24, 0, 24, 0]));
      g.fillStyle = rgba(mix(th.main, '#0a0f12', 0.72), 0.96);
      g.fill();
      g.lineWidth = 3;
      g.strokeStyle = th.main;
      g.stroke();
      icon(g, m.event.icon, x + 56, y + 44, 60, '#fff', 2.2);
      text(g, m.event.text, x + 104, y + 64, { size: 56, max: 760 });
    }
    g.globalAlpha = k;
  }
  function main(g, m, v, k) {
    const th = themeOf(m.driveMode);
    g.drawImage(base(m.driveMode), 0, 0);
    const f = 1 - seg(now, press, press + 0.28);
    g.globalAlpha = k;
    for (const s of [-1, 1])
      icon(g, s < 0 ? 'back' : 'next', s < 0 ? 72 : W - 72, H / 2, 74, f > 0 || hover ? '#fff' : C.sub, 2.4);
    const p = ease(seg(now, pageT, pageT + 0.24));
    g.save();
    g.globalAlpha = k * p;
    g.translate(46 * (1 - p), 0);
    LAYOUT[page](g, m, th, clamp(v, 0, MAX));
    g.restore();
    strip(g, m, th, k);
    g.globalAlpha = 1;
  }
  function welcome(g, m, a = 1) {
    g.save();
    g.globalAlpha = a;
    g.drawImage(base('strada'), 0, 0);
    glyphs(g, 'REVUELTO SV', 720, 196, 86, { align: 'center', slant: 0.2, w: 0.16, gap: 0.2 });
    text(g, m.seat === 'R' ? 'Welcome aboard' : 'Welcome', 720, 294, { size: 62, align: 'center', color: '#cfdde1' });
    g.restore();
  }
  return {
    get page() {
      return page;
    },
    set page(i) {
      page = i;
    },
    prep: DRIVE_MODES.map((d) => () => base(d.id)),
    hint: (x) => {
      const moved = !hover;
      hover = true;
      const n = (page + (x < 196 ? 2 : 1)) % 3;
      return { text: `Passenger display: show ${NAMES[n]}`, moved };
    },
    leave: () => {
      const h = hover;
      hover = false;
      return h;
    },
    tap(m, x) {
      now = m.t;
      page = (page + (x < 196 ? 2 : 1)) % 3;
      pageT = press = now;
      return 'page';
    },
    usesRpm: () => page < 2,
    busy: (t) => t - pageT < 0.3 || t - press < 0.3,
    draw(g, m) {
      now = m.t;
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.globalAlpha = 1;
      if (m.power !== 'on') {
        g.fillStyle = C.bg;
        g.fillRect(0, 0, W, H);
      }
      const t = m.powerT;
      // Opens from the middle toward both ends; the gauge sweep is in sync with the driver display
      if (m.power === 'boot') {
        const w = (out(seg(t, 0.1, 0.7)) * W) / 2;
        const s = seg(t, 0.95, 1.75);
        const v = s < 0.5 ? MAX * ease(s * 2) : m.rpm + (MAX - m.rpm) * (1 - ease(s * 2 - 1));
        g.save();
        g.beginPath();
        g.rect(W / 2 - w, 0, w * 2, H);
        g.clip();
        if (t < 1) {
          g.drawImage(base(m.driveMode), 0, 0);
          g.globalAlpha = seg(t, 0.3, 0.6) * (1 - seg(t, 0.8, 1));
          glyphs(g, 'REVUELTO SV', 720, 220, 86, { align: 'center', slant: 0.2, w: 0.16, gap: 0.2 });
        }
        if (t >= 0.9) main(g, m, s > 0 && t < 1.78 ? v : t < 0.95 ? 0 : m.rpm, ease(seg(t, 0.9, 1.2)));
        g.restore();
        return;
      }
      if (m.power === 'on') main(g, m, m.rpm, 1);
      else if (m.power === 'standby') welcome(g, m);
      else if (m.power === 'shutdown') {
        const k = 1 - ease(seg(t, 0, 0.5));
        if (k > 0) main(g, m, m.rpm, k);
        welcome(g, m, ease(seg(t, 0.5, 1.25)));
      }
    },
  };
}
