// Center touchscreen. The home page is a hexagon menu (layout from the official press photos) with seven pages below
// it. Every button only changes ctx.state.
// A button's shape, hint and action are defined in one place (the button entries in PAGES). Drawing and touch use the
// same shape, so they cannot drift apart.
import { AMBIENT_COLORS, DRIVE_MODES, EV_MODES, PAINTS } from '../../config.js';
import {
  C,
  clamp,
  cutPts,
  ease,
  glow,
  glyphs,
  honeycomb,
  icon,
  inside,
  layer,
  mix,
  out,
  rgba,
  rgbOf,
  seg,
  spriteCache,
  text,
  themeOf,
  trace,
  vgrad,
} from './kit.js';
import { carPainter, drawCar, drawLines, perspective, sideView, topView } from './car3d.js';
import { LIGHT } from './driver.js';

const pct = (v) => Math.round(v * 100) + '%';
const tenth = (v) => Math.round(v * 10) / 10;
export const paintOf = (id) => PAINTS.find((p) => p.id === id) ?? PAINTS[0];
export function colorName(hex) {
  // Ambient colors are only hex values; this gives them a readable name
  const [r, g, b] = rgbOf(hex);
  const mx = Math.max(r, g, b);
  const mn = Math.min(r, g, b);
  const d = mx - mn;
  if (d < 30) return mx > 170 ? 'White' : 'Gray';
  const h = 60 * (mx === r ? ((g - b) / d + 6) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4);
  return [
    [14, 'Red'],
    [44, 'Orange'],
    [70, 'Yellow'],
    [165, 'Green'],
    [188, 'Cyan'],
    [215, 'Ice blue'],
    [250, 'Blue'],
    [290, 'Purple'],
    [335, 'Pink'],
    [361, 'Red'],
  ].find(([k]) => h < k)[1];
}

