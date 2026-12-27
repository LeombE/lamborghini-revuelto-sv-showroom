// Eye adaptation: the pupil widens when you sit in the car (exposure rises smoothly) and narrows again when you get
// out.
// It depends only on whether the player is in the car, not on how bright the image is: brightness stays steady when you
// look out of the window or down into the footwell, with no pumping between light and dark.
import * as THREE from 'three';
// Cabin space (docs/CONTRACT.md, section 3), with a gradual transition over the 0.45 m around it
const CABIN = new THREE.Box3(new THREE.Vector3(-0.66, 0.2, -0.55), new THREE.Vector3(0.66, 1.1, 0.75));
const EDGE = 0.45;
export const INSIDE_EXPOSURE = 1.45; // Upper limit 1.6
const p = new THREE.Vector3();
const q = new THREE.Vector3();
const smooth = (x) => x * x * (3 - 2 * x);
const ease = (a, b, dt, tau) => b + (a - b) * Math.exp(-dt / tau);

export function createAdapt(ctx) {
  // eye: pupil (slow); near: occlusion radius (fast)
  let eye = 0;
  let near = 0;
  let bias = 1;
  let fresh = true;
  // 0 outside the car ... 1 inside. Computed from the camera's distance to the cabin, so it follows the body while
  // getting in and out; always 1 while seated or switching seats.
  const target = () => {
    const m = ctx.state.get('mode');
    if (m === 'seated' || m === 'switching') return 1;
    ctx.camera.getWorldPosition(p);
    if (ctx.car?.root) ctx.car.root.worldToLocal(p);
    return smooth(1 - Math.min(1, CABIN.clampPoint(p, q).distanceTo(p) / EDGE));
  };
  return {
    // snap = manual mode: jump straight to the target, so any number of shots from the same viewpoint look the same
    update(dt, snap) {
      const t = target();
      if (snap || fresh) {
        eye = near = t;
        fresh = false;
        return;
      }
      // Slow when it gets darker, fast when it gets brighter, like the human eye
      const d = Math.min(Math.max(Number.isFinite(dt) ? dt : 0, 0), 0.1);
      eye = ease(eye, t, d, t > eye ? 0.9 : 0.45);
      near = ease(near, t, d, 0.2);
    },
    get inside() {
      return near;
    },
    get exposure() {
      return Math.pow(INSIDE_EXPOSURE, eye) * bias;
    },
    get bias() {
      return bias;
    },
    set bias(v) {
      v = Number(v);
      bias = Number.isFinite(v) ? Math.min(2, Math.max(0.5, v)) : 1;
    },
  };
}
