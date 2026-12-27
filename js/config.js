// Global constants. Units: meters. Y is up, the car's nose points to +Z, the driver's seat (left-hand drive) is at +X,
// and the origin is the ground point directly below the midpoint between the front and rear axles.
export const PACKED = false; // Set to true in the packed build by tools/pack.mjs (see core/asset.js)
export const CAR = {
  length: 4.947,
  width: 2.033,
  height: 1.16,
  wheelbase: 2.779,
  zFront: 2.6,
  zRear: -2.335,
  wheels: {
    FL: { x: 0.862, z: 1.3895, r: 0.347, w: 0.265 },
    FR: { x: -0.862, z: 1.3895, r: 0.347, w: 0.265 },
    RL: { x: 0.835, z: -1.3895, r: 0.37, w: 0.345 },
    RR: { x: -0.835, z: -1.3895, r: 0.37, w: 0.345 },
  },
  // Scissor door: one rotation about a slanted hinge axis (positive angle = rear of the door goes up). Axis and angle
  // are derived from official press photos with the doors open and closed
  door: {
    // The real door lifts about a single slanted axis, so its rear end swings outward as it rises (photos 14, 23 and 49
    // fitted together, error about 3 px). axis is the direction of the left door's hinge axis, mirrored to [x, -y, -z]
    // for the right door; angle is the fully open angle in radians (61.8°)
    pivot: { L: [0.9163, 0.6845, 1.0396], R: [-0.9163, 0.6845, 1.0396] },
    axis: [0.8627, -0.4884, 0.1312],
    angle: 1.0783,
    zFront: 1.1,
    zRear: -0.27,
    sill: 0.25,
  },
  // Seated eye positions, and where the player stands after getting out (position at the feet)
  eye: { L: [0.37, 0.94, 0.02], R: [-0.37, 0.94, 0.02] },
  exit: { L: [1.55, 0, -0.1], R: [-1.55, 0, -0.1] },
  steering: { center: [0.37, 0.745, 0.44], tiltDeg: 22, radius: 0.17, maxTurn: 2.6 },
  steerMax: 0.52, // Maximum steering angle of the front wheels (rad)
  // Top-view outline of the body (convex polygon, [x, z]), used to block the walking player
  footprint: [
    [0.6, 2.6],
    [0.98, 2.12],
    [1.02, 1.2],
    [1.02, -1.7],
    [0.9, -2.31],
    [-0.9, -2.31],
    [-1.02, -1.7],
    [-1.02, 1.2],
    [-0.98, 2.12],
    [-0.6, 2.6],
  ],
};

// How far the head can move while seated (relative to the eye position)
export const HEAD = { x: [-0.16, 0.16], y: [-0.16, 0.05], z: [-0.05, 0.32] };

export const PLAYER = {
  height: 1.7,
  crouch: 1.02,
  radius: 0.28,
  walk: 1.7,
  run: 3.4,
  fovWalk: 60,
  fovSeat: 70,
  fovMin: 24,
  sensitivity: 0.0021,
};

export const PAINTS = [
  // Color seen in the official press photos
  { id: 'argento', name: 'Silver Blue', color: '#8ea3ad', flake: '#dfeaf0', metal: 0.7 },
  // Color seen in the official press photos
  { id: 'rosso', name: 'Lava Red', color: '#a30d12', flake: '#ff5a3c', metal: 0.6 },
  { id: 'arancio', name: 'Pearl Orange', color: '#e8590c', flake: '#ffb347', metal: 0.55 },
  { id: 'verde', name: 'Neon Green', color: '#5fae1a', flake: '#d8ff6b', metal: 0.5 },
  { id: 'viola', name: 'Midnight Purple', color: '#3d1a6e', flake: '#b46bff', metal: 0.6 },
  { id: 'nero', name: 'Obsidian Black', color: '#0b0c0f', flake: '#5b6478', metal: 0.6 },
];

export const DRIVE_MODES = [
  { id: 'citta', name: 'CITTÀ', label: 'City', color: '#39c2ff' },
  { id: 'strada', name: 'STRADA', label: 'Road', color: '#6fe08a' },
  { id: 'sport', name: 'SPORT', label: 'Sport', color: '#ffb020' },
  { id: 'corsa', name: 'CORSA', label: 'Track', color: '#ff3b30' },
];

// Hybrid mode knob on the steering wheel
export const EV_MODES = [
  { id: 'recharge', name: 'RECHARGE', label: 'Charge' },
  { id: 'hybrid', name: 'HYBRID', label: 'Auto' },
  { id: 'performance', name: 'PERFORMANCE', label: 'Boost' },
];

export const AMBIENT_COLORS = ['#ff6a1a', '#ff2d2d', '#39c2ff', '#7c5cff', '#6fe08a', '#ffffff'];

// Quality levels: dpr cap, shadow size, ambient occlusion, floor reflection, multisampling
export const QUALITY = {
  high: { label: 'High', dpr: 2, shadow: 2048, ao: true, reflection: 1024, msaa: 4, bloom: true },
  medium: { label: 'Medium', dpr: 1.5, shadow: 1024, ao: true, reflection: 512, msaa: 2, bloom: true },
  low: { label: 'Low', dpr: 1, shadow: 1024, ao: false, reflection: 0, msaa: 0, bloom: true },
  test: { label: 'Test', dpr: 1, shadow: 512, ao: false, reflection: 0, msaa: 0, bloom: false },
};

export const INITIAL_STATE = {
  mode: 'intro', // intro | walk | entering | seated | switching | exiting | orbit
  seat: null, // null | 'L' | 'R'
  doorL: false,
  doorR: false,
  startCover: false,
  engine: 'off', // off | starting | on
  headlights: 'drl', // off | drl | low
  hazard: false,
  ambient: true,
  ambientColor: AMBIENT_COLORS[0],
  driveMode: 'strada',
  evMode: 'hybrid',
  steer: 0, // -1 (right) .. 1 (left)
  throttle: 0, // 0..1, throttle (hold Space in the driver's seat with the engine running)
  wing: false,
  screenBrightness: 0.8, // 0.2..1, brightness of the three in-car screens
  // day | night, showroom lighting. After a relight, world:relit fires and the main loop recaptures the reflections
  mood: 'day',
  paint: 'argento',
  quality: 'high',
  volume: 0.7,
  muted: false,
};
