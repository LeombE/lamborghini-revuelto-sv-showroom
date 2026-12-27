// Fixed viewpoints for screenshots and the free camera
export const VIEWS = {
  front34: { pos: [3.6, 1.35, 5.0], at: [0, 0.45, 0.3], fov: 38 },
  front: { pos: [0, 0.9, 7.2], at: [0, 0.55, 0], fov: 32 },
  side: { pos: [7.6, 0.95, 0], at: [0, 0.55, 0], fov: 38 },
  rear34: { pos: [-3.7, 1.45, -5.0], at: [0, 0.5, -0.3], fov: 38 },
  rear: { pos: [0, 1.0, -7.2], at: [0, 0.6, 0], fov: 32 },
  top: { pos: [0.01, 8.5, 0], at: [0, 0, 0], fov: 40 },
  hero: { pos: [4.6, 1.7, 3.4], at: [0, 0.5, 0], fov: 42 },
  door: { pos: [3.4, 1.55, -1.4], at: [0.5, 0.6, 0.1], fov: 45 },
  wheel: { pos: [2.6, 0.55, 2.2], at: [0.86, 0.36, 1.39], fov: 30 },
  tail: { pos: [1.5, 1.0, -4.4], at: [0, 0.65, -2.2], fov: 38 },
  roomWide: { pos: [8.5, 1.7, 9.0], at: [0, 1.6, 0], fov: 68 },
  entrance: { pos: [0.6, 1.7, 9.5], at: [0, 0.9, 0], fov: 60 },
  // Inside the car. driver and passenger are the eye positions in the seats
  driver: { pos: [0.37, 0.94, 0.02], at: [0.3, 0.78, 0.79], fov: 72, inside: true },
  passenger: { pos: [-0.37, 0.94, 0.02], at: [-0.22, 0.74, 0.79], fov: 72, inside: true },
  console: { pos: [0.3, 0.96, 0.09], at: [0.0, 0.53, 0.49], fov: 58, inside: true },
  cluster: { pos: [0.37, 0.93, 0.17], at: [0.37, 0.785, 0.79], fov: 48, inside: true },
  seats: { pos: [0.05, 1.0, 0.66], at: [0.0, 0.55, -0.3], fov: 78, inside: true },
  doorcard: { pos: [0.1, 0.94, 0.08], at: [0.78, 0.56, 0.36], fov: 70, inside: true },
};
