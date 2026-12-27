// The silver-gray panel at the bottom. The start screen, menu, key reference, credits and error page are all different
// "views" of it, shown one at a time.
import { PAINTS, QUALITY } from '../config.js';
import { helpHtml } from './keys.js';

const radios = (name, list) =>
  list.map(([v, t]) => `<label><input type="radio" name="${name}" value="${v}"><span>${t}</span></label>`).join('');
// Brightness and sensitivity are multipliers; their sliders are logarithmic, so the midpoint is exactly the default
const FADERS = {
  exposure: {
    label: 'Brightness',
    min: -1,
    max: 1,
    step: 0.05,
    mid: true,
    to: (x) => 2 ** x,
    from: (v) => Math.log2(v),
  },
  sensitivity: {
    label: 'Mouse speed',
    min: -2,
    max: 2,
    step: 0.1,
    mid: true,
    to: (x) => 2 ** x,
    from: (v) => Math.log2(v),
  },
  volume: { label: 'Volume', min: 0, max: 1, step: 0.05, to: (x) => x, from: (v) => v },
};
const fader = (k, { label, min, max, step, mid }) =>
  `<label class="fader${mid ? ' mid' : ''}" data-fader="${k}">
    <span>${label}</span><input type="range" min="${min}" max="${max}" step="${step}"><output></output>
  </label>`;
const chip = (p) =>
  `<label>
    <input type="radio" name="paint" value="${p.id}">
    <i style="--c:${p.color};--f:${p.flake}"></i><span>${p.name}</span>
  </label>`;

// claude-comment and claude-share are buttons provided by claude.ai: they appear only when the page is opened on
// claude.ai and stay hidden when it is opened locally
const MOODS = { day: 'Day', night: 'Night' };
const LEVELS = ['high', 'medium', 'low'].map((q) => [q, QUALITY[q].label]);
const VIEWS = {
  menu: `
    <div class="head">
      <h2 id="t-menu">Menu</h2>
      <button class="go" id="resume" type="button">Resume</button>
      <p>
        <button class="ln keys-only" type="button" data-to="keys">Controls</button>
        <button class="ln" type="button" data-to="credits">Credits</button>
        <claude-comment hidden><button class="ln" type="button">Comment</button></claude-comment>
        <claude-share hidden><button class="ln" type="button">Share</button></claude-share>
      </p>
    </div>
    <div role="radiogroup" aria-labelledby="l-paint">
      <h3 id="l-paint">Paint</h3>
      <div class="chips">${PAINTS.map(chip).join('')}</div>
    </div>
    <div>
      <div role="radiogroup" aria-labelledby="l-mood">
        <h3 id="l-mood">Lighting</h3>
        <div class="seg">${radios('mood', Object.entries(MOODS))}</div>
      </div>
      <div role="radiogroup" aria-labelledby="l-quality">
        <h3 id="l-quality">Quality</h3>
        <div class="seg">${radios('quality', LEVELS)}</div>
      </div>
    </div>
    <div class="faders">
      ${Object.entries(FADERS)
        .map(([k, f]) => fader(k, f))
        .join('')}
      <label class="tick"><input type="checkbox" id="mute"><span>Mute</span></label>
    </div>`,
  keys: `
    <div class="head">
      <h2 id="t-keys">Controls</h2>
      <button class="go modal-only" type="button" data-to="menu">Back</button>
      <p class="note peek-only">Press H to close</p>
    </div>
    ${helpHtml()}`,
  credits: `
    <div class="head">
      <h2 id="t-credits">Credits</h2>
      <button class="go" type="button" data-to="menu">Back</button>
    </div>
    <div class="prose" id="creditText"></div>`,
  error: `
    <div class="head">
      <h2 id="t-error"></h2>
      <button class="go" type="button" data-reload>Reload</button>
    </div>
    <div class="prose" id="errorText"></div>`,
};

