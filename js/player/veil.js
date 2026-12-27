// A black veil that covers only the 3D view, used for "reduced motion" and for the direct cut from inside the car to
// outside. UI text is not affected.
export function createVeil(ctx) {
  const el = typeof document === 'undefined' ? null : document.createElement('div');
  let k = 0;
  if (el) {
    el.style.cssText = 'position:fixed;inset:0;background:#000;opacity:0;pointer-events:none';
    el.setAttribute('aria-hidden', 'true');
    ctx.renderer.canvas.after(el);
  }
  return {
    get value() {
      return k;
    },
    set value(v) {
      k = Math.max(0, Math.min(1, v));
      if (el) el.style.opacity = k.toFixed(3);
    },
  };
}
