// Lighting recipes, shared by the bake (bake.mjs --pack) and the web page. The values are "how bright a white sheet of
// albedo 1 looks under this light" (E/π), about 1 next to the car.
export const LIGHTS = {
  day: { oculus: [0.86, 0.925, 1.06], slots: [2.74, 2.88, 3.26], sun: [1.075, 1.045, 1.0] },
  night: {
    key: [0.15, 0.147, 0.142],
    ring: [1.62, 1.58, 1.52],
    washAC: [1.42, 1.08, 0.72],
    washBD: [1.0, 0.765, 0.51],
    oculus: [0.01, 0.014, 0.024],
    slots: [0.012, 0.017, 0.028],
  },
};