export function createCenter(W, H, { state, bright }) {
  let page = 'home';
  let pageT = -9;
  let hover = null;
  let press = null;
  let now = 0;
  const sprite = spriteCache();
  const painter = {};
  const SHUT_DOORS = { dl: 0, dr: 0 };
  const carKey = (m) => [m.paint, m.dl, m.dr, m.wingK, m.steer, m.headlights, m.turnL, m.turnR].join();
  const carOpts = (m, o) => ({
    paint: m.paintColor,
    doorL: m.dl,
    doorR: m.dr,
    wing: m.wingK,
    steer: m.steer,
    lights: m.headlights,
    turnL: m.turnL,
    turnR: m.turnR,
    ...o,
  });
  const go = (p) => {
    page = p;
    pageT = now;
    hover = null;
  };
  const set = (k, v) => state.set(k, v);
  const get = (k) => state.get(k);

  // ---------- Shapes of the home page hexagons ----------
  // As in the photos, the side ones are cut in half by the screen edge
  const sideHex = (y, s) => [
    [s < 0 ? 14 : 626, y],
    [320 + s * 162, y],
    [320 + s * 114, y + 87],
    [320 + s * 162, y + 174],
    [s < 0 ? 14 : 626, y + 174],
  ];
  const midHex = (y) => [
    [228, y],
    [412, y],
    [466, y + 97],
    [412, y + 194],
    [228, y + 194],
    [174, y + 97],
  ];
  const rect = (x, y, w, h, c = 20) => cutPts(x, y, w, h, [c, 0, c, 0]);
  const BAR = [
    {
      id: 'nav_light',
      pts: [
        [14, 906],
        [214, 906],
        [178, 1022],
        [14, 1022],
      ],
      hint: (m) => (m.headlights === 'low' ? 'Turn off low beams' : 'Turn on low beams'),
      act: () => set('headlights', get('headlights') === 'low' ? 'drl' : 'low'),
    },
    {
      id: 'nav_home',
      pts: [
        [230, 902],
        [410, 902],
        [446, 1022],
        [194, 1022],
      ],
      hint: () => (page === 'home' ? null : 'Back to home'),
      act: () => page !== 'home' && go('home'),
    },
    {
      id: 'nav_mute',
      pts: [
        [426, 906],
        [626, 906],
        [626, 1022],
        [462, 1022],
      ],
      hint: (m) => (m.muted ? 'Unmute' : 'Mute'),
      act: () => state.toggle('muted'),
    },
  ];
  const LEVELS = [...Array(10)].map((_, i) => ({
    v: (i + 1) / 10,
    pts: [
      [34 + i * 57.5, 640],
      [34 + i * 57.5 + 20, 640 - 100 - i * 15],
      [34 + i * 57.5 + 66, 640 - 100 - i * 15],
      [34 + i * 57.5 + 46, 640],
    ],
  }));
  const slider = (name, cur, put) => ({
    id: name + '_bar',
    pts: [
      [14, 380],
      [626, 380],
      [626, 660],
      [14, 660],
    ],
    at: (x) => clamp(Math.ceil((x - 40) / 57.5) / 10, name === 'bright' ? 0.2 : 0, 1),
    hint: (m, x, y, b) => `Set ${name === 'bright' ? 'brightness' : 'volume'} to ${pct(b.at(x))}`,
    act: (m, x, y, b) => put(b.at(x)),
  });
  const nudge = (id, x, ic, label, hint, act) => ({ id, pts: rect(x, 716, 190, 158), ic, label, hint, act });

  // ---------- Buttons on each page ----------
  const HOME = [
    {
      id: 'vehicle',
      pts: [
        [20, 104],
        [620, 104],
        [620, 394],
        [470, 394],
        [426, 464],
        [214, 464],
        [170, 394],
        [20, 394],
      ],
      name: 'Vehicle',
    },
    {
      id: 'drive',
      pts: midHex(480),
      name: 'Drive mode',
      val: (m) => (DRIVE_MODES.find((d) => d.id === m.driveMode) ?? DRIVE_MODES[0]).label,
      tint: (m) => themeOf(m.driveMode).main,
      ic: () => 'drive',
    },
    {
      id: 'paint',
      pts: midHex(692),
      name: 'Paint',
      val: (m) => paintOf(m.paint).name,
      tint: (m) => rgba(mix(m.paintColor, '#ffffff', 0.5)),
      ic: () => 'paint',
    },
    {
      id: 'ambient',
      pts: sideHex(410, -1),
      name: 'Ambient',
      val: (m) => (m.ambient ? 'On' : 'Off'),
      tint: (m) => (m.ambient ? m.ambientColor : '#6b7980'),
      ic: () => 'ambient',
    },
    {
      id: 'room',
      pts: sideHex(602, -1),
      name: 'Showroom',
      val: (m) => (m.mood === 'night' ? 'Night' : 'Day'),
      tint: (m) => (m.mood === 'night' ? '#8fb6ff' : '#ffd27a'),
      ic: (m) => (m.mood === 'night' ? 'moon' : 'sun'),
    },
    {
      id: 'sound',
      pts: sideHex(410, 1),
      name: 'Sound',
      val: (m) => (m.muted ? 'Muted' : pct(m.volume)),
      tint: () => C.teal,
      ic: (m) => (m.muted ? 'mute' : 'sound'),
    },
    {
      id: 'bright',
      pts: sideHex(602, 1),
      name: 'Brightness',
      val: (m) => pct(m.bright),
      tint: () => C.teal,
      ic: () => 'brightness',
    },
  ].map((b) => ({ ...b, hint: () => `Open ${b.name}`, act: () => go(b.id) }));
  const doorBtn = (s, x) => ({
    id: 'door' + s,
    pts: rect(x, 412, 126, 176),
    ic: 'door',
    flip: s === 'R',
    label: s === 'L' ? 'Left door' : 'Right door',
    on: (m) => m['door' + s],
    val: (m) => (m['door' + s] ? 'Open' : 'Closed'),
    hint: (m) => `${m['door' + s] ? 'Close' : 'Open'} the ${s === 'L' ? 'left' : 'right'} door`,
    act: () => state.toggle('door' + s),
  });
  const NEXT = { off: 'drl', drl: 'low', low: 'off' };
  const VEHICLE = [
    {
      id: 'lights',
      pts: rect(14, 122, 126, 176),
      ic: 'low',
      label: 'Lights',
      on: (m) => m.headlights !== 'off',
      val: (m) => LIGHT[m.headlights].label,
      hint: (m) =>
        ({ off: 'Turn off all lights', drl: 'Turn on daytime running lights', low: 'Turn on low beams' })[
          NEXT[m.headlights]
        ],
      act: () => set('headlights', NEXT[get('headlights')]),
    },
    {
      id: 'hazard',
      pts: rect(500, 122, 126, 176),
      ic: 'hazard',
      label: 'Hazard',
      on: (m) => m.hazard,
      val: (m) => (m.hazard ? 'On' : 'Off'),
      hint: (m) => (m.hazard ? 'Turn off hazard lights' : 'Turn on hazard lights'),
      act: () => state.toggle('hazard'),
    },
    doorBtn('L', 14),
    doorBtn('R', 500),
    {
      id: 'doors',
      pts: rect(14, 702, 126, 176),
      ic: 'doors',
      label: 'Doors',
      on: (m) => m.doorL && m.doorR,
      val: (m) => (m.doorL && m.doorR ? 'Open' : m.doorL || m.doorR ? 'One open' : 'Closed'),
      hint: (m) => (m.doorL || m.doorR ? 'Close all doors' : 'Open both doors'),
      act: () => {
        const v = !(get('doorL') || get('doorR'));
        set('doorL', v);
        set('doorR', v);
      },
    },
    {
      id: 'wing',
      pts: rect(500, 702, 126, 176),
      ic: 'wing',
      label: 'Wing',
      on: (m) => m.wing,
      val: (m) => (m.wing ? 'Up' : 'Down'),
      hint: (m) => (m.wing ? 'Lower the wing' : 'Raise the wing'),
      act: () => state.toggle('wing'),
    },
    // Tapping the matching area of the car itself works too
    {
      id: 'car_front',
      ghost: 'lights',
      pts: [
        [200, 205],
        [440, 205],
        [440, 330],
        [200, 330],
      ],
    },
    {
      id: 'car_left',
      ghost: 'doorL',
      pts: [
        [156, 362],
        [270, 362],
        [270, 540],
        [156, 540],
      ],
    },
    {
      id: 'car_right',
      ghost: 'doorR',
      pts: [
        [370, 362],
        [484, 362],
        [484, 540],
        [370, 540],
      ],
    },
    {
      id: 'car_wing',
      ghost: 'wing',
      pts: [
        [200, 640],
        [440, 640],
        [440, 780],
        [200, 780],
      ],
    },
  ];
  for (const b of VEHICLE)
    if (b.ghost) {
      const t = VEHICLE.find((x) => x.id === b.ghost);
      b.hint = t.hint;
      b.act = t.act;
    }
  const DRIVE = [
    ...DRIVE_MODES.map((d, i) => ({
      id: 'mode_' + d.id,
      mode: d,
      pts: cutPts(14, 112 + i * 135, 612, 124, [26, 0, 26, 0]),
      hint: (m) => (m.driveMode === d.id ? `Current mode: ${d.label}` : `Switch to ${d.label} mode`),
      act: () => set('driveMode', d.id),
    })),
    ...EV_MODES.map((d, i) => ({
      id: 'ev_' + d.id,
      ev: d,
      pts: cutPts(14 + i * 208, 706, 196, 172, [22, 0, 22, 0]),
      hint: (m) => (m.evMode === d.id ? `Current hybrid mode: ${d.label}` : `Hybrid mode: ${d.label}`),
      act: () => set('evMode', d.id),
    })),
  ];
  const ring = (i) => {
    const a = -Math.PI / 2 + (i * Math.PI) / 3;
    return [320 + Math.cos(a) * 196, 512 + Math.sin(a) * 196];
  };
  const hexa = (x, y, w = 212, h = 184) => [
    [x - w / 4, y - h / 2],
    [x + w / 4, y - h / 2],
    [x + w / 2, y],
    [x + w / 4, y + h / 2],
    [x - w / 4, y + h / 2],
    [x - w / 2, y],
  ];
  const AMBIENT = [
    {
      id: 'ambient_on',
      pts: hexa(320, 512),
      hint: (m) => (m.ambient ? 'Turn off ambient light' : 'Turn on ambient light'),
      act: () => state.toggle('ambient'),
    },
    ...AMBIENT_COLORS.slice(0, 6).map((c, i) => ({
      id: 'ambient_' + i,
      color: c,
      pts: hexa(...ring(i)),
      at: ring(i),
      hint: (m) =>
        m.ambientColor === c && m.ambient
          ? `Current color: ${colorName(c)}`
          : `Change ambient light to ${colorName(c)}`,
      act: () => {
        set('ambientColor', c);
        set('ambient', true);
      },
    })),
  ];
  const PAINT = PAINTS.slice(0, 6).map((p, i) => {
    const x = 114 + (i % 3) * 206;
    const y = 516 + Math.floor(i / 3) * 206 + (i % 3 === 1 ? 24 : 0);
    return {
      id: 'paint_' + p.id,
      paint: p,
      at: [x, y],
      pts: hexa(x, y, 214, 192),
      hint: (m) => (m.paint === p.id ? `Current paint: ${p.name}` : `Change paint to ${p.name}`),
      act: () => set('paint', p.id),
    };
  });
  const ROOM = [
    ['day', 'Day', 14],
    ['night', 'Night', 328],
  ].map(([id, name, x]) => ({
    id: 'mood_' + id,
    mood: id,
    name,
    x,
    pts: cutPts(x, 128, 298, 560, [36, 0, 36, 0]),
    hint: (m) =>
      m.mood === id ? `Already set to ${name.toLowerCase()}` : `Switch the showroom to ${name.toLowerCase()}`,
    act: () => set('mood', id),
  }));
  const vol = (v) => {
    set('volume', tenth(clamp(v)));
    if (v > 0) set('muted', false);
  };
  const SOUND = [
    slider('sound', null, vol),
    nudge(
      'vol_down',
      14,
      'minus',
      'Quieter',
      (m) => (m.volume <= 0 ? 'Volume is at minimum' : 'Turn the volume down'),
      () => vol(get('volume') - 0.1),
    ),
    {
      ...nudge(
        'vol_mute',
        225,
        null,
        null,
        (m) => (m.muted ? 'Unmute' : 'Mute'),
        () => state.toggle('muted'),
      ),
      mute: true,
    },
    nudge(
      'vol_up',
      436,
      'plus',
      'Louder',
      (m) => (m.volume >= 1 ? 'Volume is at maximum' : 'Turn the volume up'),
      () => vol(get('volume') + 0.1),
    ),
  ];
  const BRIGHT = [
    slider('bright', null, (v) => bright.set(v)),
    nudge(
      'bri_down',
      14,
      'minus',
      'Dimmer',
      (m) => (m.bright <= 0.2 ? 'Screens are at their dimmest' : 'Dim the screens'),
      () => bright.set(tenth(bright.get() - 0.1)),
    ),
    nudge(
      'bri_reset',
      225,
      'check',
      'Default',
      () => 'Back to the default, 80%',
      () => bright.set(0.8),
    ),
    nudge(
      'bri_up',
      436,
      'plus',
      'Brighter',
      (m) => (m.bright >= 1 ? 'Screens are at their brightest' : 'Brighten the screens'),
      () => bright.set(tenth(bright.get() + 0.1)),
    ),
  ];
  const PAGES = {
    home: HOME,
    vehicle: VEHICLE,
    drive: DRIVE,
    ambient: AMBIENT,
    paint: PAINT,
    room: ROOM,
    sound: SOUND,
    bright: BRIGHT,
  };
  const TITLE = {
    vehicle: 'Vehicle',
    drive: 'Drive mode',
    ambient: 'Ambient',
    paint: 'Paint',
    room: 'Showroom',
    sound: 'Sound',
    bright: 'Brightness',
  };
  const WAKE = [
    {
      id: 'wake',
      pts: [
        [0, 0],
        [W, 0],
        [W, H],
        [0, H],
      ],
      hint: () => 'Tap to open the menu',
      act: () => go('home'),
    },
  ];
  const list = () => [...PAGES[page], ...BAR];
  const find = (x, y, l = list()) => l.find((b) => inside(b.pts, x, y)) ?? null;

  // ---------- Drawing buttons ----------
  const isHover = (b) => hover === b.id;
  const flash = (b) => (press?.id === b.id ? 1 - seg(now, press.t, press.t + 0.28) : 0);
  function plate(g, b, { sel = false, tint = C.teal, fill = ['#3a3e44', '#23262b', '#15171a'] } = {}) {
    const f = flash(b);
    const hot = isHover(b);
    trace(g, b.pts);
    let y0 = 1e9;
    let y1 = -1e9;
    for (const [, y] of b.pts) {
      y0 = Math.min(y0, y);
      y1 = Math.max(y1, y);
    }
    g.fillStyle = sel
      ? vgrad(g, y0, y1, rgba(mix(tint, '#101418', 0.45)), rgba(mix(tint, '#0b0e11', 0.78)))
      : vgrad(g, y0, y1, ...fill);
    g.fill();
    if (f > 0) {
      g.fillStyle = rgba(tint, 0.6 * f);
      g.fill();
    }
    g.lineWidth = sel || hot ? 3.5 : 2;
    g.strokeStyle = sel ? tint : hot ? '#eafcfb' : 'rgba(210,228,234,.20)';
    g.stroke();
  }
  const accent = (g, pts, c = C.teal) => {
    trace(g, pts, false);
    g.lineWidth = 5;
    g.lineJoin = 'miter';
    g.strokeStyle = c;
    g.stroke();
  };
  const backdrop = layer(W, H, (g) => {
    g.fillStyle = vgrad(g, 0, H, '#04080b', '#06090c', '#030506');
    g.fillRect(0, 0, W, H);
    honeycomb(g, W, H, {
      r: 15,
      tex: themeOf('strada').tex,
      mask: (x, y) =>
        0.34 * Math.max(0, 1 - Math.hypot((x - 640) / 420, (y - 120) / 520)) +
        0.3 * Math.max(0, 1 - Math.hypot(x / 380, (y - 860) / 460)),
    });
  });

  function frame(g, m) {
    // Top bar and bottom bar
    const title = TITLE[page];
    const mode = DRIVE_MODES.find((d) => d.id === m.driveMode) ?? DRIVE_MODES[0];
    const tint = themeOf(m.driveMode).main;
    g.lineWidth = 2;
    g.strokeStyle = C.line;
    trace(
      g,
      [
        [14, 90],
        [150, 90],
        [176, 62],
      ],
      false,
    );
    g.stroke();
    trace(
      g,
      [
        [626, 90],
        [490, 90],
        [464, 62],
      ],
      false,
    );
    g.stroke();
    trace(
      g,
      [
        [178, 18],
        [214, 88],
        [426, 88],
        [462, 18],
      ],
      false,
    );
    g.lineWidth = 4;
    g.strokeStyle = '#dfeaed';
    g.stroke();
    title
      ? text(g, title, 320, 68, { size: 44, align: 'center', max: 206 })
      : glyphs(g, m.clock, 320, 66, 38, { align: 'center', w: 0.14 });
    if (title) glyphs(g, m.clock, 24, 66, 30, { w: 0.14, color: C.sub });
    else {
      icon(g, LIGHT[m.headlights].icon, 46, 54, 44, m.headlights === 'off' ? C.dim : C.green, 2.2);
      if (m.doorL || m.doorR) icon(g, 'doors', 104, 54, 40, '#ff6a5c', 2.2);
      else if (m.hazard) icon(g, 'hazard', 104, 54, 40, '#ff6a5c', 2.2);
    }
    glyphs(g, mode.name, 614, 66, 26, { align: 'right', w: 0.16, color: tint, slant: 0.12 });
    // Bottom bar
    for (const b of BAR)
      if (b.id !== 'nav_home' || page !== 'home') {
        const f = flash(b);
        const hot = isHover(b);
        if (f || hot) {
          trace(g, b.pts);
          g.fillStyle = f ? rgba(C.teal, 0.5 * f) : 'rgba(255,255,255,.08)';
          g.fill();
        }
      }
    g.lineWidth = 2;
    g.strokeStyle = C.line;
    trace(
      g,
      [
        [14, 922],
        [176, 922],
        [206, 954],
      ],
      false,
    );
    g.stroke();
    trace(
      g,
      [
        [626, 922],
        [464, 922],
        [434, 954],
      ],
      false,
    );
    g.stroke();
    trace(
      g,
      [
        [194, 1012],
        [230, 908],
        [410, 908],
        [446, 1012],
      ],
      false,
    );
    g.lineWidth = 3;
    g.strokeStyle = '#cfdde1';
    g.stroke();
    accent(g, [
      [228, 908],
      [412, 908],
    ]);
    icon(g, m.headlights === 'low' ? 'low' : 'drl', 96, 976, 64, m.headlights === 'low' ? C.green : '#e6eff2', 2.1);
    icon(g, 'home', 320, 966, 66, page === 'home' ? C.teal : '#fff', 2.3);
    icon(g, m.muted ? 'mute' : 'sound', 544, 976, 64, m.muted ? '#ff7a6e' : '#e6eff2', 2.1);
  }

  // ---------- Car picture: three-quarter view + teal sky, in day and night versions ----------
  const sky = (night) =>
    sprite('sky' + night, 600, 300, 'k', (g) => {
      g.fillStyle = night
        ? vgrad(g, 0, 190, '#030a18', '#0a2742', '#1b5570')
        : vgrad(g, 0, 190, '#0a4c78', '#1e86b4', '#86d2de');
      g.fillRect(0, 0, 600, 190);
      for (let i = 0; i < 9; i++) {
        const x = ((i * 157) % 640) - 40;
        const y = 18 + ((i * 37) % 80);
        const w = 110 + ((i * 53) % 130);
        const c = g.createRadialGradient(0, 0, 4, 0, 0, w);
        c.addColorStop(0, night ? 'rgba(120,170,200,.10)' : 'rgba(235,250,255,.34)');
        c.addColorStop(1, 'rgba(235,250,255,0)');
        g.save();
        g.translate(x, y);
        g.scale(1, 0.13);
        g.fillStyle = c;
        g.fillRect(-w, -w, w * 2, w * 2);
        g.restore();
      }
      for (let i = 0; i < 26; i++) {
        const x = i * 24 - 6;
        const h = 14 + (Math.sin(i * 5.3) * 0.5 + 0.5) ** 2 * 66;
        const w = 15 + ((i * 7) % 12);
        g.fillStyle = night ? 'rgba(6,26,44,.85)' : 'rgba(18,92,128,.42)';
        g.fillRect(x, 172 - h, w, h + 6);
        if (night) {
          g.fillStyle = 'rgba(255,214,140,.55)';
          for (let k = 0; k < 4; k++)
            if ((i * 3 + k * 5) % 7 < 3) g.fillRect(x + 3 + (k % 2) * 7, 178 - h + 6 + k * 9, 2.4, 3.2);
        }
      }
      g.fillStyle = night
        ? vgrad(g, 172, 300, '#0d3a4c', '#08222e', '#04121a')
        : vgrad(g, 172, 300, '#2f97a8', '#17808c', '#0c5862');
      g.fillRect(0, 172, 600, 128);
      g.strokeStyle = night ? 'rgba(120,220,220,.10)' : 'rgba(220,255,255,.16)';
      g.lineWidth = 1.5;
      for (let i = -9; i <= 9; i++) {
        g.beginPath();
        g.moveTo(300 + i * 34, 172);
        g.lineTo(300 + i * 150, 300);
        g.stroke();
      }
      for (const y of [184, 202, 230, 270]) {
        g.beginPath();
        g.moveTo(0, y);
        g.lineTo(600, y);
        g.stroke();
      }
    });
  // A raised door is much higher than the roof; pull back a bit so it fits
  const heroView = (m, k, cx, cy) => {
    const a = ease(Math.max(m.dl, m.dr));
    return perspective([4.1, 1.3, 5.5], [0, 0.47, 0.05], k * (1 - 0.16 * a), cx, cy + k * 0.042 * a);
  };
  const hero = (g, m, x, y) =>
    g.drawImage(
      sprite('hero', 600, 300, carKey(m) + m.mood, (q) => {
        q.drawImage(sky(m.mood === 'night'), 0, 0);
        const sh = q.createRadialGradient(0, 0, 10, 0, 0, 260);
        sh.addColorStop(0, 'rgba(0,14,20,.85)');
        sh.addColorStop(0.6, 'rgba(0,14,20,.5)');
        sh.addColorStop(1, 'rgba(0,14,20,0)');
        q.save();
        q.translate(300, 232);
        q.scale(1.04, 0.17);
        q.fillStyle = sh;
        q.fillRect(-260, -260, 520, 520);
        q.restore();
        (painter.hero ??= carPainter(600, 300))(
          q,
          heroView(m, 740, 300, 158),
          carOpts(m),
          heroView(SHUT_DOORS, 740, 300, 158),
        );
      }),
      x,
      y,
    );

  // ---------- Page contents ----------
  const label = (g, s, x, y, size = 32, color = C.ink, max) => text(g, s, x, y, { size, align: 'center', color, max });
  const mids = (b) => {
    let x0 = 1e9;
    let x1 = -1e9;
    let y0 = 1e9;
    let y1 = -1e9;
    for (const [x, y] of b.pts) {
      x0 = Math.min(x0, x);
      x1 = Math.max(x1, x);
      y0 = Math.min(y0, y);
      y1 = Math.max(y1, y);
    }
    return [(x0 + x1) / 2, (y0 + y1) / 2, y0, y1];
  };
  function tile(g, b, m, o = {}) {
    // Square button with icon, name and status
    const [x, , y0] = mids(b);
    const on = b.on?.(m);
    plate(g, b, { sel: on, tint: o.tint });
    g.save();
    if (b.flip) {
      g.translate(x * 2, 0);
      g.scale(-1, 1);
    }
    icon(g, b.ic, x, y0 + 56, 66, on ? '#fff' : '#dfe9ec', 2);
    g.restore();
    label(g, b.label, x, y0 + 125, 35, '#fff', 116);
    if (b.val) label(g, b.val(m), x, y0 + 163, 31, on ? '#c9fff8' : C.sub, 112);
  }
  const DRAW = {
    home(g, m) {
      const [v, ...rest] = HOME;
      g.save();
      trace(g, [
        [20, 104],
        [620, 104],
        [620, 394],
        [20, 394],
      ]);
      g.clip();
      hero(g, m, 20, 98);
      g.fillStyle = vgrad(g, 300, 394, 'rgba(4,9,12,0)', 'rgba(4,9,12,.55)');
      g.fillRect(20, 300, 600, 94);
      g.restore();
      const f = flash(v);
      if (f || isHover(v)) {
        trace(g, v.pts);
        if (f) {
          g.fillStyle = rgba(C.teal, 0.35 * f);
          g.fill();
        }
        g.lineWidth = 3.5;
        g.strokeStyle = '#eafcfb';
        g.stroke();
      }
      trace(g, [
        [170, 394],
        [470, 394],
        [426, 464],
        [214, 464],
      ]);
      g.fillStyle = vgrad(g, 394, 464, '#59636c', '#363d44');
      g.fill();
      label(g, 'Vehicle', 320, 446, 46);
      accent(g, [
        [14, 399],
        [168, 399],
        [202, 460],
      ]);
      accent(g, [
        [626, 399],
        [472, 399],
        [438, 460],
      ]);
      accent(g, [
        [14, 593],
        [128, 593],
      ]);
      accent(g, [
        [626, 593],
        [512, 593],
      ]);
      accent(g, [
        [14, 787],
        [168, 787],
        [202, 726],
      ]);
      accent(g, [
        [626, 787],
        [472, 787],
        [438, 726],
      ]);
      for (const b of rest) {
        const side = b.pts.length === 5;
        const x = side ? (b.pts[0][0] < 320 ? 95 : 545) : 320;
        const y = b.pts[0][1];
        const tint = b.tint(m);
        plate(g, b, { tint: C.teal });
        icon(
          g,
          b.ic(m),
          x,
          y + (side ? 44 : 52),
          side ? 66 : 80,
          tint.startsWith('#') || tint.startsWith('rgba') ? tint : '#fff',
          1.9,
        );
        label(g, b.name, x, y + (side ? 116 : 136), side ? 34 : 46, '#fff', side ? 146 : 230);
        label(g, b.val(m), x, y + (side ? 157 : 181), side ? 33 : 37, tint, side ? 138 : 190);
      }
    },
    vehicle(g, m) {
      const gr = g.createRadialGradient(320, 486, 40, 320, 486, 340);
      gr.addColorStop(0, 'rgba(37,150,145,.30)');
      gr.addColorStop(1, 'rgba(37,150,145,0)');
      g.fillStyle = gr;
      g.fillRect(0, 100, W, 780);
      honeyMat(g);
      g.drawImage(
        sprite('top', 420, 640, carKey(m), (q) =>
          (painter.top ??= carPainter(420, 640))(q, topView(210, 320, 110), carOpts(m, { warn: true })),
        ),
        110,
        166,
      );
      const lead = (pts, on) => {
        trace(g, pts, false);
        g.lineWidth = 2;
        g.strokeStyle = on ? C.teal : 'rgba(190,215,222,.45)';
        g.stroke();
        const [x, y] = pts.at(-1);
        g.beginPath();
        g.arc(x, y, 5, 0, 7);
        g.fillStyle = on ? C.teal : '#cfe0e5';
        g.fill();
      };
      lead(
        [
          [140, 210],
          [176, 210],
          [226, 258],
        ],
        m.headlights !== 'off',
      );
      lead(
        [
          [500, 210],
          [464, 210],
          [414, 258],
        ],
        m.hazard,
      );
      if (!m.doorL)
        lead(
          [
            [140, 500],
            [170, 500],
            [212, 476],
          ],
          false,
        );
      if (!m.doorR)
        lead(
          [
            [500, 500],
            [470, 500],
            [428, 476],
          ],
          false,
        );
      lead(
        [
          [500, 790],
          [458, 790],
          [402, 728],
        ],
        m.wing,
      );
      for (const b of VEHICLE)
        if (!b.ghost) tile(g, b, m, { tint: b.id === 'hazard' ? '#ff5a4a' : /door/.test(b.id) ? '#ff5a4a' : C.teal });
        else if (isHover(b)) {
          trace(g, b.pts);
          g.lineWidth = 2;
          g.strokeStyle = 'rgba(234,252,251,.55)';
          g.stroke();
        }
      label(
        g,
        m.doorL && m.doorR ? 'Doors open' : m.doorL || m.doorR ? 'Door open' : 'Doors closed',
        320,
        852,
        40,
        m.doorL || m.doorR ? '#ff9a90' : C.sub,
      );
    },
    drive(g, m) {
      for (const b of DRIVE) {
        const [x, , y0] = mids(b);
        if (b.mode) {
          const d = b.mode;
          const on = m.driveMode === d.id;
          const th = themeOf(d.id);
          plate(g, b, { sel: on, tint: th.main });
          trace(g, [
            [14 + 26, y0],
            [58, y0],
            [40, y0 + 124],
            [14, y0 + 124],
            [14, y0 + 26],
          ]);
          g.fillStyle = th.main;
          g.globalAlpha *= on ? 1 : 0.55;
          g.fill();
          g.globalAlpha /= on ? 1 : 0.55;
          const twoLines = d.label.toUpperCase() !== d.name;
          text(g, d.label, 84, y0 + (twoLines ? 60 : 79), { size: 50 });
          if (twoLines) glyphs(g, d.name, 86, y0 + 104, 28, { slant: 0.12, w: 0.15, color: on ? '#fff' : C.sub });
          mini(g, d.id, 500, y0 + 62, th.main, on);
        } else {
          const on = m.evMode === b.ev.id;
          plate(g, b, { sel: on });
          icon(
            g,
            { recharge: 'bolt', hybrid: 'engine', performance: 'power' }[b.ev.id] ?? 'bolt',
            x,
            y0 + 56,
            64,
            on ? '#fff' : '#dfe9ec',
            2,
          );
          label(g, b.ev.label, x, y0 + 128, 44);
          glyphs(g, b.ev.name, x, y0 + 157, 17, { align: 'center', w: 0.16, gap: 0.16, color: on ? '#c9fff8' : C.sub });
        }
      }
      text(g, 'Hybrid system', 18, 693, { size: 36, color: C.sub });
    },
    ambient(g, m) {
      const c = m.ambientColor;
      const on = m.ambient;
      g.save();
      g.beginPath();
      g.moveTo(40, 176);
      g.bezierCurveTo(190, 118, 450, 118, 600, 176);
      g.lineCap = 'round';
      if (on) glow(g, c, 12, 1.6);
      else {
        g.lineWidth = 10;
        g.strokeStyle = '#2b3338';
        g.stroke();
      }
      g.restore();
      if (on) {
        const gr = g.createRadialGradient(320, 150, 10, 320, 150, 330);
        gr.addColorStop(0, rgba(c, 0.3));
        gr.addColorStop(1, rgba(c, 0));
        g.fillStyle = gr;
        g.fillRect(0, 100, W, 260);
      }
      for (const b of AMBIENT) {
        if (b.color) {
          const sel = on && c === b.color;
          const [x, y] = b.at;
          plate(g, b, {
            sel,
            tint: b.color,
            fill: [rgba(mix(b.color, '#22262a', 0.52)), rgba(mix(b.color, '#14171a', 0.82))],
          });
          g.beginPath();
          g.arc(x, y - 14, 34, 0, 7);
          g.fillStyle = b.color;
          g.globalAlpha *= on || sel ? 1 : 0.6;
          g.fill();
          g.globalAlpha /= on || sel ? 1 : 0.6;
          if (sel) icon(g, 'check', x, y - 14, 44, '#0b0f12', 3);
          label(g, colorName(b.color), x, y + 65, 39);
        } else {
          plate(g, b, { sel: on, tint: c });
          icon(g, 'power', 320, 488, 74, on ? '#fff' : C.sub, 2.1);
          label(g, on ? 'On' : 'Off', 320, 571, 41, on ? '#fff' : C.sub);
        }
      }
      label(g, on ? `Current: ${colorName(c)}` : 'Off - tap a color to turn it on', 320, 876, 38, C.sub, 604);
    },
    paint(g, m) {
      g.save();
      trace(g, [
        [20, 104],
        [620, 104],
        [620, 392],
        [20, 392],
      ]);
      g.clip();
      hero(g, m, 20, 98);
      g.restore();
      for (const b of PAINT) {
        const p = b.paint;
        const sel = m.paint === p.id;
        const [x, y] = b.at;
        const f = flash(b);
        trace(g, b.pts);
        g.fillStyle = vgrad(
          g,
          y - 96,
          y + 96,
          rgba(mix(p.color, '#ffffff', 0.42)),
          rgba(mix(p.color, '#ffffff', 0.06)),
          rgba(mix(p.color, '#000000', 0.45)),
        );
        g.fill();
        g.save();
        g.clip();
        g.fillStyle = 'rgba(255,255,255,.16)';
        trace(g, [
          [x - 120, y - 40],
          [x + 120, y - 96],
          [x + 120, y - 60],
          [x - 120, y - 2],
        ]);
        g.fill();
        g.fillStyle = 'rgba(4,8,10,.72)';
        g.fillRect(x - 120, y + 20, 240, 84);
        if (f) {
          g.fillStyle = `rgba(255,255,255,${0.5 * f})`;
          g.fillRect(x - 120, y - 100, 240, 200);
        }
        g.restore();
        trace(g, b.pts);
        g.lineWidth = sel ? 5 : isHover(b) ? 4 : 2;
        g.strokeStyle = sel ? '#ffffff' : isHover(b) ? '#cfeeee' : 'rgba(230,242,245,.28)';
        g.stroke();
        if (sel) {
          g.beginPath();
          g.arc(x, y - 22, 27, 0, 7);
          g.fillStyle = 'rgba(4,10,12,.8)';
          g.fill();
          icon(g, 'check', x, y - 22, 34, '#fff', 3);
        }
        p.name.split(' ').forEach((word, i) => label(g, word, x, y + 51 + i * 31, 31, '#fff', 150 - i * 26));
      }
    },
    room(g, m) {
      for (const b of ROOM) {
        const night = b.mood === 'night';
        const sel = m.mood === b.mood;
        const f = flash(b);
        const cx = b.x + 149;
        g.save();
        trace(g, b.pts);
        g.clip();
        g.fillStyle = night
          ? vgrad(g, 128, 688, '#050a18', '#0c1a30', '#070b12')
          : vgrad(g, 128, 688, '#dfeaf0', '#a9bcc6', '#5d6d76');
        g.fillRect(b.x, 128, 298, 560);
        for (const x of [-1, 0, 1]) {
          g.fillStyle = night ? 'rgba(150,190,255,.16)' : 'rgba(255,255,255,.9)';
          trace(g, [
            [cx + x * 84 - 24, 128],
            [cx + x * 84 + 24, 128],
            [cx + x * 62 + 13, 214],
            [cx + x * 62 - 13, 214],
          ]);
          g.fill();
        }
        const pool = g.createRadialGradient(cx, 496, 10, cx, 496, 170);
        pool.addColorStop(0, night ? 'rgba(120,170,255,.30)' : 'rgba(255,255,255,.75)');
        pool.addColorStop(1, 'rgba(255,255,255,0)');
        g.fillStyle = pool;
        g.fillRect(b.x, 330, 298, 300);
        g.restore();
        g.save();
        trace(g, b.pts);
        g.clip();
        drawCar(g, sideView(cx, 512, 53), { paint: m.paintColor, lights: night ? 'low' : 'drl', wing: m.wingK });
        if (f) {
          g.fillStyle = rgba(C.teal, 0.5 * f);
          g.fillRect(b.x, 128, 298, 560);
        }
        g.fillStyle = 'rgba(4,8,11,.74)';
        g.fillRect(b.x, 584, 298, 104);
        g.restore();
        icon(g, night ? 'moon' : 'sun', cx, 306, 104, night ? '#bcd3ff' : '#e08a00', 1.7);
        label(g, b.name, cx, 656, 56);
        trace(g, b.pts);
        g.lineWidth = sel ? 6 : isHover(b) ? 4 : 2;
        g.strokeStyle = sel ? C.teal : isHover(b) ? '#eafcfb' : C.hair;
        g.stroke();
        if (sel) {
          g.beginPath();
          g.arc(b.x + 252, 180, 27, 0, 7);
          g.fillStyle = C.teal;
          g.fill();
          icon(g, 'check', b.x + 252, 180, 34, '#04201d', 3);
        }
      }
      label(g, 'Changes the whole showroom', 320, 772, 42);
      label(g, 'The screens dim a little at night', 320, 832, 38, C.sub, 604);
    },
    sound: (g, m) => level(g, m, SOUND, m.muted ? 0 : m.volume, m.muted ? 'Muted' : null, m.muted ? 'mute' : 'sound'),
    bright: (g, m) => level(g, m, BRIGHT, m.bright, null, 'brightness'),
  };
  // Miniature of the driver display layout for each mode, so the user knows before tapping what the display will look
  // like
  function mini(g, id, x, y, c, on) {
    g.save();
    g.translate(x, y);
    g.globalAlpha *= on ? 1 : 0.75;
    g.lineWidth = 3;
    g.strokeStyle = 'rgba(214,232,236,.45)';
    trace(g, cutPts(-84, -40, 168, 80, [14, 14, 0, 0]));
    g.stroke();
    g.strokeStyle = c;
    g.fillStyle = c;
    g.lineCap = 'round';
    if (id === 'citta') {
      for (let i = 0; i < 5; i++) {
        g.globalAlpha = (on ? 1 : 0.75) * (i < 3 ? 1 : 0.3);
        g.fillRect(-42 + i * 18, -14, 12, 28);
      }
    } else if (id === 'strada') {
      g.lineWidth = 5;
      g.beginPath();
      g.arc(0, 4, 27, Math.PI * 0.78, Math.PI * 1.75);
      g.stroke();
      g.fillRect(-4, -4, 8, 16);
    } else if (id === 'sport') {
      g.lineWidth = 9;
      g.lineCap = 'butt';
      g.beginPath();
      g.arc(0, 62, 84, Math.PI * 1.5 - 0.72, Math.PI * 1.5 + 0.5);
      g.stroke();
      g.fillRect(-5, 4, 10, 22);
    } else {
      for (let i = 0; i < 12; i++) {
        const k = 8 + i * 1.7;
        g.globalAlpha = (on ? 1 : 0.75) * (i < 9 ? 1 : 0.3);
        g.fillRect(-62 + i * 10.6, 2 - k, 7, k);
      }
      g.globalAlpha = on ? 1 : 0.75;
      g.fillRect(-7, 12, 14, 18);
    }
    g.restore();
  }
  function honeyMat(g) {
    g.save();
    g.globalAlpha *= 0.5;
    g.drawImage(
      sprite('mat', 420, 700, 'k', (q) =>
        honeycomb(q, 420, 700, {
          r: 15,
          tex: [24, 120, 116],
          mask: (x, y) => 0.8 * Math.max(0, 1 - Math.hypot((x - 210) / 230, (y - 350) / 400)),
        }),
      ),
      110,
      140,
    );
    g.restore();
  }
  function level(g, m, btns, v, word, ic) {
    icon(g, ic, 118, 242, 104, word ? '#ff7a6e' : C.teal, 1.9);
    if (word) text(g, word, 200, 282, { size: 92 });
    else {
      const w = glyphs(g, Math.round(v * 100), 212, 290, 108, { w: 0.16 });
      text(g, '%', 212 + w + 16, 290, { size: 74, color: C.sub });
    }
    const bar = btns[0];
    const f = flash(bar);
    const aim = isHover(bar) ? hoverX : null;
    LEVELS.forEach((l, i) => {
      trace(g, l.pts);
      const on = v >= l.v - 0.001;
      g.fillStyle = on ? rgba(mix('#0f7f79', '#4ff0e0', i / 9)) : 'rgba(150,180,190,.15)';
      g.fill();
      if (aim != null && bar.at(aim) >= l.v - 0.001 && bar.at(aim) <= l.v + 0.001) {
        g.lineWidth = 3.5;
        g.strokeStyle = '#fff';
        g.stroke();
      }
      if (f) {
        g.fillStyle = `rgba(255,255,255,${0.25 * f})`;
        g.fill();
      }
    });
    for (const b of btns.slice(1)) {
      const [x, , y0] = mids(b);
      const mute = b.mute;
      plate(g, b, { sel: mute && m.muted, tint: mute ? '#ff5a4a' : C.teal });
      icon(g, mute ? (m.muted ? 'sound' : 'mute') : b.ic, x, y0 + 58, 66, '#fff', 2.3);
      label(g, mute ? (m.muted ? 'Unmute' : 'Mute') : b.label, x, y0 + 132, 41, '#fff', 172);
    }
  }
  let hoverX = 0;

  // ---------- Welcome, boot ----------
  function welcome(g, m, a = 1) {
    g.save();
    g.globalAlpha = a;
    g.drawImage(backdrop, 0, 0);
    glyphs(g, m.clock, 320, 190, 92, { align: 'center', w: 0.13 });
    text(g, m.seat ? 'Welcome aboard' : 'Welcome', 320, 270, { size: 56, align: 'center', color: '#dcebee' });
    g.drawImage(
      sprite('welcome', 640, 340, carKey(m), (q) =>
        (painter.welcome ??= carPainter(640, 340))(
          q,
          heroView(m, 760, 320, 180),
          carOpts(m),
          heroView(SHUT_DOORS, 760, 320, 180),
        ),
      ),
      0,
      260,
    );
    glyphs(g, 'REVUELTO SV', 320, 648, 40, { align: 'center', slant: 0.2, w: 0.16, gap: 0.2 });
    trace(g, [
      [196, 716],
      [444, 716],
      [500, 790],
      [444, 864],
      [196, 864],
      [140, 790],
    ]);
    g.fillStyle = vgrad(g, 716, 864, '#17625e', '#0a2f2e');
    g.fill();
    g.lineWidth = 4;
    g.strokeStyle = C.teal;
    g.stroke();
    text(g, 'Tap to enter', 320, 811, { size: 60, align: 'center' });
    text(g, 'Works with the engine off', 320, 934, { size: 42, align: 'center', color: C.sub });
    g.restore();
  }
  function boot(g, m, t) {
    g.drawImage(backdrop, 0, 0);
    const a = seg(t, 0.1, 0.5) * (1 - seg(t, 1.0, 1.3));
    if (a > 0) {
      g.save();
      g.globalAlpha = a;
      drawLines(g, sideView(312, 520, 112), {
        prog: seg(t, 0.1, 0.95),
        doorL: m.dl,
        wing: m.wingK,
        width: 2.2,
        color: 'rgba(190,240,238,.95)',
      });
      glyphs(g, 'REVUELTO SV', 320, 630, 38, { align: 'center', slant: 0.2, w: 0.16, gap: 0.2 });
      g.restore();
    }
    const k = ease(seg(t, 1.1, 1.9));
    if (k > 0) {
      g.save();
      g.globalAlpha = k;
      g.translate(0, 40 * (1 - out(k)));
      body(g, m);
      g.restore();
    }
  }
  const body = (g, m) => {
    frame(g, m);
    DRAW[page](g, m);
  };

  return {
    get page() {
      return page;
    },
    go,
    buttons: (standby) => (standby ? WAKE : list()).map((b) => ({ id: b.id, pts: b.pts })),
    prep: [() => sky(false), () => sky(true)],
    hint(m, x, y, standby) {
      const b = standby ? WAKE[0] : find(x, y);
      const id = b && b.hint(m, x, y, b) ? b.id : null;
      const hx = b?.at && !b.color ? b.at.call?.(b, x) : 0;
      const moved = id !== hover || (id && b.id.endsWith('_bar') && hx !== b.at(hoverX));
      hover = id;
      hoverX = x;
      return { text: id ? b.hint(m, x, y, b) : null, moved };
    },
    leave() {
      const had = hover !== null;
      hover = null;
      return had;
    },
    tap(m, x, y, standby) {
      now = m.t;
      const b = standby ? WAKE[0] : find(x, y);
      if (!b || !b.hint(m, x, y, b)) return null;
      press = { id: b.id, t: now };
      b.act(m, x, y, b);
      return b.id;
    },
    busy: (t) => t - pageT < 0.3 || (press && t - press.t < 0.3),
    draw(g, m) {
      now = m.t;
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.globalAlpha = 1;
      if (m.power === 'off') {
        g.fillStyle = C.bg;
        g.fillRect(0, 0, W, H);
        return;
      }
      if (m.power === 'boot') return boot(g, m, m.powerT);
      const menu = m.power === 'on' || (m.power === 'standby' && m.menu);
      if (!menu) {
        const k = m.power === 'shutdown' ? ease(seg(m.powerT, 0.3, 1.1)) : 1;
        if (k < 1) {
          g.drawImage(backdrop, 0, 0);
          body(g, m);
          g.fillStyle = `rgba(2,4,7,${k})`;
          g.fillRect(0, 0, W, H);
        }
        welcome(g, m, k);
        return;
      }
      g.drawImage(backdrop, 0, 0);
      const k = ease(seg(now, pageT, pageT + 0.24));
      frame(g, m);
      g.save();
      g.globalAlpha = k;
      g.translate(0, 26 * (1 - k));
      DRAW[page](g, m);
      g.restore();
    },
  };
}
