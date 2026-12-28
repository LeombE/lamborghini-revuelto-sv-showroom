# Project contract

The conventions that the web modules, the car model and the scripts all rely on. Change this document first, then the code.

## 1. What this is

A first-person showroom in the browser: walk up to a Lamborghini Revuelto SV, open the scissor door, get in, switch seats, look closely, and use the switches and screens inside. The car is modeled in Blender and rendered in real time with three.js r187. The target is a computer with a dedicated graphics card and Chrome or Edge.

Quality bar: look like the photo first, add features second. Every part is compared with official press photos taken from the same camera position.

## 2. Coordinates

- Units are meters. **X is positive to the left (driver's side), Y is up, Z is positive toward the nose.** The origin lies on the ground halfway between the axles. The car is left-hand drive, so the driver sits at +X.
- Blender (x, y, z) = web (x, -z, y): the nose points to -Y and Z is up. Every function in `blender/common.py` takes web coordinates and converts them, so use those.
- The right side is the left side with x negated.

## 3. Measured hard points

Solved jointly from calibrated press photos, accurate to about 1-3 cm. The table lists the left side or the center line; mirror it for the right side. The format is (x, y, z). The photos themselves are not part of the repository; the scripts expect them in `$WORK/ref/p/<number>.jpg`.

| Location | Coordinates |
|---|---|
| Wheel centers, front and rear | (0.862, 0.347, 1.3895), (0.835, 0.370, -1.3895); tire radius 0.347 / 0.370, width 0.265 / 0.345 |
| Foremost point | center of the white license plate frame (0, 0.270, 2.510), 0.344 × 0.097, edges at y 0.318 / 0.221 |
| Rearmost point (diffuser fin) | (0.60, 0.49, -2.335), bottom (0.60, 0.22, -2.09) |
| Roof | center (0, 1.145, 0.10), raised ridges at the rear (0.32, 1.165, -0.45), rear edge (0.35, 1.116, -0.655) |
| Windshield, lower edge | center (0, 0.805, 1.47), sides (0.79, 0.82, 1.28) |
| Windshield, side edge = red line on the A-pillar | (0.784, 0.83, 1.243) → (0.747, 0.88, 1.129) → (0.715, 0.93, 1.00) → (0.685, 0.98, 0.86) → (0.649, 1.03, 0.709) → (0.617, 1.07, 0.561) → (0.593, 1.10, 0.415) |
| Red line along the roof (continues the row above) | (0.60, 1.118, 0.293) → (0.60, 1.127, 0.133) → (0.60, 1.130, -0.026) → (0.60, 1.125, -0.186) |
| Windshield, upper edge | center (0, 1.108, 0.30) |
| Side window | upper, front and rear edges: see `GL_LINE` / `DLO` in `blender/exterior_body/lines.py` (measured on photos). The small triangle between the rear edge and the fuel filler slope is fixed dark glass |
| Door outline | see `door()` in `lines.py`. The lower edge carries the red line and a black strip (`door_low`), the rear upper corner carries a black piece (`tip`); both move with the door |
| **Door hinge axis** | passes through **(0.9163, 0.6845, 1.0396)**, direction (0.8627, -0.4884, 0.1312), fully open at 1.0783 rad (61.8°). A tilted axis: the door swings outward as it rises (fitted to photos 14, 23 and 49, about 3 px error). Mirrored for the right door. `CAR.door` in `js/config.js` is authoritative |
| Door opening | matches the door outline, see `ap` / `jamb` in `blender/exterior.py` |
| Sill | outer edge y = 0.232 - 0.0107·z (x ≈ 0.985), carbon strip x 0.94 → 0.88 (carries the illuminated REVUELTO lettering), inner edge (0.775, 0.345) |
| Front fender, highest point | (0.86, 0.814, 1.38); widest point of the body x = ±1.017 |
| Rear fender | shoulder line `RIDGE`: (0.935, 0.901, -1.03) → (0.915, 0.935, -1.32) → (0.899, 0.942, -1.50) → outer upper corner of the taillight (fitted to 27 measured points) |
| Side intake | upper left (0.92, 0.752, -0.38), upper right (0.97, 0.683, -0.12), lower right (0.97, 0.349, -0.42), lower left (0.99, 0.425, -0.63), extending up and back to (0.90, 0.878, -0.85) |
| Red line on the side skirt | (1.0, 0.433, -0.965) → (1.0, 0.352, -0.575) → (0.97, 0.261, -0.167) → (0.98, 0.213, 0.70) |
| Underbody | y = 0.12 |
| Headlight | Y junction (0.811, 0.454, 2.142), inner end of the horizontal arm (0.480, 0.428, 2.331), tip (0.900, 0.671, 1.785) |
| Inner corner of the red line on the front (hood line meets lower line) | (0.376, 0.410, 2.430) |
| Taillight | rear end (0.75, 0.823, -2.18), front end (0.95, 0.836, -1.89) |
| Rear wing | endplate top (0.86, 1.074, -2.12), endplate bottom (0.86, 0.972, -1.99), strut base (0.45, 0.896, -2.13) |
| Side mirror | outer (1.10, 0.822, 0.665), front (1.00, 0.843, 0.936), bottom (1.00, 0.71, 0.867); mounted on the door and rises with it |
| Steering wheel | center (0.37, 0.745, 0.44), outer radius 0.186 (rim center line 0.17), tilt 22° |
| Headrest | top y = 1.06, bottom y = 0.87, width 0.22, front face z ≈ -0.16 (center x 0.35-0.37) |
| Seat cushion, front edge | (0.37, 0.32, 0.42) |
| Seat outline | half widths: headrest 0.116 at its widest (lower third), shoulder bolster 0.273, waist bolster 0.246, cushion 0.213. There is an open slot below the neck. Coordinates of the edge bands and red trim are in `blender/cabin/seat.py` (measured on photos 31, 23 and 10) |
| Bulkhead behind the seats | z depends on height: -0.49 at y 0.35, -0.55 at y 0.75, -0.585 at y 0.85. Engine bay parts must stay at z < -0.58 or they reach into the cabin |
| Eyes (seated camera) | (0.37, 0.94, 0.02) |

Camera poses, ready for an overlay with `tools/glbview.cjs --photo` (residual about 1-2 px):
- Photos 33 and 14 (same pose, right side, door closed / open): `{"pos":[-9.0468,0.94,0.0984],"at":[-3.0502,0.7402,0.0984],"fov":23.119,"roll":-0.00637}`
- Photo 41 (front): `{"pos":[-0.0015,0.5799,13.7886],"at":[0.0008,0.6812,7.7895],"fov":11.21,"roll":-0.00492}`
- Solve other photos with `tools/solve_cam.py`. A point picked in two photos with known cameras can be triangulated.

**Cabin envelope** (shared by exterior, dashboard and cabin; no part may cross into another's space):
- Floor top y = 0.15, z from -0.45 to 1.35. Inner face of the sill x = ±0.66, up to y 0.33.
- Door card surface x ≈ ±0.74 (y 0.35-0.72); the door reaches out to its skin at 0.93-0.98. Beltline y: 0.757 at the front (z 0.66) to 0.87 at the rear (z -0.13).
- Bulkhead z = -0.45 (y 0.2) to -0.58 (y 0.95); rear window y 0.86-1.06, z -0.58 to -0.70.
- Inner face of the headliner y = 1.115 (center), 1.075 (x ±0.50); headliner z from -0.65 to 0.28.
- A-pillar trim fills the gap between the side edge of the windshield and the visible edge of the side window. Near the dashboard there is a small fixed quarter window.
- The dashboard belongs to dash.glb: top surface no higher than 0.835 (0.87 at the instrument hood), rear face z 0.69-0.81, reaching forward to the lower edge of the windshield. The center tunnel also belongs to dash.glb: x ±0.14, top y 0.42-0.50 (up to 0.54 at the very front), z from -0.40 to 0.69.
- The body shell in the exterior model must be hollow here; its inner walls may not enter this space.

## 4. Model parts

Five GLB files. Node names are the interface: the code finds parts by name. The rotation of a parent node (a hinge) must be zero at rest unless noted, and its scale must be 1.

**exterior.glb**: the fixed body (may be split into several meshes); `door_L` and `door_R` are empty hinge nodes at the hinge point from the table, holding the outer skin, the inner frame, the side window and `handle_L/R`. The body needs real door openings, so the cabin is visible when a door is open. Lamps, glass and grilles live here.
**wheels.glb**: `hub_FL/FR/RL/RR` (wheel center, steers around Y) → children `wheel_XX` (rolls around X: tire, rim, center lock, brake disc) and `caliper_XX` (does not roll).
**details.glb**: `wing` (origin (0, 0.95, -2.10); raised = the whole part +0.07 m), `mirror_L`, `mirror_R` (the program attaches them to `door_*`), `exhaust`, `engine` (the upper part of the V12 that shows through the engine cover), license plates, badge, SV side marks.
**dash.glb**:
- `steering_wheel`: the node's local Y axis is the steering column, pointing at the driver (22° tilt, about (0, 0.375, -0.927) in web coordinates). This node may have a rotation at rest. Children: `knob_drive` (red knob, lower right), `knob_ev` (upper left), `paddle_L/R`.
- `screen_driver` (0.292 × 0.110), `screen_center` (0.112 × 0.180, portrait) and `screen_passenger` (0.225 × 0.060): one flat mesh each, UVs filling 0-1, u toward the viewer's right, v up.
- `btn_start`, `cover_start` (red flip cover, hinge at the front edge along local X, cover on the local +Z side, open = rotation.x of -1.9), `btn_lights` (light panel at the lower left of the steering wheel), `btn_hazard`, `btn_ambient`, `btn_wing`, `btn_P`, `btn_R`, `btn_M`: empty node plus button mesh, local Y axis pointing out of the button.
- `pedal_brake` (x ≈ 0.405) and `pedal_gas` (x ≈ 0.255, on the driver's right): origin at the hinge, pressed = positive rotation around X.
**cabin.glb**: `seat_L/R`, `doorcard_L/R` (same origin as the door hinge, attached to `door_*` by the program) → child `handle_in_L/R`; `headliner`, `carpet`, `mirror_int`, A- and B-pillar trim, bulkhead, sill trim, seat belts.

Budgets (upper limits): exterior 380,000 triangles, wheels 260,000, details 200,000, dashboard 240,000, cabin 240,000; each GLB at most 20 MB and 90 draw calls. Static meshes with the same material under the same parent are merged. The files contain no textures and use no Draco or meshopt compression.

UVs: everything except the screens is projected at 1 UV = 1 meter (`common.export` does this), which is how carbon fiber, leather and paint flakes get their real size on the page. Set `o['keep_uv'] = True` on meshes with their own UVs.

## 5. Material names

A GLB only carries names and preview colors; the page swaps in the real materials by name. The list is `MATS` in `blender/common.py`. Do not invent names outside that list.

- Exterior: `M_paint` paint, `M_carbon` glossy carbon, `M_carbon_matte` matte carbon, `M_carbon_deep` near-black matte carbon (headlight housing), `M_black` matte black, `M_gloss` piano black, `M_glass` clear glass, `M_glass_tint` dark glass, `M_accent` red accent line, `M_rim`, `M_rubber`, `M_caliper`, `M_disc`, `M_metal`, `M_chrome`, `M_exhaust`, `M_mesh` plain grille, `M_honeycomb` hexagonal mesh (the holes are drawn by the page on a flat surface, 17 mm apart), `M_reflector` dark red rear reflector (not a lamp), `M_lens` lamp cover, `M_rubber_text` (light gray sidewall lettering), `M_white` (white lettering and markings), `M_flag_green`, `M_engine`, `M_badge`, `M_plate` license plate. Light sources: `M_light_drl` daytime running light, `M_light_low` low beam, `M_light_tail` taillight, `M_light_brake` brake light, `M_light_turn` turn signal.
- Interior: `M_alcantara`, `M_leather`, `M_leather_light` (pale silver-blue leather), `M_stitch` (red stitching), `M_int_carbon`, `M_int_black`, `M_int_gloss`, `M_int_metal`, `M_int_metal_dark` (dark gray satin around the gear selector), `M_knob_red` (dark red metal of the steering wheel knob), `M_belt`, `M_carpet`, `M_int_accent` (red trim), `M_ambient` (ambient light strips), `M_btn`, `M_btn_lit` (glowing icons), `M_start_red`, `M_screen_driver/center/passenger`, `M_mirror`, `M_headliner`.

Colors follow the silver press car: silver-blue body, black hood and roof (`M_gloss` or `M_carbon`), thin red lines; black Alcantara inside with pale silver-blue leather and red stitching.

## 6. Web modules

`js/main.js` creates the modules in order, puts them into `ctx` and calls each one's `update(dt, t)` every frame. Modules **never reach into each other**. They talk through three things only:
- `ctx.state`: the state of the whole car, keys in `INITIAL_STATE` in `js/config.js`. `get / set / toggle / on(key, ({value, old}) => {})`.
- `ctx.bus`: events. `emit / on`.
- the public methods of `ctx.xxx`: existing names and parameters may not change or disappear, new ones may be added.

| Module | File | Public interface |
|---|---|---|
| Rendering | `js/core/renderer.js` | `three, canvas, quality, setQuality(name), resize(), render(dt), bakeEnvironment({at, hide, size})` |
| Showroom | `js/world/` | `createShowroom(ctx)` → `{group, spawn, update}`; owns lights, floor reflection and collision bounds, emits `world:relit` after `mood` changes |
| Materials | `js/car/materials.js` | `get, has, names, apply(root), setPaint(id), glow(name, 0..1), tint(name, color), setCabinEnvironment(tex), update` |
| Car | `js/car/car.js` | `root, nodes, node(name), rpm, doorAmount('L'/'R'), update`; lamps, doors, steering, wing and pedal animation |
| Controls | `js/car/controls.js` | registers everything that can be used in and around the car |
| Screens | `js/car/screens.js` | `hint(screen, u, v)`, `tap(screen, u, v)`, `update` |
| Camera | `js/player/player.js` | `pos, yaw, pitch, look, teleport, canEnter, enter, exit, switchSeat, toggleOrbit, update` |
| Sound | `js/audio/audio.js` | `unlock(), play(name, options), update` |
| Interface | `js/ui/hud.js`, `css/`, `index.html` | `setProgress, ready, hideIntro, toast, update` |

Events: `ui:start`; `input:down/up {code}`, `input:press/release`, `input:wheel {delta}`, `input:active/inactive`; `interact:hover {id, label, drag} | null`; `door:moving {side, open}`, `door:done {side, open}`; `button {id}` (any physical button was pressed); `player:step {run}` (each footstep), `player:pose {kind: 'enter'|'exit'|'switch', side, duration, seatAt}` (sent when the body starts moving in or out, `seatAt` = seconds until seated); `quality:applied`; `world:relit`; `ui:toast {text}`.

Keys: WASD to walk, or to lean while seated, Shift to walk fast, mouse to look, wheel to zoom, E or left click to use, F to get out, C to switch seats while seated and to crouch on foot, V for the free camera, L headlights, N day / night, M mute, 1-6 paint, Space for the throttle (driver's seat, engine running), Esc menu, H help.

## 7. Picture conventions

- Colors are linear. Tone mapping happens once, at the very end, in the rendering module, with an overall exposure of 1.0.
- By day, gray with an albedo of 0.18 on the floor next to the car ends up at about 45-55% gray. Modules tune themselves to this reference; do not bend the overall exposure to make one part look right.
- Emission strengths for reference: light strips 8-12, daytime running light 6, low beam 9, taillight 3, brake light 5, screens 1.2-1.6, ambient light 2, button icons 1.
- Layer 2 holds things that only show up in reflections, such as the light panels that give the paint its highlights. `bakeEnvironment` sees layers 0 and 2, the player's camera only layer 0.
- The number of lights is fixed at startup. Switch a light off by setting its intensity to 0, never through `visible`, which would recompile shaders and cause a stutter. Lights without shadows shine through the roof into the cabin, so limit their range.
- The four quality levels are in `QUALITY` in `config.js`: `high / medium / low / test`. `test` is for automated tests and must stay the simplest and fastest.

## 8. Rebuilding and testing

`tools/env.sh` defines two locations: `BPY` (the Python that has the Blender module, `python3` by default; run `pip install bpy==5.3.1 numpy scipy pillow` once) and `WORK` (photos, screenshots, temporary files; `.work` in the project by default, safe to delete).

| Changed | Run |
|---|---|
| Several parts, or not sure | `bash tools/build_all.sh` (all five models, a few seconds) |
| Body, front, rear, side mirrors, license plates | `bash tools/build_ext.sh` (exterior first, then details, then checks) |
| Dashboard, steering wheel, center console | `bash tools/build_dash.sh` |
| Seats, door cards, headliner | `python blender/cabin.py` |
| Wheels | `python blender/wheels.py` |
| Web code only | nothing to build, reload the page |

```
python3 tools/check_glb.py assets/xxx.glb <part>            # node names, triangle count and materials against this contract
node tools/glbview.cjs --glb assets/a.glb --views front34,rear34 --sheet 1 --out .work    # look at one model without the showroom
node tools/shot.cjs --views hero,driver --state '{"doorL":true}' --sheet 1 --out .work     # photograph the showroom, --cam for a custom camera
node tools/play.cjs                                         # one full visit from the door to getting out, all 19 checks must pass
node tools/regress.cjs                                      # nine earlier bugs that must not return, and every text in English in any browser
node tools/english.mjs                                      # no Chinese, Japanese or Korean text in files, file names, models and commit messages
node tools/monkey.cjs                                       # random input, looks for getting stuck and clipping
node tools/pack.mjs                                         # packs into dist/; the three tests also accept --root dist
```
`npm test` runs the playthrough and the regression tests one after the other. Several browsers at once are slow; queue them with `tools/heavy.sh <command>`. For using a downloaded car see `docs/CUSTOM_CAR_MODEL.md`; its test is `tools/import_test.py`.

## 9. Hosting limits

The result is meant to run as a static page in a locked-down frame: relative paths for its own files; no images, fonts or data from other sites; no `alert/confirm/prompt`, downloads or service workers; pointer lock, fullscreen and sound only from a click, and refusal must be handled; `localStorage` inside try/catch; no query parameters, only `#`.

## 10. Rights

Every model is self-made. Photos are used for measuring and comparison only and are not part of the repository. The badges are drawn by hand and do not reproduce the official logo: the shield on the hood carries a simplified bull outline made of straight strokes, the one on the steering wheel a Y-shaped line. The car's lettering is built from geometric strokes.
