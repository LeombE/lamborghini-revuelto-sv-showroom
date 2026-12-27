// All the text of the key reference. When changing keys, this is the only place to edit, apart from the keyboard
// drawing on the start screen, which is in index.html.
const MOUSE =
  '<path d="M8 1.2C4.2 1.2 2.2 4 2.2 7.4v5.2c0 3.6 2.2 6.2 5.8 6.2s5.8-2.6 5.8-6.2V7.4c0-3.4-2-6.2-5.8-6.2Z"/>';
const ICONS = {
  mouse: ['mouse', `${MOUSE}<path d="M8 4.500v3.500"/>`],
  left: ['left button', `<path d="M8 1.200C4.200 1.200 2.200 4 2.200 7.400V9H8Z" fill="currentColor"/>${MOUSE}`],
  wheel: ['wheel', `${MOUSE}<path d="M8 5v5" stroke-width="3"/>`],
};
const cap = (k) =>
  ICONS[k]
    ? `<kbd><svg viewBox="0 0 16 20" role="img" aria-label="${ICONS[k][0]}">${ICONS[k][1]}</svg></kbd>`
    : `<kbd>${k}</kbd>`;
// 'W A S D' -> four keycaps; mouse / left / wheel are drawn as mouse icons
export const caps = (keys) => keys.split(' ').map(cap).join('');

// Key bar at the bottom of the screen: lists only the keys that apply in the current state
export function barKeys(state, dragLook) {
  const mode = state.get('mode');
  const look = dragLook ? [['left', 'Hold and drag to look around']] : [];
  const help = [['H', 'All controls'], ...(dragLook ? [['Esc', 'Menu']] : [])];
  if (mode === 'walk')
    return [...look, ['W A S D', 'Move'], ['Shift', 'Walk fast'], ['C', 'Crouch'], ['V', 'Free camera'], ...help];
  if (mode === 'seated')
    return [
      ...look,
      ['W A S D', 'Lean'],
      ['wheel', 'Zoom'],
      ['C', 'Switch seats'],
      ['F', 'Get out'],
      ...(state.get('seat') === 'L' && state.get('engine') === 'on' ? [['Space', 'Throttle']] : []),
      ...help,
    ];
  if (mode === 'orbit')
    return [
      dragLook ? ['left', 'Hold and drag to orbit'] : ['mouse', 'Orbit the car'],
      ['W S', 'Closer, farther'],
      ['Q E', 'Up, down'],
      ['V', state.get('seat') ? 'Back to the seat' : 'Back to the floor'],
      ...help,
    ];
  return [];
}

// Full reference, grouped by when the keys are used
export const HELP = [
  [
    'On foot',
    [
      ['mouse', 'Look around'],
      ['W A S D', 'Move'],
      ['Shift', 'Walk fast'],
      ['C', 'Crouch'],
    ],
  ],
  [
    'In the car',
    [
      ['W A S D', 'Lean in for a closer look'],
      ['C', 'Switch seats'],
      ['F', 'Get out'],
      ['Space', 'Throttle, engine running'],
      ['B', 'Brake'],
    ],
  ],
  [
    'Free camera',
    [
      ['V', 'Enter, leave'],
      ['A D', 'Orbit the car'],
      ['W S', 'Closer, farther'],
      ['Q E', 'Up, down'],
    ],
  ],
  [
    'Anytime',
    [
      ['E left', 'Use what you point at'],
      ['wheel', 'Zoom in, out'],
      ['H', 'Controls'],
      ['Esc', 'Menu'],
    ],
  ],
  [
    'Car and lighting',
    [
      ['1–6', 'Paint colors'],
      ['L', 'Headlights'],
      ['N', 'Day, night'],
      ['M', 'Mute'],
    ],
  ],
];
export const helpHtml = () =>
  HELP.map(
    ([title, rows]) =>
      `<section>
        <h3>${title}</h3>
        <dl>${rows.map(([k, t]) => `<dt>${caps(k)}</dt><dd>${t}</dd>`).join('')}</dl>
      </section>`,
  ).join('');
