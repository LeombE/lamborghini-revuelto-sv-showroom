// Single source of truth for the state of the whole car. Modules change it only with set() and listen with on(), and
// never call each other directly.
export function createState(bus, init) {
  const s = { ...init };
  return {
    get: (k) => s[k],
    all: () => ({ ...s }),
    set(k, v) {
      if (!(k in s)) throw new Error('Unknown state: ' + k);
      if (Object.is(s[k], v)) return;
      const old = s[k];
      s[k] = v;
      bus.emit('state:' + k, { value: v, old });
      bus.emit('state', { key: k, value: v, old });
    },
    toggle(k) {
      this.set(k, !s[k]);
    },
    on: (k, fn) => bus.on('state:' + k, fn),
  };
}
