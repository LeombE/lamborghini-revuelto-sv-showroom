// Keyboard, mouse, pointer lock. If the pointer cannot be locked (the browser refuses), input falls back to "hold and
// drag to look around", with a visible cursor for clicking things directly.
export function createInput(ctx, el) {
  // left: is the left button down right now; want: was the last request to lock the pointer or to release it
  const keys = new Set();
  const cursor = { x: 0, y: 0 };
  let dx = 0;
  let dy = 0;
  let locked = false;
  let fallback = false;
  let dragging = false;
  let left = false;
  let want = false;
  let from = [0, 0];
  const typing = (e) => /^(INPUT|TEXTAREA|SELECT)$/.test(e.target?.tagName ?? '');
  const place = (e) => {
    const r = el.getBoundingClientRect();
    cursor.x = ((e.clientX - r.left) / (r.width || 1)) * 2 - 1;
    cursor.y = 1 - ((e.clientY - r.top) / (r.height || 1)) * 2;
  };
  // Interrupted (window switch, Esc) rather than released by hand: does not count as a click
  const drop = () => {
    keys.clear();
    dragging = false;
    ctx.bus.emit('input:release', { cancel: true });
  };
  const api = {
    // Keys do not count while the menu is open (pointer not locked)
    keys,
    down: (...codes) => (api.active || ctx.manual) && codes.some((c) => keys.has(c)),
    get locked() {
      return locked;
    },
    get fallback() {
      return fallback;
    },
    get active() {
      return locked || fallback;
    },
    // Cursor position on screen, -1 to 1 on both axes; there is no cursor while the pointer is locked
    get cursor() {
      return fallback ? cursor : null;
    },
    // Currently holding and dragging to look around
    get looking() {
      return fallback && dragging;
    },
    consumeLook() {
      const r = [dx, dy];
      dx = dy = 0;
      return r;
    },
    async lock() {
      want = true;
      if (locked) return true;
      try {
        await el.requestPointerLock?.({ unadjustedMovement: false });
      } catch {
        /* Handled below */
      }
      await new Promise((r) => setTimeout(r, 120));
      if (!want) return false; // Esc was pressed during the wait
      locked = document.pointerLockElement === el;
      fallback = !locked;
      ctx.bus.emit('input:active', { locked, fallback });
      return locked;
    },
    unlock() {
      want = fallback = false;
      drop();
      if (document.pointerLockElement) document.exitPointerLock();
      else ctx.bus.emit('input:inactive', {});
    },
  };
  document.addEventListener('pointerlockchange', () => {
    const was = locked;
    locked = document.pointerLockElement === el;
    // Just locked, but Esc had already been pressed
    if (locked && !want) {
      locked = false;
      document.exitPointerLock();
      return;
    }
    if (was && !locked) {
      want = false;
      drop();
      ctx.bus.emit('input:inactive', {});
    }
    if (!was && locked) {
      fallback = false;
      ctx.bus.emit('input:active', { locked: true, fallback: false });
    }
  });
  addEventListener('keydown', (e) => {
    if (typing(e) || e.isComposing) return;
    if (['Space', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Tab'].includes(e.code) && api.active)
      e.preventDefault();
    keys.add(e.code);
    ctx.bus.emit('input:down', { code: e.code, repeat: e.repeat, ctrl: e.ctrlKey || e.metaKey });
  });
  addEventListener('keyup', (e) => {
    keys.delete(e.code);
    ctx.bus.emit('input:up', { code: e.code });
  });
  addEventListener('blur', drop);
  // e.buttons decides whether the left button is down: when both mouse buttons are used together, the browser fires
  // down / up events only for the first press and the last release; the changes in between are mixed into the move
  // events
  const sync = (e) => {
    // A press that began while the menu was open does not count
    const on = !!(e.buttons & 1);
    const fresh = on && !left;
    left = on;
    if (on === dragging || (on && (!fresh || !api.active || e.target !== el))) return;
    if (!locked) {
      place(e);
      from = [e.clientX, e.clientY];
    }
    dragging = on;
    if (on && fallback) {
      try {
        el.setPointerCapture(e.pointerId);
      } catch {
        /* A release outside the window is missed; the next move event makes up for it */
      }
    }
    ctx.bus.emit(on ? 'input:press' : 'input:release', {});
  };
  el.addEventListener('pointerdown', sync);
  addEventListener('pointerup', sync);
  addEventListener('pointercancel', () => {
    if (dragging) drop();
  });
  // Some browsers report no movement deltas for touch, so subtract positions here
  addEventListener('pointermove', (e) => {
    sync(e);
    if (locked || (fallback && dragging)) {
      const touch = e.pointerType === 'touch' && !locked;
      dx += touch ? e.clientX - from[0] : e.movementX || 0;
      dy += touch ? e.clientY - from[1] : e.movementY || 0;
      from = [e.clientX, e.clientY];
    } else if (fallback) place(e);
  });
  el.addEventListener(
    'wheel',
    (e) => {
      if (!api.active) return;
      e.preventDefault();
      ctx.bus.emit('input:wheel', { delta: Math.sign(e.deltaY) });
    },
    { passive: false },
  );
  el.addEventListener('contextmenu', (e) => e.preventDefault());
  return api;
}