const ERRORS = {
  nogl: [
    'The 3D view cannot start',
    `<p>WebGL 2 is not available in this browser, and the 3D view needs it. Things to try:</p>
    <ol>
      <li>Open this page in a current version of Chrome or Edge.</li>
      <li>Search the browser settings for "graphics acceleration", turn it on and restart the browser.</li>
      <li>Update the graphics driver, then reload.</li>
    </ol>`,
  ],
  load: [
    'The showroom did not load',
    `<p>The connection may have dropped, or a file did not finish downloading.</p>
    <p>Try reloading first. If that does not help, open the page in a current version of Chrome or Edge.</p>`,
  ],
  lost: [
    'The graphics card stopped rendering',
    `<p>It probably ran out of memory, or its driver restarted. Reload to continue. Your settings are kept.</p>
    <p>If it keeps happening, close other programs that use the graphics card or lower the quality in the menu.</p>`,
  ],
};
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);

export function createPanel(ctx, settings) {
  const { bus, state } = ctx;
  const root = document.getElementById('slab');
  const body = root.querySelector('.body');
  const $ = (s) => root.querySelector(s);
  const docEl = document.body;
  for (const [name, html] of Object.entries(VIEWS)) {
    const v = document.createElement('div');
    v.className = 'view';
    v.dataset.view = name;
    v.hidden = true;
    v.innerHTML = html;
    body.append(v);
  }
  let view = 'intro';
  let openedAt = 0;

  // ---- Which view to show
  // modal = the panel takes over the mouse and keyboard; when not modal (H key) it is just a quick look and the player
  // can still walk
  const show = (name, { modal = true, focus = null } = {}) => {
    const was = root.classList.contains('open');
    view = name;
    openedAt = performance.now();
    for (const v of body.children) if (v.dataset.view) v.hidden = v.dataset.view !== name;
    root.classList.add('open');
    root.classList.toggle('modal', modal);
    root.classList.toggle('peek', !modal);
    root.inert = !modal;
    if (modal && name !== 'intro') {
      root.setAttribute('role', 'dialog');
      root.setAttribute('aria-modal', 'true');
      root.setAttribute('aria-labelledby', 't-' + name);
    } else for (const a of ['role', 'aria-modal', 'aria-labelledby']) root.removeAttribute(a);
    docEl.toggleAttribute('data-peek', !modal);
    body.scrollTop = 0;
    lift();
    if (modal)
      (focus ? $(focus) : $(`[data-view=${name}] .go`))?.focus({
        preventScroll: true,
        focusVisible: was && name !== 'intro' ? undefined : false,
      });
  };
  // How far the picture shifts up: half the panel height
  const lift = () => {
    if (isModal()) docEl.style.setProperty('--lift', -Math.round(Math.max(0, root.offsetHeight - 70) / 2) + 'px');
  };
  new ResizeObserver(lift).observe(root);
  const close = () => {
    root.classList.remove('open', 'modal', 'peek');
    root.inert = true;
    docEl.removeAttribute('data-peek');
    if (root.contains(document.activeElement)) document.activeElement.blur();
  };
  const isModal = () => root.classList.contains('open') && root.classList.contains('modal');
  const setUi = (v) => (docEl.dataset.ui = v);

  const menu = () => {
    if (docEl.dataset.ui === 'error') return;
    sync();
    setUi('menu');
    show('menu');
  };
  const play = () => {
    if (docEl.dataset.ui === 'error') return;
    setUi('play');
    close();
  };
  const resume = () => bus.emit('ui:start', {});

  // ---- Menu controls: changes apply immediately, and changes made elsewhere (keys, other modules) show up here too
  const setFader = (k, v) => {
    const row = $(`[data-fader=${k}]`);
    const f = FADERS[k];
    const x = f.from(v);
    const i = row.querySelector('input');
    i.value = x;
    i.style.setProperty('--v', ((x - f.min) / (f.max - f.min)) * 100 + '%');
    const t = Math.round(v * 100) + '%';
    row.querySelector('output').textContent = t;
    i.setAttribute('aria-valuetext', t);
  };
  const pick = (name, v) => {
    for (const i of root.querySelectorAll(`input[name=${name}]`)) i.checked = i.value === v;
  };
  function sync() {
    for (const k of ['paint', 'mood', 'quality']) pick(k, state.get(k));
    setFader('exposure', settings.values.exposure);
    setFader('sensitivity', settings.values.sensitivity);
    setFader('volume', state.get('volume'));
    $('#mute').checked = state.get('muted');
    $('[data-fader=exposure]').hidden = typeof ctx.renderer?.setExposureBias !== 'function';
  }
  for (const k of ['paint', 'mood', 'quality', 'volume', 'muted'])
    state.on(k, () => {
      if (view === 'menu') sync();
    });
  root.addEventListener('change', (e) => {
    const i = e.target;
    if (i.name === 'quality') settings.pickQuality(i.value);
    else if (i.type === 'radio') state.set(i.name, i.value);
    else if (i.id === 'mute') state.set('muted', i.checked);
  });
  root.addEventListener('input', (e) => {
    const k = e.target.closest('[data-fader]')?.dataset.fader;
    if (!k) return;
    const v = +FADERS[k].to(+e.target.value).toFixed(3);
    setFader(k, v);
    if (k === 'volume') {
      if (state.get('muted')) state.set('muted', false);
      state.set('volume', v);
    } else settings.set(k, v);
  });
  // Double-click resets to the default
  root.addEventListener('dblclick', (e) => {
    const k = e.target.closest?.('.mid')?.dataset.fader;
    if (k) {
      setFader(k, 1);
      settings.set(k, 1);
    }
  });
  root.addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.id === 'start' || b.id === 'resume') resume();
    else if (b.hasAttribute('data-reload')) location.reload();
    else if (b.dataset.to)
      show(b.dataset.to, b.dataset.to === 'menu' ? { focus: `[data-view=menu] [data-to=${view}]` } : {});
  });

  // ---- Keys while the panel has control
  // They do not reach the game (the player does not walk). Number keys for paint, N, M and L still work, so the effect
  // can be seen
  const PASS = /^(Digit[1-9]|KeyN|KeyM|KeyL)$/;
  addEventListener(
    'keydown',
    (e) => {
      if (!isModal()) return;
      e.stopImmediatePropagation();
      if (docEl.dataset.ui !== 'menu' || e.repeat) return;
      // When a slider has focus, the input module does not forward keys for us
      if (PASS.test(e.code)) return bus.emit('input:down', { code: e.code, repeat: false, ctrl: false });
      if (e.code === 'Escape') {
        if (performance.now() - openedAt < 300) return;
        if (view !== 'menu') show('menu', { focus: `[data-view=menu] [data-to=${view}]` });
        else resume();
      } else if (e.code === 'KeyH')
        show(view === 'keys' ? 'menu' : 'keys', view === 'keys' ? { focus: '[data-to=keys]' } : {});
    },
    true,
  );

  // ---- Credits: read assets/credits.json; if that fails, use the sentence already in the page
  const NAMES = { car: 'Car model', note: 'Disclaimer', libs: 'Open-source components' };
  const credits = (d) => {
    $('#creditText').innerHTML = Object.entries(d)
      .map(
        ([k, v]) =>
          `<div>
            ${NAMES[k] ? `<h3>${NAMES[k]}</h3>` : ''}
            ${Array.isArray(v) ? `<ul>${v.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : `<p>${esc(v)}</p>`}
          </div>`,
      )
      .join('');
    if (d.car && d.note) $('#credit').textContent = `${d.car} ${d.note}`;
  };
  credits({ car: $('#credit').textContent.trim() });
  fetch('assets/credits.json')
    .then((r) => (r.ok ? r.json() : null))
    .then((d) => d && credits(d))
    .catch(() => {});

  return {
    menu,
    play,
    isModal,
    get view() {
      return view;
    },
    peek() {
      if (isModal()) return;
      if (root.classList.contains('peek')) close();
      else show('keys', { modal: false });
    },
    unpeek() {
      if (root.classList.contains('peek')) close();
    },
    intro() {
      setUi('intro');
      show('intro');
    },
    // The GPU recovered by itself: go back to where things were before the error (the start screen, or stay in the
    // menu)
    recover(intro) {
      if (!docEl.hasAttribute('data-lost')) return;
      docEl.removeAttribute('data-lost');
      setUi(intro ?? 'menu');
      sync();
      show(intro ? 'intro' : 'menu');
    },
    error(kind, detail = '') {
      if (docEl.dataset.ui === 'error') return;
      const [t, html] = ERRORS[kind];
      setUi('error');
      docEl.toggleAttribute('data-lost', kind === 'lost');
      $('#t-error').textContent = t;
      $('#errorText').innerHTML =
        html + (detail ? `<details><summary>Error details</summary><code>${esc(detail)}</code></details>` : '');
      show('error');
    },
  };
}
