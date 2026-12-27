// Crosshair interaction: cast a ray from the center of the camera and show a prompt for whatever it hits. Other modules
// call register() to add things that can be operated.
import * as THREE from 'three';
export function createInteract(ctx) {
  const items = new Map();
  const ray = new THREE.Raycaster();
  const aim = new THREE.Vector2(0, 0);
  const hidden = new THREE.MeshBasicMaterial();
  let current = null;
  let hit = null;
  const zoneNow = () =>
    ctx.state.get('mode') === 'seated' ? 'inside' : ctx.state.get('mode') === 'walk' ? 'outside' : 'none';
  const val = (v, ...a) => (typeof v === 'function' ? v(...a) : v);
  const api = {
    // def = {
    //          id,                    unique name
    //          object | box,          object: use an existing model directly for hit testing (provides uv);
    //                                 box: { parent, size:[x,y,z], offset:[x,y,z] }, an invisible hit box
    //          label,                 prompt text: a string, or ({uv}) => string; return null to show no prompt
    //          action({uv, point}),   runs when triggered
    //          zone,                  'outside' | 'inside' | 'any', default 'inside'
    //          maxDist,               maximum trigger distance, default outside 2.2 / inside 1.6
    //          enabled,               () => bool, always usable by default
    //          priority,              the higher number wins (when items overlap), default 0
    //          drag,                  optional: { start(), move(dx, dy), end() },
    //                                 used while dragging with the left button held (e.g. the steering wheel)
    //        }
    register(def) {
      const it = { zone: 'inside', priority: 0, enabled: () => true, ...def };
      if (def.box) {
        const m = new THREE.Mesh(new THREE.BoxGeometry(...def.box.size), hidden);
        m.position.set(...(def.box.offset ?? [0, 0, 0]));
        if (def.box.rotation) m.rotation.set(...def.box.rotation);
        m.visible = false;
        m.name = 'hit_' + def.id;
        def.box.parent.add(m);
        it.object = m;
      }
      if (!it.object) throw new Error('Interaction without a hit target: ' + def.id);
      items.set(def.id, it);
      return () => api.unregister(def.id);
    },
    unregister(id) {
      const it = items.get(id);
      if (it?.box) it.object.removeFromParent();
      items.delete(id);
      if (current?.id === id) current = null;
    },
    get current() {
      return current;
    },
    // Where on the screen the hit ray is cast: normally the crosshair in the center, the cursor when the pointer is not
    // locked
    aim,
    list: () => [...items.values()],
    usable(id) {
      const it = items.get(id);
      return !!it && (it.zone === 'any' || it.zone === zoneNow()) && !!it.enabled();
    },
    // Trigger an item directly (for tests and keyboard shortcuts). Returns false if it is not usable.
    run(id, extra = {}) {
      if (!api.usable(id)) return false;
      items.get(id).action({ uv: extra.uv ?? null, point: extra.point ?? null });
      return true;
    },
    // Trigger the item under the crosshair
    trigger() {
      if (!current) return false;
      current.action({ uv: hit?.uv ?? null, point: hit?.point ?? null });
      return true;
    },
    update(dt) {
      // Leave the prompt unchanged while dragging to look around
      const { cursor, looking } = ctx.input ?? {};
      if (looking && dt) return;
      aim.set(cursor?.x ?? 0, cursor?.y ?? 0);
      const zone = zoneNow();
      let best = null;
      let bestHit = null;
      if (zone !== 'none') {
        ctx.camera.updateMatrixWorld();
        ray.setFromCamera(aim, ctx.camera);
        for (const it of items.values()) {
          if (it.zone !== 'any' && it.zone !== zone) continue;
          if (!it.enabled()) continue;
          ray.far = it.maxDist ?? (zone === 'outside' ? 2.2 : 1.6);
          const h = ray.intersectObject(it.object, true)[0];
          if (
            h &&
            (!best || it.priority > best.priority || (it.priority === best.priority && h.distance < bestHit.distance))
          ) {
            best = it;
            bestHit = h;
          }
        }
      }
      hit = bestHit;
      const label = best ? val(best.label, { uv: bestHit.uv ?? null }) : null;
      if (best !== current || label !== api._label) {
        current = best;
        api._label = label;
        ctx.bus.emit('interact:hover', best && label ? { id: best.id, label, drag: !!best.drag } : null);
      }
    },
  };
  return api;
}
